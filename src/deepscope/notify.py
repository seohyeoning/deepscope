from __future__ import annotations

import logging
from typing import Optional

import httpx

from .core.config import Settings, get_settings

logger = logging.getLogger("deepscope.notify")


def send_alert(message: str, settings: Optional[Settings] = None) -> None:
    """실패/이상 상황을 알린다.

    항상 로그를 남기고, Slack Webhook이 설정돼 있으면 추가로 전송한다.
    전송 실패는 삼켜서(로그만) 수집 파이프라인을 막지 않는다.
    """
    settings = settings or get_settings()
    logger.warning("[ALERT] %s", message)

    webhook = settings.slack_webhook
    if not webhook:
        return
    try:
        httpx.post(webhook, json={"text": message}, timeout=10.0)
    except Exception as exc:  # noqa: BLE001 - 알림 실패가 본 작업을 막으면 안 됨
        logger.error("Slack 알림 전송 실패: %s", exc)
