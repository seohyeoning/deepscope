from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

import httpx

from ..models import ProjectNotice
from ..normalize import deadline_from_period, extract_keyword_tags, parse_kdate, strip_html
from .base import SourceAdapter


def _first(item: Dict[str, Any], *names: str) -> str:
    for name in names:
        value = item.get(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _items(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    candidate: Any = payload
    for key in ("response", "body", "items"):
        if isinstance(candidate, dict) and key in candidate:
            candidate = candidate[key]
    if isinstance(candidate, dict):
        candidate = candidate.get("item") or candidate.get("data") or []
    if isinstance(candidate, dict):
        candidate = [candidate]
    return [item for item in candidate if isinstance(item, dict)] if isinstance(candidate, list) else []


class KstartupAdapter(SourceAdapter):
    name = "K-Startup"
    category = "non-R&D"
    BASE_URL = (
        "https://apis.data.go.kr/B552735/kisedKstartupService01/"
        "getAnnouncementInformation01"
    )

    def __init__(self, service_key: str, *, rows: int = 100, timeout: float = 20.0) -> None:
        self.service_key = service_key
        self.rows = rows
        self.timeout = timeout

    def fetch(self) -> List[ProjectNotice]:
        if not self.service_key:
            raise ValueError("K-Startup API용 DEEPSCOPE_DATA_GO_KR_KEY가 설정되지 않았습니다.")
        response = httpx.get(
            self.BASE_URL,
            params={
                "serviceKey": self.service_key,
                "page": "1",
                "perPage": str(self.rows),
                "returnType": "json",
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return self.parse_items(_items(response.json()))

    @classmethod
    def parse_items(cls, items: Iterable[Dict[str, Any]]) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        for item in items:
            title = _first(item, "biz_pbanc_nm", "intg_pbanc_biz_nm", "pbanc_nm", "title")
            external_id = _first(item, "pbanc_sn", "biz_pbanc_sn", "intg_pbanc_sn", "id")
            url = _first(item, "detl_pg_url", "pbanc_url", "biz_pbanc_url", "url")
            if not url and external_id:
                url = (
                    "https://www.k-startup.go.kr/web/contents/bizPbanc-ongoing.do?"
                    f"pbancSn={external_id}"
                )
            if not title or not url:
                continue
            period = _first(
                item,
                "biz_pbanc_rcpt_bgng_dt",
                "pbanc_rcpt_bgng_dt",
                "rcpt_bgng_dt",
            )
            end = _first(
                item,
                "biz_pbanc_rcpt_end_dt",
                "pbanc_rcpt_end_dt",
                "rcpt_end_dt",
            )
            period = f"{period} ~ {end}" if end else period
            summary = strip_html(
                _first(item, "biz_pbanc_ctnt", "pbanc_ctnt", "biz_smr", "summary")
            )
            if summary and len(summary) > 300:
                summary = summary[:300].rstrip() + "…"
            notices.append(
                ProjectNotice(
                    id=external_id or url,
                    title=title,
                    source=cls.name,
                    source_url=url,
                    category=cls.category,
                    notice_type=cls.category,
                    published_at=parse_kdate(
                        _first(item, "biz_pbanc_reg_dt", "pbanc_reg_dt", "reg_dt")
                    ),
                    tags=extract_keyword_tags(title),
                    summary=summary,
                    agency=_first(item, "sprv_inst", "biz_enyy", "inst_nm") or cls.name,
                    ministry="중소벤처기업부",
                    deadline=deadline_from_period(period),
                    external_id=external_id or None,
                    raw_json=item,
                )
            )
        return notices
