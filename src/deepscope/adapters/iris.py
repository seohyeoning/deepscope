from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from ..models import ProjectNotice
from ..normalize import extract_keyword_tags, parse_kdate
from .base import SourceAdapter


class IrisAdapter(SourceAdapter):
    """IRIS(범부처통합연구지원시스템) R&D 공고 어댑터.

    목록 페이지는 jsRender 템플릿 shell + AJAX로 채워지므로, 페이지가 호출하는
    데이터 엔드포인트(``retrieveBsnsAncmBtinSituList.do``, POST/JSON)를 직접 호출한다.
    robots.txt가 ``/contents/`` 를 허용하므로 준수 범위 내 수집이다.

    상세 링크는 상태(진행중/예정 등)에 무관하게 동일 내용을 주는
    ``retrieveBsnsAncmView.do?ancmId=<id>`` 를 사용한다(상태 변화로 dedup_key가
    바뀌어 중복이 생기는 것을 방지).
    """

    name = "IRIS"
    category = "R&D"
    LIST_URL = "https://www.iris.go.kr/contents/retrieveBsnsAncmBtinSituList.do"
    VIEW_URL = "https://www.iris.go.kr/contents/retrieveBsnsAncmView.do"
    USER_AGENT = "DeepScope/0.1 (public notice aggregator)"

    def __init__(self, *, page_unit: int = 10, max_pages: int = 30, timeout: float = 20.0) -> None:
        # 서버가 pageUnit을 10으로 고정하므로 전체 수집엔 페이지네이션이 필수.
        self.page_unit = page_unit
        self.max_pages = max_pages
        self.timeout = timeout

    def fetch(self) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        seen: set[str] = set()
        headers = {"User-Agent": self.USER_AGENT, "X-Requested-With": "XMLHttpRequest"}
        with httpx.Client(timeout=self.timeout, headers=headers) as client:
            first = self._fetch_page(client, 1)
            total_pages = min(self._total_pages(first), self.max_pages)
            for page in range(1, total_pages + 1):
                payload = first if page == 1 else self._fetch_page(client, page)
                for notice in self.parse_items(self._items(payload)):
                    if notice.dedup_key not in seen:  # 페이지 경계 중복 방지
                        seen.add(notice.dedup_key)
                        notices.append(notice)
        return notices

    def _fetch_page(self, client: httpx.Client, page_index: int) -> Dict[str, Any]:
        resp = client.post(
            self.LIST_URL,
            data={"pageIndex": str(page_index), "pageUnit": str(self.page_unit)},
        )
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _items(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        items = payload.get("listBsnsAncmBtinSitu")
        return items if isinstance(items, list) else []

    @staticmethod
    def _total_pages(payload: Dict[str, Any]) -> int:
        info = payload.get("paginationInfo") or {}
        try:
            return max(1, int(info.get("totalPageCount", 1)))
        except (TypeError, ValueError):
            return 1

    @classmethod
    def parse_items(cls, items: List[Dict[str, Any]]) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        for item in items:
            notice = cls._parse_item(item)
            if notice is not None:
                notices.append(notice)
        return notices

    @classmethod
    def _parse_item(cls, item: Dict[str, Any]) -> Optional[ProjectNotice]:
        ancm_id = str(item.get("ancmId") or "").strip()
        title = str(item.get("ancmTl") or "").strip()
        if not ancm_id or not title:
            return None
        if title.startswith("(TEST)"):  # IRIS 자체 테스트 공고 제외
            return None

        agency = str(item.get("sorgnNm") or "").strip() or None
        govd = str(item.get("blngGovdSeNm") or "").strip()
        offer_type = str(item.get("pbofrTpSeNmLst") or "").strip()
        summary = " · ".join(filter(None, [govd, offer_type])) or None

        return ProjectNotice(
            id=ancm_id,
            title=title,
            source=cls.name,
            source_url=f"{cls.VIEW_URL}?ancmId={ancm_id}",
            category=cls.category,
            notice_type=cls.category,
            published_at=parse_kdate(item.get("ancmDe")),
            tags=extract_keyword_tags(title),
            summary=summary,
            agency=agency,
            deadline=parse_kdate(item.get("rcveEndDe")),
            external_id=ancm_id,
            raw_json=item,
        )
