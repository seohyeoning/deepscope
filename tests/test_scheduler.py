from datetime import datetime
from pathlib import Path
from typing import List

from src.deepscope.adapters.base import SourceAdapter
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice
from src.deepscope.runner import CollectionRunner
from src.deepscope.scheduler import CollectionScheduler
from src.deepscope.service import NoticeBoardService


class _OkAdapter(SourceAdapter):
    name = "정상소스"

    def fetch(self) -> List[ProjectNotice]:
        return [ProjectNotice(
            id="1", title="공고", source="정상소스", source_url="https://example.com/1",
            category="R&D", notice_type="R&D", published_at=datetime(2026, 7, 24),
        )]


class _FailAdapter(SourceAdapter):
    name = "실패소스"

    def fetch(self) -> List[ProjectNotice]:
        raise RuntimeError("네트워크 오류")


def test_scheduler_run_once_collects_and_alerts(tmp_path: Path) -> None:
    svc = NoticeBoardService(SqliteRepository(tmp_path / "s.db"))
    runner = CollectionRunner(svc, [_OkAdapter(), _FailAdapter()])
    alerts: List[str] = []
    sched = CollectionScheduler(svc, runner=runner, alerter=alerts.append, interval_hours=6)

    result = sched.run_once()

    assert result.total_new == 1
    assert svc.repository.count() == 1          # 실패 소스가 있어도 정상분은 저장
    assert len(alerts) == 1 and "실패소스" in alerts[0]


def test_scheduler_no_alert_when_all_ok(tmp_path: Path) -> None:
    svc = NoticeBoardService(SqliteRepository(tmp_path / "s.db"))
    runner = CollectionRunner(svc, [_OkAdapter()])
    alerts: List[str] = []
    sched = CollectionScheduler(svc, runner=runner, alerter=alerts.append)

    sched.run_once()

    assert alerts == []
