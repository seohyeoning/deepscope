from __future__ import annotations

from typing import Dict, List, Optional

from .core.storage import SqliteRepository
from .models import ProjectNotice, utc_now


class NoticeBoardService:
    """공고 게시판 조회/저장 로직.

    중복 제거는 저장소(upsert) 단계에서 끝나므로, 서비스는 필터/정렬/집계만 담당한다.
    """

    def __init__(self, repository: SqliteRepository | None = None) -> None:
        self.repository = repository or SqliteRepository()

    def ingest(self, notice: ProjectNotice) -> bool:
        """공고를 저장한다. 신규면 True, 기존 갱신이면 False."""
        return self.repository.upsert(notice)

    def list_notices(
        self,
        *,
        category: str | None = None,
        tag: str | None = None,
        source: str | None = None,
        query: str | None = None,
        deadline_within_days: int | None = None,
        relevant_only: bool = False,
        active_only: bool = False,
        sort: str = "published",
    ) -> List[ProjectNotice]:
        notices = self.repository.all()
        if active_only:
            notices = [n for n in notices if n.is_active]
        if relevant_only:  # 관심분야 태그가 하나라도 있는 공고만 (노이즈 완화)
            notices = [n for n in notices if n.tags]
        if category:
            wanted = category.strip().lower()
            notices = [n for n in notices if n.category.strip().lower() == wanted]
        if source:
            wanted = source.strip().lower()
            notices = [n for n in notices if n.source.strip().lower() == wanted]
        if tag:
            wanted = tag.lower()
            notices = [n for n in notices if wanted in [t.lower() for t in n.tags]]
        if query:
            q = query.strip().lower()
            notices = [n for n in notices if q in self._searchable(n)]
        if deadline_within_days is not None:
            today = utc_now().date()
            notices = [
                n for n in notices
                if n.deadline and 0 <= (n.deadline.date() - today).days <= deadline_within_days
            ]
        return self._sort(notices, sort)

    @staticmethod
    def _searchable(notice: ProjectNotice) -> str:
        """검색 대상 텍스트(제목·기관·출처·요약·태그)를 소문자로 합친다."""
        parts = [notice.title, notice.agency or "", notice.source, notice.summary or ""]
        parts.extend(notice.tags)
        return " ".join(parts).lower()

    @staticmethod
    def _sort(notices: List[ProjectNotice], sort: str) -> List[ProjectNotice]:
        if sort == "deadline":
            # 순서: 마감 임박(오늘 이후) 오름차순 → 마감일 없음(게시 최신) → 이미 마감(뒤로).
            # (이미 지난 마감이 날짜가 작다는 이유로 맨 위에 오는 문제를 방지)
            today = utc_now().date()
            upcoming = sorted(
                (n for n in notices if n.deadline and n.deadline.date() >= today),
                key=lambda n: n.deadline,
            )
            without = sorted(
                (n for n in notices if not n.deadline),
                key=lambda n: n.published_at,
                reverse=True,
            )
            past = sorted(
                (n for n in notices if n.deadline and n.deadline.date() < today),
                key=lambda n: n.deadline,
                reverse=True,
            )
            return list(upcoming) + without + past
        return sorted(notices, key=lambda n: n.published_at, reverse=True)

    def latest(self, limit: int = 10) -> List[ProjectNotice]:
        return self.list_notices()[:limit]

    def deduplicate(self) -> List[ProjectNotice]:
        """저장 시점에 이미 dedup_key로 중복이 제거되므로 저장된 전체가 곧 중복 없는 목록이다."""
        return self.repository.all()

    def facets(self) -> Dict[str, List[str]]:
        """필터 드롭다운을 채우기 위한 distinct 값 모음."""
        notices = self.repository.all()
        return {
            "sources": sorted({n.source for n in notices}),
            "categories": sorted({n.category for n in notices}),
            "tags": sorted({t for n in notices for t in n.tags}),
        }

    def stats(self) -> Dict[str, object]:
        notices = self.repository.all()
        last = max((n.last_seen_at for n in notices if n.last_seen_at), default=None)
        relevant = sum(1 for n in notices if n.tags)
        return {"total": len(notices), "relevant": relevant, "last_collected": last}
