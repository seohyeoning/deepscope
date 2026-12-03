from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Callable, Optional

from apscheduler.schedulers.background import BackgroundScheduler

from .core.config import Settings, get_settings
from .notify import send_alert
from .runner import COLLECTION_LOCK, CollectionRunResult, CollectionRunner, build_default_runner
from .service import NoticeBoardService

logger = logging.getLogger("deepscope.scheduler")


class CollectionScheduler:
    """정기 수집 스케줄러.

    APScheduler로 `refresh_interval_hours` 간격마다 수집을 실행하고, 결과를 로그로
    남긴다. 실패한 소스가 있으면 알림(로그 + 선택적 Slack)을 보낸다.
    테스트/주입을 위해 runner와 alerter를 교체할 수 있다.
    """

    def __init__(
        self,
        service: NoticeBoardService,
        *,
        runner: Optional[CollectionRunner] = None,
        settings: Optional[Settings] = None,
        interval_hours: Optional[int] = None,
        alerter: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.service = service
        self.runner = runner or build_default_runner(service, self.settings)
        self.interval_hours = interval_hours or self.settings.refresh_interval_hours
        self._alerter = alerter or (lambda msg: send_alert(msg, self.settings))
        self._scheduler = BackgroundScheduler(timezone="UTC")

    def run_once(self) -> CollectionRunResult:
        """수집 1회 실행 + 보존 정책 정리 + 로그 + 실패 알림.

        수동 수집이 진행 중이면 끝날 때까지 기다렸다가 실행한다(중복 실행 방지).
        """
        with COLLECTION_LOCK:
            result = self.runner.run()
            logger.info("수집 결과 | %s", result.report().replace("\n", " | "))
            self.purge_once()
        if result.failures:
            lines = "\n".join(f.summary() for f in result.failures)
            self._alerter(f"[DeepScope] 수집 실패 소스 {len(result.failures)}개\n{lines}")
        return result

    def purge_once(self) -> int:
        """마감이 오래 지난 공고를 정리한다(수집 직후 실행).

        수집과 분리해 두어 실패해도 수집 결과를 잃지 않는다 — 정리는 부가 작업이므로
        예외가 나도 알림까지 막지 않고 경고만 남긴다.
        """
        days = self.settings.retention_days
        if days <= 0:
            return 0
        try:
            removed = self.service.purge_expired(days, vacuum=True)
        except Exception:  # noqa: BLE001 - 정리 실패가 수집을 망치지 않게 한다
            logger.warning("보존 정책 정리 실패(수집은 정상)", exc_info=True)
            return 0
        if removed:
            logger.info("보존 정책 정리 | 마감 %d일 초과 공고 %d건 삭제", days, removed)
        return removed

    def start(self) -> None:
        """즉시 1회 + 이후 주기 실행을 백그라운드로 시작."""
        self._scheduler.add_job(
            self.run_once, "interval", hours=self.interval_hours, id="collect",
            max_instances=1, coalesce=True,
        )
        self._scheduler.add_job(
            self.run_once, "date",
            run_date=datetime.now(timezone.utc), id="collect_initial",
        )
        self._scheduler.start()
        logger.info("수집 스케줄러 시작: %s시간 간격", self.interval_hours)

    def shutdown(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
