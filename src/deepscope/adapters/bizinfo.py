from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from ..models import ProjectNotice
from ..normalize import deadline_from_period, extract_keyword_tags, parse_kdate, strip_html
from .base import SourceAdapter

_SUMMARY_MAX = 300


class BizinfoAdapter(SourceAdapter):
    """기업마당(bizinfo) 지원사업정보 API 어댑터 (non-R&D 주력 수집원).

    라이브 확인된 JSON 필드(2026-07 기준):
      pblancNm(제목)·pblancId(고유ID)·pblancUrl(상세링크)·jrsdInsttNm(소관)·
      excInsttNm(수행)·creatPnttm(등록일)·reqstBeginEndDe(신청기간 결합)·hashtags·bsnsSumryCn(개요)
    """

    name = "기업마당"
    category = "non-R&D"
    BASE_URL = "https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do"

    def __init__(self, crtfc_key: str, *, search_cnt: int = 100, timeout: float = 20.0) -> None:
        self.crtfc_key = crtfc_key
        self.search_cnt = search_cnt
        self.timeout = timeout

    def fetch(self) -> List[ProjectNotice]:
        if not self.crtfc_key:
            raise ValueError("기업마당 crtfcKey가 설정되지 않았습니다 (DEEPSCOPE_BIZINFO_CRTFC_KEY).")
        params = {
            "crtfcKey": self.crtfc_key,
            "dataType": "json",
            "searchCnt": str(self.search_cnt),
        }
        resp = httpx.get(self.BASE_URL, params=params, timeout=self.timeout)
        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("jsonArray") or []
        # NOTE(누락 방지): 현재는 단일 호출(searchCnt개)만 수집. 전체 페이지네이션
        #   (pageUnit/pageIndex)은 Phase 후속에서 추가. 취득 건수는 runner가 로깅한다.
        return self.parse_items(items)

    @classmethod
    def parse_items(cls, items: List[Dict[str, Any]]) -> List[ProjectNotice]:
        """JSON 항목 목록 → ProjectNotice 목록 (순수 함수, 오프라인 테스트 가능)."""
        notices: List[ProjectNotice] = []
        for item in items:
            notice = cls._parse_item(item)
            if notice is not None:
                notices.append(notice)
        return notices

    @classmethod
    def _parse_item(cls, item: Dict[str, Any]) -> Optional[ProjectNotice]:
        title = (item.get("pblancNm") or "").strip()
        url = (item.get("pblancUrl") or "").strip()
        if not title or not url:
            return None  # 제목/링크 없으면 스킵 (정확한 링크 우선 원칙)

        external_id = (item.get("pblancId") or "").strip() or None
        agency = (item.get("excInsttNm") or item.get("jrsdInsttNm") or "").strip() or None
        published_at = parse_kdate(item.get("creatPnttm")) or parse_kdate(item.get("updtPnttm"))
        deadline = deadline_from_period(item.get("reqstBeginEndDe"))

        # 관심분야 태그는 제목에서만 추출한다(정밀도 우선).
        # 본문/해시태그는 사업 대상 업종을 나열해(바이오·반도체 등) 오태깅을 유발하므로 제외.
        # 본문 의미 기반 태깅은 이후 AI 추천 단계(Phase 6)에서 다룬다.
        tags = extract_keyword_tags(title)

        summary = strip_html(item.get("bsnsSumryCn"))
        if summary and len(summary) > _SUMMARY_MAX:
            summary = summary[:_SUMMARY_MAX].rstrip() + "…"

        return ProjectNotice(
            id=external_id or url,
            title=title,
            source=cls.name,
            source_url=url,
            category=cls.category,
            notice_type=cls.category,
            published_at=published_at,  # None이면 모델이 현재시각으로 대체
            tags=tags,
            summary=summary,
            agency=agency,
            deadline=deadline,
            external_id=external_id,
            raw_json=item,
        )
