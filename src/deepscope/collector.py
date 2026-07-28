from __future__ import annotations

import hashlib
from datetime import datetime
from typing import List

from .models import ProjectNotice
from .sources import SourceConfig


class NoticeCollector:
    def __init__(self) -> None:
        self._sources: List[SourceConfig] = []

    def register_source(self, source: SourceConfig) -> None:
        self._sources.append(source)

    def build_notice_from_source(
        self,
        source: SourceConfig,
        *,
        title: str,
        link: str,
        published_at: datetime,
        tags: List[str] | None = None,
    ) -> ProjectNotice:
        stable_suffix = hashlib.sha1(link.strip().lower().encode("utf-8")).hexdigest()[:12]
        return ProjectNotice(
            id=f"{source.name.lower()}-{stable_suffix}",
            title=title,
            source=source.name,
            source_url=link,
            category=source.category,
            notice_type=source.category,
            published_at=published_at,
            tags=tags or [source.name],
            summary=f"공고 출처: {source.name}",
        )

    def collect(self, source: SourceConfig, *, title: str, link: str, published_at: datetime) -> ProjectNotice:
        return self.build_notice_from_source(source, title=title, link=link, published_at=published_at)
