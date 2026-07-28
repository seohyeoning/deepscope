from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .adapters.base import SourceAdapter
from .adapters.bizinfo import BizinfoAdapter
from .adapters.iris import IrisAdapter
from .adapters.khidi import KhidiAdapter
from .adapters.narajangteo import NarajangteoAdapter
from .core.config import Settings, get_settings
from .core.storage import SqliteRepository
from .models import utc_now
from .service import NoticeBoardService


@dataclass
class SourceRunResult:
    source: str
    fetched: int = 0
    new: int = 0
    updated: int = 0
    ok: bool = True
    error: Optional[str] = None

    def summary(self) -> str:
        if not self.ok:
            return f"{self.source}: 실패 ({self.error})"
        return f"{self.source}: fetched={self.fetched} new={self.new} updated={self.updated}"


@dataclass
class CollectionRunResult:
    results: List[SourceRunResult] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""

    @property
    def total_fetched(self) -> int:
        return sum(r.fetched for r in self.results)

    @property
    def total_new(self) -> int:
        return sum(r.new for r in self.results)

    @property
    def failures(self) -> List[SourceRunResult]:
        return [r for r in self.results if not r.ok]

    def report(self) -> str:
        lines = [r.summary() for r in self.results]
        lines.append(
            f"합계: fetched={self.total_fetched} new={self.total_new} "
            f"실패소스={len(self.failures)}"
        )
        return "\n".join(lines)


class CollectionRunner:
    """등록된 어댑터들을 실행해 공고를 수집·저장한다.

    소스별로 try/except로 격리하여, 한 소스가 실패해도 나머지는 계속 수집한다
    (누락 방지 + 실패 가시화).
    """

    def __init__(self, service: NoticeBoardService, adapters: List[SourceAdapter]) -> None:
        self.service = service
        self.adapters = adapters

    def run(self) -> CollectionRunResult:
        run = CollectionRunResult(started_at=utc_now().isoformat())
        for adapter in self.adapters:
            result = SourceRunResult(source=getattr(adapter, "name", adapter.__class__.__name__))
            try:
                notices = adapter.fetch()
                result.fetched = len(notices)
                for notice in notices:
                    is_new = self.service.ingest(notice)
                    if is_new:
                        result.new += 1
                    else:
                        result.updated += 1
            except Exception as exc:  # noqa: BLE001 - 소스별 실패 격리가 목적
                result.ok = False
                result.error = f"{type(exc).__name__}: {exc}"
            run.results.append(result)
        run.finished_at = utc_now().isoformat()
        return run


def build_default_runner(
    service: NoticeBoardService, settings: Optional[Settings] = None
) -> CollectionRunner:
    """설정에 존재하는 인증키에 따라 사용 가능한 어댑터를 조립한다.

    키가 없으면 해당 소스는 제외한다(로그로 가시화). 새 어댑터(나라장터·K-Startup·
    IRIS 크롤러 등)는 여기에 등록해 확장한다.
    """
    settings = settings or get_settings()
    adapters: List[SourceAdapter] = []
    adapters.append(IrisAdapter())  # R&D 핵심, robots 허용 · 키 불필요
    adapters.append(KhidiAdapter())
    if settings.data_go_kr_key:
        adapters.append(NarajangteoAdapter(settings.data_go_kr_key))
    if settings.bizinfo_crtfc_key:
        adapters.append(BizinfoAdapter(settings.bizinfo_crtfc_key))
    # TODO(Phase 2 이후): K-Startup 어댑터 추가
    return CollectionRunner(service, adapters)


def main() -> None:
    """수동 수집 실행: `python -m src.deepscope.runner`"""
    settings = get_settings()
    service = NoticeBoardService(SqliteRepository(settings.storage_path))
    runner = build_default_runner(service, settings)
    if not runner.adapters:
        print("등록된 수집 어댑터가 없습니다. .env의 인증키(DEEPSCOPE_BIZINFO_CRTFC_KEY 등)를 확인하세요.")
        return
    print(f"수집 시작 — 어댑터 {len(runner.adapters)}개, 저장소 {settings.storage_path}")
    result = runner.run()
    print(result.report())


if __name__ == "__main__":
    main()
