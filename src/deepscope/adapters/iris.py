from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import httpx

from ..models import ProjectNotice, build_dedup_key
from ..normalize import extract_keyword_tags, parse_kdate, parse_kdate_or_millis
from .base import SourceAdapter


class IrisAdapter(SourceAdapter):
    """IRIS(범부처통합연구지원시스템) R&D 공고 어댑터.

    **전체 공고 목록**(``retrieveBsnsAncmList.do``)을 ``rcveStt``(접수상태)로 필터해
    수집한다. robots.txt가 ``/contents/`` 를 허용하므로 준수 범위 내 수집이다.

    이전에는 접수현황 엔드포인트(``retrieveBsnsAncmBtinSituList.do``)를 썼으나 두 가지를
    구조적으로 누락했다(2026-07-29 실측):
      1. **접수예정 공고 전량** — 그 엔드포인트는 ``ancmPrg`` 기본값이 ``ancmIng``
         (진행중)이라 예정 공고가 아예 나오지 않는다.
      2. **정책지정공모**(``pbofrTpSe=AB1202``) — ``ancmPrg`` 값을 무엇으로 주든
         해당 엔드포인트의 수록 범위에 없다(문체부·산업부 계열이 여기서 통째로 빠졌다).
    전체 목록 + ``rcveStt`` 필터는 둘 다 담으면서 요청 수도 5회 수준으로 적다.

    상세 링크는 상태(진행중/예정 등)에 무관하게 동일 내용을 주는
    ``retrieveBsnsAncmView.do?ancmId=<id>`` 를 사용한다(상태 변화로 dedup_key가
    바뀌어 중복이 생기는 것을 방지).
    """

    name = "IRIS"
    category = "R&D"
    LIST_URL = "https://www.iris.go.kr/contents/retrieveBsnsAncmList.do"
    VIEW_URL = "https://www.iris.go.kr/contents/retrieveBsnsAncmView.do"
    USER_AGENT = "DeepScope/0.1 (public notice aggregator)"
    # 수집 대상 접수상태. "완료"(12,000건 이상)는 지난 공고라 제외한다.
    STATUSES: Sequence[str] = ("진행중", "예정")
    # 진행중·예정 전량을 페이지 끝까지 가져오므로, 이번에 안 나온 공고는 마감된 것이다.
    exhaustive = True

    def __init__(
        self,
        *,
        page_unit: int = 10,
        max_pages: int = 30,
        timeout: float = 30.0,
        statuses: Optional[Sequence[str]] = None,
    ) -> None:
        # 서버가 pageUnit을 10으로 고정하므로 전체 수집엔 페이지네이션이 필수.
        self.page_unit = page_unit
        self.max_pages = max_pages
        self.timeout = timeout
        self.statuses = tuple(statuses) if statuses is not None else tuple(self.STATUSES)

    def fetch(self) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        seen: set[str] = set()
        headers = {"User-Agent": self.USER_AGENT, "X-Requested-With": "XMLHttpRequest"}
        with httpx.Client(timeout=self.timeout, headers=headers) as client:
            for status in self.statuses:
                first = self._fetch_page(client, 1, status)
                total_pages = min(self._total_pages(first), self.max_pages)
                for page in range(1, total_pages + 1):
                    payload = first if page == 1 else self._fetch_page(client, page, status)
                    for notice in self.parse_items(self._items(payload)):
                        # dedup_key는 (공고, 사업) 단위다. 같은 조합이 상태 조회 간에
                        # 겹쳐 나올 수 있으므로 여기서 한 번 더 거른다.
                        if notice.dedup_key not in seen:
                            seen.add(notice.dedup_key)
                            notices.append(notice)
        return notices

    def _fetch_page(self, client: httpx.Client, page_index: int, status: str) -> Dict[str, Any]:
        resp = client.post(
            self.LIST_URL,
            data={
                "pageIndex": str(page_index),
                "pageUnit": str(self.page_unit),
                "rcveStt": status,
            },
        )
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _items(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        # 전체목록은 listBsnsAncm, 구 접수현황 엔드포인트는 listBsnsAncmBtinSitu.
        for key in ("listBsnsAncm", "listBsnsAncmBtinSitu"):
            items = payload.get(key)
            if isinstance(items, list):
                return items
        return []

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

    @staticmethod
    def _first(item: Dict[str, Any], *keys: str) -> Optional[str]:
        """엔드포인트마다 이름이 다른 필드를 순서대로 찾는다."""
        for key in keys:
            value = item.get(key)
            if value is None:
                continue
            text = str(value).strip()
            if text:
                return text
        return None

    @classmethod
    def _parse_item(cls, item: Dict[str, Any]) -> Optional[ProjectNotice]:
        ancm_id = str(item.get("ancmId") or "").strip()
        title = str(item.get("ancmTl") or "").strip()
        if not ancm_id or not title:
            return None
        if title.startswith("(TEST)"):  # IRIS 자체 테스트 공고 제외
            return None

        agency = cls._first(item, "sorgnNm")
        ministry = cls._first(item, "blngGovdSeNm")
        status = cls._first(item, "rcveStt")
        # 전체목록은 사업명(sorgnBsnsNm)을, 구 접수현황 응답은 공고유형명만 준다.
        business = cls._first(item, "sorgnBsnsNm", "pbofrTpSeNmLst")
        # 묶음 공고의 핵심: 같은 공고명 아래 **세부과제**가 여러 건 걸려 있고, 연구자가
        # 실제로 지원하는 단위는 이 세부과제다. 공고명만 보여주면 9건이 1건으로 보인다.
        # `pbofrFildNmCntNm`은 "대표 세부과제명 외( N건)" 형태로 온다.
        field = cls._first(item, "pbofrFildNmCntNm", "pbofrFildNm")
        # "진행중"은 기본 상태라 노이즈이므로 "예정"일 때만 노출한다.
        upcoming = None
        if status == "예정":
            start = cls._first(item, "rcveStrDtMain", "rcveStrDt", "rcveStrDe")
            upcoming = f"접수예정({start} 시작)" if start else "접수예정"
        summary = " · ".join(filter(None, [ministry, field, business, upcoming])) or None

        # 태깅 대상: 공고 제목만 보면 사업명뿐이라 분야를 알 수 없다(실측: R&D 22건 중
        # 20건 미태깅). 사업명·세부분야명을 함께 넣어야 "AI 기반 … 로봇 개발" 같은
        # 실제 연구 주제가 잡힌다. **부처명은 넣지 않는다** — "과학기술정보통신부"의
        # '정보통신'이 걸려 전 공고가 '디지털'로 오분류된다(실측 확인).
        tag_source = " ".join(filter(None, [
            title, business, cls._first(item, "pbofrFildNm"), cls._first(item, "bsnsAncmTl"),
        ]))

        return ProjectNotice(
            id=ancm_id,
            title=title,
            source=cls.name,
            source_url=f"{cls.VIEW_URL}?ancmId={ancm_id}",
            category=cls.category,
            notice_type=cls.category,
            published_at=parse_kdate_or_millis(item.get("ancmDe")),
            tags=extract_keyword_tags(tag_source),
            summary=summary,
            agency=agency,
            ministry=ministry,
            deadline=parse_kdate(cls._first(item, "rcveEndDe", "rcveEndDtMain", "rcveEndDt")),
            external_id=ancm_id,
            raw_json=item,
            # 같은 공고(ancmId)라도 **사업(bsnsAncmSn)마다 접수기간·마감일이 다르다.**
            # ancmId만으로 dedup하면 두 번째 사업이 통째로 사라지고 남은 것의 마감일도
            # 틀릴 수 있다(실측: 023178은 국책 ~08.18 / 국제 ~08.11로 상이).
            # IRIS 목록 자체도 이를 별도 행으로 노출하므로 우리도 분리해 담는다.
            dedup_key=build_dedup_key(cls._row_identity(item, ancm_id)),
        )

    @classmethod
    def _row_identity(cls, item: Dict[str, Any], ancm_id: str) -> str:
        """공고 + 사업 단위의 고유 식별자(중복 제거 키의 원본 문자열)."""
        serial = cls._first(item, "bsnsAncmSn")
        base = f"{cls.VIEW_URL}?ancmId={ancm_id}"
        return f"{base}#bsns={serial}" if serial else base

    # 주의: 목록 API는 세부과제가 많은 경우 대표 1건의 이름만 주고 나머지는
    # "외( N건)"으로만 알려준다(예: 023178은 13건 중 1건만 노출). 남은 이름은
    # 목록 응답에 없으므로 공고 상세 페이지 링크로 유도한다.
