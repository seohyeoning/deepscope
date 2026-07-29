"""공고 하나에 대한 NTIS 분석 결과를 조립한다.

체인:
    공고 제목 → 핵심어 추출 → ①과제검색 → 대표 과제(pjtId)
                                          ├→ ⑧연관컨텐츠 (과제·논문·특허)
                                          └→ 수행기관 사업자번호 → ③기관 R&D현황

설계 원칙
- **온디맨드**: 수집 파이프라인이 아니라 사용자가 공고를 열 때만 호출한다.
- **부분 실패 허용**: NTIS 호출 하나가 실패해도 나머지는 보여준다(`errors`에 누적).
- **대외용 제한 준수**: 화면으로 나가는 값은 `exposure`를 통과시킨다.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..models import ProjectNotice
from .agency_status import AgencyRndStatus, fetch_agency_status
from .cache import NtisCache
from .exposure import public_agency_status
from .ntis_client import NtisApiError, NtisClient
from .project_search import ProjectHit, find_projects_for_notice, notice_search_terms
from .related_content import RelatedItem, fetch_related

logger = logging.getLogger("deepscope.insights")

#: 공고 상세에서 보여줄 연관 컨텐츠 종류. 연구보고서는 정보량 대비 유용도가 낮아 뺀다.
DEFAULT_COLLECTIONS = ("project", "paper", "patent")

#: 검색 결과가 이보다 많으면 키워드가 너무 일반적이라 1위 과제를 신뢰할 수 없다.
#: (실측: "바이오헬스 글로벌 석학 멘토십" → 217,483건 → 규제과학 과제로 오매칭,
#:  "한-호주 바이오헬스 교류단" → 72,273건 → 호주 CCUS 과제로 완전 오매칭)
LOW_CONFIDENCE_HITS = 5_000

#: NTIS는 국가R&D **과제** DB다. 비R&D 공고(전시회 참가·교류단·멘토십 등)는
#: 애초에 대응되는 과제가 없어 무엇을 찾아도 무관한 결과가 나온다.
RND_CATEGORY = "R&D"


@dataclass
class NoticeInsights:
    """공고 1건에 대한 분석 결과. 실패한 부분은 비어 있고 `errors`에 사유가 남는다."""

    notice_title: str
    search_terms: List[str] = field(default_factory=list)
    total_hits: int = 0
    matched: Optional[ProjectHit] = None
    #: 검색 랭킹 상위 후보. 키워드 매칭이라 1위가 항상 옳지는 않으므로 함께 보여
    #: 사용자가 직접 판단하게 한다.
    candidates: List[ProjectHit] = field(default_factory=list)
    related: Dict[str, List[RelatedItem]] = field(default_factory=dict)
    agency: Optional[Dict[str, Any]] = None  # exposure 통과한 대외용 형태
    errors: List[str] = field(default_factory=list)
    #: 매칭 신뢰도. 낮으면 화면에서 결과를 '참고용'으로 낮춰 표기한다.
    confidence: str = "high"          # high | low
    caveat: Optional[str] = None      # 신뢰도가 낮은 이유(사용자에게 그대로 노출)

    @property
    def has_any(self) -> bool:
        return bool(self.matched or self.related or self.agency)

    @property
    def is_low_confidence(self) -> bool:
        return self.confidence == "low"

    @property
    def other_candidates(self) -> List[ProjectHit]:
        matched_id = self.matched.project_id if self.matched else None
        return [c for c in self.candidates if c.project_id != matched_id]


def _as_dict(hit: ProjectHit) -> Dict[str, Any]:
    """캐시 직렬화용. 사업자등록번호는 내부 연결에 필요해 캐시에는 보관한다."""
    return {
        "project_id": hit.project_id,
        "title": hit.title,
        "year": hit.year,
        "ministry": hit.ministry,
        "manage_agency": hit.manage_agency,
        "research_agency": hit.research_agency,
        "business_name": hit.business_name,
        "corporate_registration_number": hit.corporate_registration_number,
    }


def _as_hit(data: Dict[str, Any]) -> ProjectHit:
    return ProjectHit(**data)


def _related_as_dict(item: RelatedItem) -> Dict[str, Any]:
    return {
        "collection": item.collection,
        "item_id": item.item_id,
        "title": item.title,
        "similarity": item.similarity,
        "rank": item.rank,
    }


def _related_from_dict(data: Dict[str, Any]) -> RelatedItem:
    return RelatedItem(
        collection=data["collection"],
        item_id=data["item_id"],
        title=data["title"],
        similarity=float(data.get("similarity") or 0.0),
        rank=int(data.get("rank") or 0),
    )


def build_notice_insights(
    notice: ProjectNotice,
    client: NtisClient,
    *,
    cache: Optional[NtisCache] = None,
    collections: tuple = DEFAULT_COLLECTIONS,
    top_n: int = 5,
    max_candidates: int = 3,
) -> NoticeInsights:
    """공고에 대한 NTIS 분석을 조립한다. 캐시가 있으면 통째로 재사용한다."""
    result = NoticeInsights(
        notice_title=notice.title,
        search_terms=notice_search_terms(notice.title),
    )
    if not result.search_terms:
        result.errors.append("공고 제목에서 검색 가능한 핵심어를 찾지 못했습니다.")
        return result

    cache_key = f"insights:{notice.dedup_key}:{','.join(collections)}:{top_n}"
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return _restore(result, cached)

    # 1) 공고 → 후보 과제 (검색 랭킹순)
    try:
        search = find_projects_for_notice(client, notice.title)
        result.total_hits = search.total_hits
    except NtisApiError as exc:
        result.errors.append(f"과제검색 실패: {exc}")
        return result

    if not search.hits:
        result.errors.append("유사한 국가R&D 과제를 찾지 못했습니다.")
        return result
    result.candidates = search.hits[:5]

    # 신뢰도 판정 — 결과를 감추지는 않되, 믿을 만한지 사용자에게 알린다.
    if notice.category != RND_CATEGORY:
        result.confidence = "low"
        result.caveat = (
            f"이 공고는 '{notice.category}' 유형입니다. NTIS는 국가R&D 과제 데이터베이스라 "
            "비R&D 공고(전시회·교류단·인력양성 등)에는 대응되는 과제가 없어, "
            "아래 결과는 주제어만 겹치는 무관한 과제일 가능성이 높습니다."
        )
    elif result.total_hits > LOW_CONFIDENCE_HITS:
        result.confidence = "low"
        result.caveat = (
            f"검색어가 일반적이어서 {result.total_hits:,}건이 걸렸습니다"
            f"(신뢰 기준 {LOW_CONFIDENCE_HITS:,}건 이하). "
            "아래 과제는 공고와 무관할 수 있으니 제목을 직접 확인하세요."
        )

    # 2) 후보를 순서대로 시도해 연관 컨텐츠가 있는 첫 과제를 대표로 삼는다.
    #    NTIS 연관컨텐츠는 모든 과제에 대해 미리 계산돼 있지 않아, 1위 과제가
    #    비어 있는 경우가 흔하다(실측). 그때 빈 화면을 주면 기능이 죽은 것처럼 보인다.
    result.matched = search.hits[0]
    for candidate in search.hits[:max_candidates]:
        found: Dict[str, List[RelatedItem]] = {}
        for collection in collections:
            try:
                related = fetch_related(
                    client, candidate.project_id, collection=collection, top_n=top_n
                )
                if related.items:
                    found[collection] = related.items
            except NtisApiError as exc:
                result.errors.append(f"연관 {collection} 조회 실패: {exc}")
        if found:
            result.matched = candidate
            result.related = found
            break

    # 3) 수행기관 사업자번호 → 기관 R&D현황 (경쟁기관 추적)
    bno = result.matched.corporate_registration_number
    if bno:
        try:
            status = fetch_agency_status(client, business_no=bno)
            if isinstance(status, AgencyRndStatus):
                result.agency = public_agency_status(status)
        except NtisApiError as exc:
            # 04(실적 없음) 등은 정상적인 '데이터 없음'이라 경고로만 남긴다.
            logger.info("기관현황 조회 건너뜀(%s): %s", notice.external_id, exc)

    if cache is not None:
        cache.set(cache_key, _dump(result))
    return result


def _dump(result: NoticeInsights) -> Dict[str, Any]:
    return {
        "search_terms": result.search_terms,
        "total_hits": result.total_hits,
        "matched": _as_dict(result.matched) if result.matched else None,
        "candidates": [_as_dict(c) for c in result.candidates],
        "related": {
            k: [_related_as_dict(i) for i in v] for k, v in result.related.items()
        },
        "agency": result.agency,
        "errors": result.errors,
        "confidence": result.confidence,
        "caveat": result.caveat,
    }


def _restore(result: NoticeInsights, data: Dict[str, Any]) -> NoticeInsights:
    result.search_terms = list(data.get("search_terms") or [])
    result.total_hits = int(data.get("total_hits") or 0)
    matched = data.get("matched")
    result.matched = _as_hit(matched) if matched else None
    result.candidates = [_as_hit(c) for c in (data.get("candidates") or [])]
    result.related = {
        k: [_related_from_dict(i) for i in v]
        for k, v in (data.get("related") or {}).items()
    }
    result.agency = data.get("agency")
    result.errors = list(data.get("errors") or [])
    result.confidence = data.get("confidence") or "high"
    result.caveat = data.get("caveat")
    return result
