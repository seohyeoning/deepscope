from datetime import datetime
from pathlib import Path

from src.deepscope.collector import NoticeCollector
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice
from src.deepscope.service import NoticeBoardService
from src.deepscope.sources import SourceConfig
from fastapi.testclient import TestClient

from src.deepscope.app import create_app


def test_api_returns_latest_notices(tmp_path: Path) -> None:
    service = NoticeBoardService(SqliteRepository(tmp_path / "deepscope.db"))
    service.ingest(
        ProjectNotice(
            id="demo-1",
            title="의료 AI R&D 공고",
            source="IRIS",
            source_url="https://example.com/notice-1",
            category="R&D",
            notice_type="R&D",
            published_at=datetime(2026, 7, 25),
            tags=["AI", "의료"],
        )
    )

    app = create_app(service)
    client = TestClient(app)

    response = client.get("/api/notices")
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["notices"][0]["title"] == "의료 AI R&D 공고"


def test_collector_builds_notice_from_source() -> None:
    collector = NoticeCollector()
    source = SourceConfig(
        name="IRIS",
        category="R&D",
        url="https://example.com/iris",
        notes="test",
    )

    notice = collector.build_notice_from_source(
        source,
        title="의료 AI 과제 공고",
        link="https://example.com/iris/notice",
        published_at=datetime(2026, 7, 24),
    )

    assert notice.source == "IRIS"
    assert notice.source_url == "https://example.com/iris/notice"
    assert notice.category == "R&D"


def test_collector_id_is_deterministic() -> None:
    source = SourceConfig(name="IRIS", category="R&D", url="https://example.com/iris", notes="test")
    link = "https://example.com/iris/notice-42"

    id_a = NoticeCollector().build_notice_from_source(
        source, title="A", link=link, published_at=datetime(2026, 7, 24)
    ).id
    id_b = NoticeCollector().build_notice_from_source(
        source, title="B", link=link, published_at=datetime(2026, 7, 25)
    ).id

    # 같은 링크는 실행/인스턴스와 무관하게 같은 id를 가져야 재수집 시 중복이 생기지 않는다.
    assert id_a == id_b


def test_dedup_key_stable_across_url_variants() -> None:
    a = ProjectNotice(
        id="x", title="t", source="IRIS", source_url="https://Example.com/a/",
        category="R&D", notice_type="R&D", published_at=datetime(2026, 7, 24),
    )
    b = ProjectNotice(
        id="y", title="t2", source="IRIS", source_url="https://example.com/a",
        category="R&D", notice_type="R&D", published_at=datetime(2026, 7, 25),
    )
    # 대소문자/후행 슬래시 차이는 같은 공고로 취급되어야 한다.
    assert a.dedup_key == b.dedup_key
