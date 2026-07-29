"""NTIS OpenAPI ⑧ — 연관 컨텐츠 조회 (`ConnectionContent`).

용도: 공고를 보고 "이미 비슷한 과제가 선정됐나"를 즉시 확인. 과제고유번호를
넣으면 유사도 순으로 과제·논문·특허·연구보고서를 돌려준다.

입력이 **과제고유번호(pjtId)** 이므로 공고에서 바로 부를 수 없다.
공고 제목/키워드 → 과제검색(OpenAPI ①)으로 pjtId를 얻은 뒤 이 모듈을 호출한다.

이 서비스는 매뉴얼에 대외용 항목 제한 조항이 없다(①·③과 다름).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .ntis_client import NtisApiError, NtisClient

PATH = "ConnectionContent"

#: collection → (항목 ID 필드, 제목 필드). 실제 응답으로 확인한 값(2026-07-29).
COLLECTIONS: Dict[str, tuple] = {
    "project": ("PJT_ID", "KOR_PJT_NM"),
    "paper": ("RST_ID", "PAPER_NM"),
    "patent": ("RST_ID", "IPR_INVENTION_NM"),
    "researchreport": ("RST_ID", "KOR_RPT_TITLE_NM"),
}


@dataclass(frozen=True)
class RelatedItem:
    collection: str
    item_id: str
    title: str
    similarity: float
    rank: int
    created_at: Optional[datetime] = None


@dataclass(frozen=True)
class RelatedContent:
    project_id: str
    project_title: str
    exists: bool
    collection: str
    items: List[RelatedItem] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.items)


def _parse_created(raw: Any) -> Optional[datetime]:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _float(raw: Any, default: float = 0.0) -> float:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _int(raw: Any, default: int = 0) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def parse_related(payload: Dict[str, Any], collection: str) -> RelatedContent:
    """ConnectionContent 응답 JSON을 파싱한다(네트워크 없음).

    collection마다 항목 ID·제목 필드명이 다르므로 `COLLECTIONS` 표로 해석한다.
    """
    if collection not in COLLECTIONS:
        raise NtisApiError(
            f"지원하지 않는 collection: {collection!r} "
            f"(가능: {', '.join(COLLECTIONS)})"
        )
    id_field, title_field = COLLECTIONS[collection]

    items: List[RelatedItem] = []
    for raw in payload.get("items") or []:
        if not isinstance(raw, dict):
            continue
        # project는 PJT_ID, 나머지는 RST_ID를 쓰지만 응답이 섞여 와도 견디게 한다.
        item_id = str(raw.get(id_field) or raw.get("RST_ID") or raw.get("PJT_ID") or "").strip()
        title = str(raw.get(title_field) or "").strip()
        if not item_id or not title:
            continue
        items.append(
            RelatedItem(
                collection=collection,
                item_id=item_id,
                title=title,
                similarity=_float(raw.get("similarity_score")),
                # 매뉴얼 명세는 RANK, 실제 응답은 rank로 온다.
                rank=_int(raw.get("rank", raw.get("RANK"))),
                created_at=_parse_created(raw.get("creat_dt")),
            )
        )
    items.sort(key=lambda i: i.rank if i.rank else 10**6)

    return RelatedContent(
        project_id=str(payload.get("PJT_ID") or "").strip(),
        project_title=str(payload.get("KOR_PJT_NM") or "").strip(),
        exists=bool(payload.get("exist")),
        collection=collection,
        items=items,
    )


def fetch_related(
    client: NtisClient,
    project_id: str,
    *,
    collection: str = "project",
    top_n: int = 10,
) -> RelatedContent:
    """과제고유번호와 유사한 컨텐츠를 조회한다.

    `top_n`은 서비스 규격상 1~100.
    """
    if not project_id:
        raise NtisApiError("과제고유번호(project_id)가 필요합니다.")
    if collection not in COLLECTIONS:
        raise NtisApiError(
            f"지원하지 않는 collection: {collection!r} (가능: {', '.join(COLLECTIONS)})"
        )
    if not 1 <= top_n <= 100:
        raise NtisApiError(f"top_n은 1~100이어야 합니다: {top_n}")

    payload = client.get_json(
        PATH, {"pjtId": project_id, "collection": collection, "topN": top_n}
    )
    return parse_related(payload, collection)
