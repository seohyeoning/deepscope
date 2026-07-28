from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def utc_now() -> datetime:
    """저장 규약: 모든 시간은 tz 정보를 제거한 UTC(naive)로 통일한다.

    naive/aware datetime을 섞어 정렬하면 TypeError가 발생하므로,
    입력이 어떤 형태든 하나의 규약(naive UTC)으로 강제한다.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _coerce_datetime(value: datetime | str | None) -> datetime:
    if value is None:
        return utc_now()
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    raise TypeError(f"지원하지 않는 datetime 값 형식: {type(value)!r}")


def _coerce_optional_datetime(value: datetime | str | None) -> Optional[datetime]:
    if value is None:
        return None
    return _coerce_datetime(value)


def _normalize_url(url: str) -> str:
    """중복 판정을 위한 URL 정규화 (대소문자/공백/후행 슬래시 차이 흡수)."""
    return url.strip().rstrip("/").lower()


def build_dedup_key(source_url: str) -> str:
    """원문 URL 기반의 결정론적 중복제거 키.

    Python 내장 hash()는 실행마다 값이 바뀌어(PYTHONHASHSEED) 재수집 시 중복을
    유발하므로, 실행 간 안정적인 sha1을 사용한다.
    """
    return hashlib.sha1(_normalize_url(source_url).encode("utf-8")).hexdigest()


@dataclass
class ProjectNotice:
    id: str
    title: str
    source: str
    source_url: str
    category: str
    notice_type: str
    published_at: datetime | str
    tags: List[str] = field(default_factory=list)
    summary: Optional[str] = None
    is_active: bool = True
    # --- Phase 0에서 추가된 필드 ---
    agency: Optional[str] = None                 # 주관/전담/접수 기관
    deadline: datetime | str | None = None       # 신청 마감일 (팀 사용성 핵심)
    external_id: Optional[str] = None            # 소스 원본 공고 ID
    first_seen_at: datetime | str | None = None  # 수집 파이프라인이 채움
    last_seen_at: datetime | str | None = None   # 수집 파이프라인이 채움
    raw_json: Optional[Dict[str, Any]] = None    # 감사용 원본 페이로드
    dedup_key: str = ""                          # __post_init__에서 계산 (원문 URL 기반)

    def __post_init__(self) -> None:
        self.published_at = _coerce_datetime(self.published_at)
        self.deadline = _coerce_optional_datetime(self.deadline)
        self.first_seen_at = _coerce_optional_datetime(self.first_seen_at)
        self.last_seen_at = _coerce_optional_datetime(self.last_seen_at)
        if not self.dedup_key:
            self.dedup_key = build_dedup_key(self.source_url)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "source": self.source,
            "source_url": self.source_url,
            "category": self.category,
            "notice_type": self.notice_type,
            "published_at": self.published_at.isoformat(),
            "tags": self.tags,
            "summary": self.summary,
            "is_active": self.is_active,
            "agency": self.agency,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "external_id": self.external_id,
            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
            "dedup_key": self.dedup_key,
        }
