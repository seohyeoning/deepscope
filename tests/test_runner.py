from datetime import datetime
from pathlib import Path
from typing import List

from src.deepscope.adapters.base import SourceAdapter
from src.deepscope.core.storage import SqliteRepository
from src.deepscope.models import ProjectNotice
from src.deepscope.runner import CollectionRunner
from src.deepscope.service import NoticeBoardService


def _notice(url: str, title: str = "공고") -> ProjectNotice:
    return ProjectNotice(
        id=url, title=title, source="테스트", source_url=url,
        category="R&D", notice_type="R&D", published_at=datetime(2026, 7, 24),
    )


class FakeAdapter(SourceAdapter):
    name = "정상소스"

    def __init__(self, notices: List[ProjectNotice]) -> None:
        self._notices = notices

    def fetch(self) -> List[ProjectNotice]:
        return self._notices


class FailingAdapter(SourceAdapter):
    name = "실패소스"

    def fetch(self) -> List[ProjectNotice]:
        raise RuntimeError("네트워크 오류")


def test_runner_upserts_and_isolates_failures(tmp_path: Path) -> None:
    service = NoticeBoardService(SqliteRepository(tmp_path / "run.db"))
    good = FakeAdapter([_notice("https://x/1"), _notice("https://x/2")])
    bad = FailingAdapter()

    result = CollectionRunner(service, [good, bad]).run()

    # 실패 소스가 있어도 정상 소스는 수집됨 (격리)
    assert result.total_fetched == 2
    assert result.total_new == 2
    assert len(result.failures) == 1
    assert result.failures[0].source == "실패소스"
    assert service.repository.count() == 2


def test_runner_dedup_on_rerun(tmp_path: Path) -> None:
    service = NoticeBoardService(SqliteRepository(tmp_path / "run.db"))
    adapter = FakeAdapter([_notice("https://x/1"), _notice("https://x/2")])
    runner = CollectionRunner(service, [adapter])

    first = runner.run()
    second = runner.run()  # 재수집

    assert first.total_new == 2
    assert second.total_new == 0  # 중복은 신규가 아니라 갱신
    assert second.results[0].updated == 2
    assert service.repository.count() == 2  # 중복 누적 없음


def test_redact_secrets_masks_keys_in_error_urls() -> None:
    """HTTP 예외 메시지의 인증키는 로그/Slack으로 나가기 전에 가려져야 한다."""
    from src.deepscope.runner import redact_secrets

    raw = (
        "HTTPStatusError: Client error '403 Forbidden' for url "
        "'https://apis.data.go.kr/1230000/ad/x?serviceKey=74ad77f1be5386264a&type=json'"
    )
    out = redact_secrets(raw)
    assert "74ad77f1be5386264a" not in out
    assert "serviceKey=<redacted>" in out
    assert "type=json" in out  # 무관한 파라미터는 보존


def test_redact_secrets_covers_all_known_key_params() -> None:
    from src.deepscope.runner import redact_secrets

    for param in ("serviceKey", "crtfcKey", "apprvKey", "apiKey", "authKey"):
        assert "SECRET" not in redact_secrets(f"https://x/y?{param}=SECRET&a=1")


def test_collection_runner_redacts_adapter_failures() -> None:
    """어댑터가 키 노출 예외를 던져도 result.error에 키가 남으면 안 된다."""
    from src.deepscope.runner import CollectionRunner

    class LeakyAdapter:
        name = "leaky"

        def fetch(self):
            raise RuntimeError("GET https://x/y?apprvKey=TOPSECRET failed")

    run = CollectionRunner(service=None, adapters=[LeakyAdapter()]).run()
    assert "TOPSECRET" not in run.results[0].error
    assert "TOPSECRET" not in run.report()
