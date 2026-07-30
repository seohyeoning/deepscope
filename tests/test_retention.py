"""보존 정책 — 마감이 오래 지난 공고 정리(리소스 관리)."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from src.deepscope.app import create_app
from src.deepscope.core.config import Settings
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice, today_kst, utc_now
from src.deepscope.scheduler import CollectionScheduler
from src.deepscope.service import NoticeBoardService


def _notice(key: str, *, days: int | None) -> ProjectNotice:
    """`days`가 음수면 그만큼 지난 마감, None이면 마감일 없음(상시모집)."""
    deadline = None if days is None else utc_now() + timedelta(days=days)
    return ProjectNotice(
        id=key, title=f"공고 {key}", source="IRIS",
        source_url=f"https://example.com/{key}", category="R&D", notice_type="R&D",
        published_at=utc_now() - timedelta(days=200), deadline=deadline,
    )


def _svc(tmp_path: Path) -> NoticeBoardService:
    svc = NoticeBoardService(SqliteRepository(tmp_path / "ret.db"))
    for key, days in [
        ("fresh", 10),        # 아직 안 지남
        ("today", 0),         # 오늘 마감
        ("recent", -5),       # 5일 전 마감 (유예 내)
        ("old", -60),         # 60일 전 마감 (정리 대상)
        ("ancient", -400),    # 400일 전 마감 (정리 대상)
        ("always", None),     # 마감일 없음 — 상시모집, 절대 지우면 안 됨
    ]:
        svc.ingest(_notice(key, days=days))
    return svc


def _keys(svc: NoticeBoardService) -> set[str]:
    return {n.id for n in svc.list_notices()}


def test_purge_removes_only_long_expired(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    removed = svc.purge_expired(30)
    assert removed == 2
    assert _keys(svc) == {"fresh", "today", "recent", "always"}


def test_purge_never_touches_notices_without_deadline(tmp_path: Path) -> None:
    """마감일 없음 = 상시·수시 모집이거나 원본 미제공. 지나간 공고가 아니다."""
    svc = _svc(tmp_path)
    svc.purge_expired(1)
    assert "always" in _keys(svc)


def test_purge_keeps_bookmarked_even_when_expired(tmp_path: Path) -> None:
    """사용자가 일부러 담아둔 공고는 마감이 지나도 남긴다(prune_missing과 같은 원칙)."""
    svc = _svc(tmp_path)
    ancient = next(n for n in svc.list_notices() if n.id == "ancient")
    svc.toggle_bookmark(ancient.dedup_key)
    removed = svc.purge_expired(30)
    assert removed == 1                      # old만 삭제
    assert "ancient" in _keys(svc)


def test_purge_disabled_when_days_not_positive(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    assert svc.purge_expired(0) == 0
    assert svc.purge_expired(-1) == 0
    assert len(_keys(svc)) == 6


def test_purge_is_idempotent(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    assert svc.purge_expired(30) == 2
    assert svc.purge_expired(30) == 0


def test_purge_boundary_keeps_cutoff_day(tmp_path: Path) -> None:
    """경계일(정확히 유예 마지막 날)은 보존한다 — 하루 일찍 지우면 안 된다."""
    svc = NoticeBoardService(SqliteRepository(tmp_path / "edge.db"))
    cutoff_day = today_kst() - timedelta(days=30)
    svc.ingest(ProjectNotice(
        id="edge", title="경계", source="IRIS", source_url="https://example.com/edge",
        category="R&D", notice_type="R&D", published_at=utc_now(),
        deadline=f"{cutoff_day.isoformat()}T23:59:00",
    ))
    assert svc.purge_expired(30) == 0
    assert svc.purge_expired(29) == 1


def test_vacuum_runs_without_error(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    removed = svc.purge_expired(30, vacuum=True)
    assert removed == 2
    assert _keys(svc) == {"fresh", "today", "recent", "always"}


# --- 스케줄러 연동 ----------------------------------------------------------
class _StubRunner:
    def __init__(self) -> None:
        self.calls = 0

    def run(self):
        self.calls += 1

        class _R:
            failures: list = []

            def report(self):
                return "stub"

        return _R()


def test_scheduler_purges_after_each_collection(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    sched = CollectionScheduler(
        svc, runner=_StubRunner(),
        settings=Settings(retention_days=30, storage_path=str(tmp_path / "ret.db")),
        alerter=lambda msg: None,
    )
    sched.run_once()
    assert _keys(svc) == {"fresh", "today", "recent", "always"}


def test_scheduler_skips_purge_when_disabled(tmp_path: Path) -> None:
    svc = _svc(tmp_path)
    sched = CollectionScheduler(
        svc, runner=_StubRunner(),
        settings=Settings(retention_days=0, storage_path=str(tmp_path / "ret.db")),
        alerter=lambda msg: None,
    )
    sched.run_once()
    assert len(_keys(svc)) == 6


def test_scheduler_purge_failure_does_not_break_collection(tmp_path: Path) -> None:
    """정리는 부가 작업 — 실패해도 수집 결과를 잃지 않아야 한다."""
    svc = _svc(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("디스크 오류")

    svc.purge_expired = boom  # type: ignore[method-assign]
    runner = _StubRunner()
    sched = CollectionScheduler(
        svc, runner=runner,
        settings=Settings(retention_days=30, storage_path=str(tmp_path / "ret.db")),
        alerter=lambda msg: None,
    )
    sched.run_once()             # 예외가 밖으로 새면 실패
    assert runner.calls == 1


# --- 화면·API 노출 ----------------------------------------------------------
def test_footer_explains_retention_and_bookmark_escape(tmp_path: Path) -> None:
    """데이터를 지우는 정책이므로 사용자에게 반드시 알려야 한다."""
    from src.deepscope.web import render_board

    body = render_board(
        [], {"sources": [], "categories": [], "tags": [], "ministries": [], "agencies": []},
        {}, {"total": 0, "relevant": 0}, retention_days=30,
    )
    assert "30일" in body
    assert "관심 공고" in body


def test_footer_hides_retention_when_disabled() -> None:
    from src.deepscope.web import render_board

    body = render_board(
        [], {"sources": [], "categories": [], "tags": [], "ministries": [], "agencies": []},
        {}, {"total": 0, "relevant": 0}, retention_days=0,
    )
    assert "자동으로 정리됩니다" not in body


def test_status_page_and_api_expose_retention(tmp_path: Path) -> None:
    client = TestClient(create_app(_svc(tmp_path)))
    assert "보존 정책" in client.get("/status").text
    for path in ("/api/status", "/health"):
        assert "retention_days" in client.get(path).json(), path
