from pathlib import Path

from src.deepscope.core.config import Settings, get_settings
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice
from datetime import datetime


def test_storage_round_trip(tmp_path: Path) -> None:
    repo = SqliteRepository(tmp_path / "deepscope.db")
    notice = ProjectNotice(
        id="storage-1",
        title="저장소 테스트 공고",
        source="IRIS",
        source_url="https://example.com/storage",
        category="R&D",
        notice_type="R&D",
        published_at=datetime(2026, 7, 24),
        tags=["AI"],
    )

    assert repo.upsert(notice) is True  # 최초 삽입
    loaded = repo.all()
    assert len(loaded) == 1
    assert loaded[0].title == "저장소 테스트 공고"

    # 같은 원문 URL 재수집 시 신규가 아니라 갱신(중복 미증가)
    assert repo.upsert(notice) is False
    assert repo.count() == 1


def test_storage_preserves_new_fields(tmp_path: Path) -> None:
    repo = SqliteRepository(tmp_path / "deepscope.db")
    notice = ProjectNotice(
        id="storage-2",
        title="마감일 있는 공고",
        source="KHIDI",
        source_url="https://example.com/deadline",
        category="R&D",
        notice_type="R&D",
        published_at=datetime(2026, 7, 24),
        tags=["의료", "AI"],
        agency="한국보건산업진흥원",
        deadline=datetime(2026, 8, 31),
        external_id="KHIDI-2026-001",
        raw_json={"원문": "..."},
    )

    repo.upsert(notice)
    loaded = repo.all()[0]
    assert loaded.agency == "한국보건산업진흥원"
    assert loaded.deadline is not None and loaded.deadline.year == 2026
    assert loaded.external_id == "KHIDI-2026-001"
    assert loaded.raw_json == {"원문": "..."}
    assert loaded.first_seen_at is not None
    assert loaded.last_seen_at is not None


def test_settings_defaults() -> None:
    settings = Settings()
    assert settings.refresh_interval_hours >= 1
    assert settings.host == "127.0.0.1"
    assert settings.public_url.startswith("http")

    runtime_settings = get_settings()
    assert runtime_settings.host == settings.host


def test_startup_log_shows_server_link(tmp_path, monkeypatch, caplog) -> None:
    from fastapi.testclient import TestClient

    from src.deepscope import app as app_mod
    from src.deepscope.app import create_app
    from src.deepscope.release_notes import CURRENT_VERSION

    settings = Settings(
        storage_path=str(tmp_path / "startup.db"),
        public_url="http://localhost:8123",
    )
    monkeypatch.setattr(app_mod, "get_settings", lambda: settings)
    with caplog.at_level("INFO", logger="deepscope"):
        with TestClient(create_app()):
            pass
    assert f"DeepScope v{CURRENT_VERSION} server: http://localhost:8123" in caplog.text


def test_docker_launcher_passes_detected_lan_url() -> None:
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    launcher = Path("scripts/start_docker.ps1").read_text(encoding="utf-8")
    command = Path("scripts/start_docker.cmd").read_text(encoding="utf-8")

    assert "${DEEPSCOPE_PORT:-8000}:8000" in compose
    assert (
        "${DEEPSCOPE_PUBLIC_URL:-http://localhost:8000}"
        in compose
    )
    assert "Get-DeepScopeLanAddress" in launcher
    assert "NetworkInterface]::GetAllNetworkInterfaces()" in launcher
    assert '$env:DEEPSCOPE_PUBLIC_URL = "http://${hostAddress}:$Port"' in launcher
    assert "docker compose up -d --build --remove-orphans" in launcher
    assert "-ExecutionPolicy Bypass" in command
    assert "start_docker.ps1" in command
