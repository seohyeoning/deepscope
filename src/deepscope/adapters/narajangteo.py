from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

import httpx

from ..models import ProjectNotice
from ..normalize import extract_keyword_tags, parse_kdate
from .base import SourceAdapter


class NarajangteoAdapter(SourceAdapter):
    """조달청 나라장터 입찰공고정보서비스 어댑터.

    공식 API는 업무구분별로 나뉘므로 물품·용역·공사·외자 목록을 모두 호출한다.
    기본 조회 범위는 실행 시각 기준 최근 24시간의 공고 등록분이다.
    """

    name = "나라장터"
    category = "non-R&D"
    BASE_URL = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService"
    OPERATIONS = (
        "getBidPblancListInfoThng",
        "getBidPblancListInfoServc",
        "getBidPblancListInfoCnstwk",
        "getBidPblancListInfoFrgcpt",
    )

    def __init__(
        self,
        service_key: str,
        *,
        lookback_hours: int = 24,
        num_of_rows: int = 999,
        timeout: float = 20.0,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.service_key = service_key
        self.lookback_hours = lookback_hours
        self.num_of_rows = num_of_rows
        self.timeout = timeout
        self._now = now

    def fetch(self) -> List[ProjectNotice]:
        if not self.service_key:
            raise ValueError(
                "공공데이터 serviceKey가 설정되지 않았습니다 "
                "(DEEPSCOPE_DATA_GO_KR_KEY)."
            )

        end = self._now()
        begin = end - timedelta(hours=self.lookback_hours)
        params = {
            "serviceKey": self.service_key,
            "type": "json",
            "pageNo": "1",
            "numOfRows": str(self.num_of_rows),
            "inqryDiv": "1",
            "inqryBgnDt": begin.strftime("%Y%m%d%H%M"),
            "inqryEndDt": end.strftime("%Y%m%d%H%M"),
        }

        notices: List[ProjectNotice] = []
        seen: set[str] = set()
        with httpx.Client(timeout=self.timeout) as client:
            for operation in self.OPERATIONS:
                response = client.get(f"{self.BASE_URL}/{operation}", params=params)
                response.raise_for_status()
                payload = response.json()
                items = self._extract_items(payload)
                for notice in self.parse_items(items):
                    if notice.dedup_key not in seen:
                        seen.add(notice.dedup_key)
                        notices.append(notice)
        return notices

    @staticmethod
    def _extract_items(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        response = payload.get("response") or payload
        header = response.get("header") or {}
        code = str(header.get("resultCode", "00"))
        if code not in {"00", "0"}:
            message = header.get("resultMsg") or "알 수 없는 API 오류"
            raise RuntimeError(f"나라장터 API 오류 {code}: {message}")

        body = response.get("body") or {}
        items = body.get("items") or []
        if isinstance(items, dict):
            items = items.get("item") or []
        if isinstance(items, dict):
            items = [items]
        return items if isinstance(items, list) else []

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
        title = str(item.get("bidNtceNm") or "").strip()
        url = str(
            item.get("bidNtceDtlUrl")
            or item.get("bidNtceUrl")
            or ""
        ).strip()
        if not title or not url:
            return None

        notice_no = str(item.get("bidNtceNo") or "").strip()
        notice_order = str(item.get("bidNtceOrd") or "").strip()
        external_id = "-".join(part for part in (notice_no, notice_order) if part) or None
        agency = str(item.get("dminsttNm") or item.get("ntceInsttNm") or "").strip() or None

        return ProjectNotice(
            id=external_id or url,
            title=title,
            source=cls.name,
            source_url=url,
            category=cls.category,
            notice_type=cls.category,
            published_at=parse_kdate(item.get("bidNtceDt")),
            tags=extract_keyword_tags(title),
            agency=agency,
            deadline=parse_kdate(item.get("bidClseDt")),
            external_id=external_id,
            raw_json=item,
        )
