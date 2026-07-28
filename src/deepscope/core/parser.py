from __future__ import annotations

from datetime import datetime
from typing import List

from ..models import utc_now


class NoticeParser:
    def parse_title(self, raw: str) -> str:
        return raw.strip()

    def parse_link(self, raw: str) -> str:
        return raw.strip()

    def parse_tags(self, raw: str | None) -> List[str]:
        if not raw:
            return []
        return [item.strip() for item in raw.split(",") if item.strip()]

    def parse_published_at(self, raw: str | None) -> datetime:
        if not raw:
            return utc_now()
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            return utc_now()
