from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

from .core.storage import SqliteRepository
from .models import ProjectNotice, today_kst, utc_now


#: `agency`가 «전문기관·주관기관»이 아니라 «수요기관»(발주 주체)인 소스.
#:
#: 나라장터 입찰공고의 `agency`는 발주한 지자체·병원·학교(`dminsttNm`)라서 실측 935종에
#: 달하고 대부분 1건짜리다(서울주택도시개발공사·청양군산림조합·전남대학교병원 …).
#: 기관 드롭다운에 넣으면 목록이 못 쓸 정도로 길어지고, «한국연구재단처럼 R&D를 관리하는
#: 전문기관을 고르고 싶다»는 사용자 의도와도 어긋난다. 그래서 드롭다운 후보에서만 뺀다
#: — 필터 자체는 어떤 이름이든 받고, 검색창(q)으로도 여전히 찾을 수 있다.
DEMAND_SIDE_AGENCY_SOURCES = {"나라장터"}


def posted_on(notice: ProjectNotice) -> Optional[date]:
    """공고가 '새로 나온' 날짜. 게시일이 없으면 우리가 처음 수집한 날로 대체한다."""
    if notice.published_at:
        return notice.published_at.date()
    if notice.first_seen_at:
        return notice.first_seen_at.date()
    return None


def normalize_tags(tag: str | Sequence[str] | None) -> Set[str]:
    """태그 입력(단일 문자열 · 리스트 · 콤마 구분 문자열)을 소문자 집합으로 통일한다."""
    if not tag:
        return set()
    raw = [tag] if isinstance(tag, str) else list(tag)
    out: Set[str] = set()
    for item in raw:
        for part in str(item).split(","):
            cleaned = part.strip().lower()
            if cleaned:
                out.add(cleaned)
    return out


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
        tag: str | Sequence[str] | None = None,
        source: str | None = None,
        ministry: str | None = None,
        agency: str | None = None,
        query: str | None = None,
        deadline_within_days: int | None = None,
        new_within_days: int | None = None,
        relevant_only: bool = False,
        bookmarked_only: bool = False,
        active_only: bool = False,
        sort: str = "published",
    ) -> List[ProjectNotice]:
        """공고를 필터링해 돌려준다.

        `tag`는 문자열 하나 또는 여러 개를 받는다. 여러 개면 **OR**(하나라도 걸리면 포함)로
        묶는다. 관심분야는 서로 배타적이지 않아(예: AI·의료 동시 해당) AND는 거의 0건이 된다.
        """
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
        if ministry:
            wanted = ministry.strip().lower()
            notices = [n for n in notices if (n.ministry or "").strip().lower() == wanted]
        if agency:
            # 전문기관/주관기관(한국연구재단·중소기업기술정보진흥원 등) 기준 필터.
            # 드롭다운 목록은 facets()가 좁혀 주지만, 필터 자체는 어떤 기관 이름이든
            # 받아들인다(URL로 직접 넘긴 나라장터 수요기관도 조회되게).
            wanted = agency.strip().lower()
            notices = [n for n in notices if (n.agency or "").strip().lower() == wanted]
        if bookmarked_only:
            marked = self.bookmarks()
            notices = [n for n in notices if n.dedup_key in marked]
        if new_within_days is not None:
            # "어제 이후 신규" = **공고 게시일**이 최근 N일 이내(한국 날짜 기준).
            #
            # 처음엔 first_seen_at(우리가 처음 수집한 시점)을 썼는데, DB를 처음 채운 날엔
            # 전 건이 '신규'가 되어 필터가 무의미했다(실측: new=7 → 249/249건).
            # 게시일 기준은 수집 시점과 무관하게 항상 같은 답을 준다.
            # 게시일이 없는 소스만 보조로 first_seen_at을 본다.
            cutoff = today_kst() - timedelta(days=new_within_days)
            notices = [n for n in notices if (posted_on(n) or date.min) >= cutoff]
        wanted_tags = normalize_tags(tag)
        if wanted_tags:
            notices = [
                n for n in notices
                if wanted_tags & {t.strip().lower() for t in n.tags}
            ]
        if query:
            q = query.strip().lower()
            notices = [n for n in notices if q in self._searchable(n)]
        if deadline_within_days is not None:
            today = today_kst()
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
            today = today_kst()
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

    def get(self, dedup_key: str) -> Optional[ProjectNotice]:
        """공고 1건 조회(분석 화면용)."""
        return self.repository.get(dedup_key)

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
            "ministries": sorted({n.ministry for n in notices if n.ministry}),
            "agencies": sorted({
                n.agency.strip()
                for n in notices
                if n.agency and n.agency.strip()
                and n.source not in DEMAND_SIDE_AGENCY_SOURCES
            }),
        }

    def purge_expired(self, retention_days: int, *, vacuum: bool = False) -> int:
        """마감이 `retention_days` 이상 지난 공고를 정리한다. 지운 건수를 돌려준다.

        `retention_days <= 0`이면 아무것도 하지 않는다(정책 비활성).
        기준일은 한국 날짜다 — UTC로 계산하면 KST 00~09시에 하루 밀린다.
        """
        if retention_days <= 0:
            return 0
        cutoff = today_kst() - timedelta(days=retention_days)
        removed = self.repository.purge_expired(cutoff)
        # VACUUM은 파일 전체를 다시 쓰므로 실제로 지운 게 있을 때만 돌린다.
        if removed and vacuum:
            self.repository.vacuum()
        return removed

    # --- 북마크 ---
    def bookmarks(self) -> Set[str]:
        getter = getattr(self.repository, "bookmarks", None)
        return getter() if callable(getter) else set()

    def toggle_bookmark(self, dedup_key: str) -> bool:
        return self.repository.toggle_bookmark(dedup_key)

    # --- 내보내기 ---
    def to_csv(self, notices: Iterable[ProjectNotice]) -> str:
        """팀 공유용 CSV. Excel 한글 깨짐 방지를 위해 호출부에서 UTF-8 BOM을 붙인다."""
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow([
            "마감일", "D-day", "제목", "세부/요약", "기관", "부처",
            "출처", "유형", "관심분야", "게시일", "원문링크",
        ])
        today = today_kst()
        for n in notices:
            if n.deadline:
                dday = (n.deadline.date() - today).days
                dday_txt = f"D-{dday}" if dday >= 0 else "마감"
            else:
                dday_txt = ""
            writer.writerow([
                n.deadline.date().isoformat() if n.deadline else "",
                dday_txt,
                n.title,
                n.summary or "",
                n.agency or "",
                n.ministry or "",
                n.source,
                n.category,
                ",".join(n.tags),
                n.published_at.date().isoformat() if n.published_at else "",
                n.source_url,
            ])
        return buf.getvalue()

    def digest(self, *, new_within_days: int = 1, deadline_within_days: int = 7) -> Dict[str, Any]:
        """다이제스트용 요약: 신규 공고 + 마감 임박 공고."""
        return {
            "generated_at": utc_now(),
            "today": today_kst(),
            "new": self.list_notices(new_within_days=new_within_days, sort="deadline"),
            "closing": self.list_notices(
                deadline_within_days=deadline_within_days, sort="deadline"
            ),
        }

    def stats(self) -> Dict[str, object]:
        notices = self.repository.all()
        last = max((n.last_seen_at for n in notices if n.last_seen_at), default=None)
        relevant = sum(1 for n in notices if n.tags)
        return {"total": len(notices), "relevant": relevant, "last_collected": last}

    def source_status(self, *, history: int = 12) -> List[Dict[str, Any]]:
        """대시보드용 소스별 수집 상태. 이력 테이블이 없으면 빈 목록."""
        getter = getattr(self.repository, "source_status", None)
        return getter(history=history) if callable(getter) else []

    def source_coverage(self) -> List[Dict[str, Any]]:
        """소스별 보유 공고 수와 마감일 확보율(수집 품질 지표)."""
        notices = self.repository.all()
        out: List[Dict[str, Any]] = []
        for source in sorted({n.source for n in notices}):
            group = [n for n in notices if n.source == source]
            with_deadline = sum(1 for n in group if n.deadline)
            tagged = sum(1 for n in group if n.tags)
            out.append({
                "source": source,
                "total": len(group),
                "with_deadline": with_deadline,
                "deadline_rate": round(with_deadline / len(group) * 100) if group else 0,
                "tagged": tagged,
            })
        return out
