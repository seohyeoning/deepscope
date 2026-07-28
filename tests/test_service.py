from datetime import datetime
from pathlib import Path

from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice
from src.deepscope.service import NoticeBoardService


def test_filter_and_deduplication(tmp_path: Path) -> None:
    service = NoticeBoardService(SqliteRepository(tmp_path / "deepscope.db"))
    service.ingest(
        ProjectNotice(
            id="1",
            title="AI 의료 데이터 분석 R&D",
            source="IRIS",
            source_url="https://example.com/1",
            category="R&D",
            notice_type="R&D",
            published_at=datetime(2026, 7, 24),
            tags=["AI", "의료"],
        )
    )
    service.ingest(
        ProjectNotice(
            id="2",
            title="AI 의료 데이터 분석 R&D",
            source="IRIS",
            source_url="https://example.com/1",
            category="R&D",
            notice_type="R&D",
            published_at=datetime(2026, 7, 25),
            tags=["AI", "의료"],
        )
    )
    service.ingest(
        ProjectNotice(
            id="3",
            title="NIPA 디지털 전환 공고",
            source="NIPA",
            source_url="https://example.com/2",
            category="non-R&D",
            notice_type="non-R&D",
            published_at=datetime(2026, 7, 26),
            tags=["디지털", "AI"],
        )
    )

    notices = service.list_notices(category="R&D")
    assert len(notices) == 1
    assert notices[0].title == "AI 의료 데이터 분석 R&D"

    deduped = service.deduplicate()
    assert len(deduped) == 2
