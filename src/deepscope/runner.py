from __future__ import annotations

import logging
import re
import sys
import threading
from dataclasses import dataclass, field
from typing import List, Optional

from .adapters.base import SourceAdapter
from .adapters.bizinfo import BizinfoAdapter
from .adapters.iris import IrisAdapter
from .adapters.institutional import (
    CompaAdapter,
    KetepAdapter,
    MfdsAdapter,
    SmtechAdapter,
    TipaAdapter,
)
from .adapters.khidi import KhidiAdapter
from .adapters.kstartup import KstartupAdapter
from .adapters.narajangteo import NarajangteoAdapter
from .core.config import Settings, get_settings
from .core.storage import SqliteRepository
from .models import utc_now
from .service import NoticeBoardService

logger = logging.getLogger("deepscope.runner")

# 정기 수집(스케줄러)과 대시보드 수동 수집이 동시에 돌면 같은 소스를 중복 저장·정리하게 된다.
# 프로세스 안의 모든 수집 경로가 이 락 하나를 공유해 한 번에 하나만 실행되도록 한다.
COLLECTION_LOCK = threading.Lock()


# HTTP 예외 메시지에는 요청 URL이 통째로 들어가고, 거기엔 인증키가 붙어 있다.
# 이 문자열은 로그와 Slack 알림으로 나가므로 반드시 마스킹한다.
_SECRET_IN_URL = re.compile(
    r"((?:serviceKey|crtfcKey|apprvKey|apiKey|authKey|access_token)=)[^&\s'\"]+",
    re.IGNORECASE,
)


def redact_secrets(text: str) -> str:
    """에러 메시지·URL에 노출된 인증키를 가린다."""
    return _SECRET_IN_URL.sub(r"\1<redacted>", text)


@dataclass
class SourceRunResult:
    source: str
    fetched: int = 0
    new: int = 0
    updated: int = 0
    removed: int = 0
    ok: bool = True
    error: Optional[str] = None

    def summary(self) -> str:
        if not self.ok:
            return f"{self.source}: 실패 ({self.error})"
        removed = f" removed={self.removed}" if self.removed else ""
        return (f"{self.source}: fetched={self.fetched} new={self.new} "
                f"updated={self.updated}{removed}")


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
                # 전량 수집 소스는 이번에 안 나온 공고를 정리한다(마감분·고아 레코드).
                if getattr(adapter, "exhaustive", False) and notices:
                    result.removed = self._prune(result.source, {n.dedup_key for n in notices})
            except Exception as exc:  # noqa: BLE001 - 소스별 실패 격리가 목적
                result.ok = False
                result.error = redact_secrets(f"{type(exc).__name__}: {exc}")
            run.results.append(result)
        run.finished_at = utc_now().isoformat()
        self._persist(run)
        return run

    def _prune(self, source: str, keep: set) -> int:
        """전량 수집 소스의 사라진 공고를 정리한다. 실패해도 수집은 성공으로 둔다."""
        repository = getattr(self.service, "repository", None)
        if repository is None or not hasattr(repository, "prune_missing"):
            return 0
        try:
            return repository.prune_missing(source, keep)
        except Exception as exc:  # noqa: BLE001 - 정리 실패가 수집을 무효화하면 안 됨
            logger.warning("%s 정리 실패(무시): %s", source, redact_secrets(str(exc)))
            return 0

    def _persist(self, run: CollectionRunResult) -> None:
        """수집 이력을 저장한다(대시보드용).

        이력 기록 실패가 수집을 망치면 안 되므로 예외는 로그만 남기고 삼킨다.
        """
        repository = getattr(self.service, "repository", None)
        if repository is None or not hasattr(repository, "record_runs"):
            return
        try:
            repository.record_runs(
                [
                    {
                        "source": r.source,
                        "ok": int(r.ok),
                        "fetched": r.fetched,
                        "new_count": r.new,
                        "updated": r.updated,
                        "error": r.error,
                    }
                    for r in run.results
                ],
                run.finished_at,
            )
        except Exception as exc:  # noqa: BLE001 - 이력 기록 실패가 수집을 막으면 안 됨
            logger.warning("수집 이력 저장 실패(무시): %s", redact_secrets(str(exc)))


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
    adapters.extend(
        [SmtechAdapter(), TipaAdapter(), CompaAdapter(), KetepAdapter(), MfdsAdapter()]
    )
    if settings.data_go_kr_key:
        adapters.append(NarajangteoAdapter(settings.data_go_kr_key))
    if settings.kstartup_service_key:
        adapters.append(KstartupAdapter(settings.kstartup_service_key))
    if settings.bizinfo_crtfc_key:
        adapters.append(BizinfoAdapter(settings.bizinfo_crtfc_key))
    return CollectionRunner(service, adapters)


def main() -> None:
    """수동 수집 실행: `python -m src.deepscope.runner`"""
    # Windows 기본 콘솔(cp949)은 em-dash 등 한글 외 문자에서 UnicodeEncodeError를
    # 내며 죽는다. 수집 진입점이 콘솔 인코딩 때문에 실패하지 않도록 UTF-8로 고정한다.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, OSError):
            pass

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
