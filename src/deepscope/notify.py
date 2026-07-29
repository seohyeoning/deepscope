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


def _line(notice, today) -> str:
    dday = ""
    if notice.deadline:
        days = (notice.deadline.date() - today).days
        dday = f"[D-{days}] " if days >= 0 else "[마감] "
    tags = f" ({', '.join(notice.tags)})" if notice.tags else ""
    return f"- {dday}{notice.title}{tags}\n  {notice.source} · {notice.agency or '-'} · {notice.source_url}"


def build_digest(payload: dict, *, limit: int = 20) -> str:
    """다이제스트 본문(플레인 텍스트). Slack/메일 양쪽에 그대로 쓴다."""
    today = payload.get("today") or payload["generated_at"].date()
    new = payload.get("new") or []
    closing = payload.get("closing") or []

    parts = [f"[DeepScope] {today.isoformat()} 공고 다이제스트", ""]
    parts.append(f"■ 신규 공고 {len(new)}건")
    if new:
        parts += [_line(n, today) for n in new[:limit]]
        if len(new) > limit:
            parts.append(f"  … 외 {len(new) - limit}건")
    else:
        parts.append("- 없음")
    parts += ["", f"■ 마감 임박(7일 이내) {len(closing)}건"]
    if closing:
        parts += [_line(n, today) for n in closing[:limit]]
        if len(closing) > limit:
            parts.append(f"  … 외 {len(closing) - limit}건")
    else:
        parts.append("- 없음")
    return "\n".join(parts)


def send_digest(payload: dict, settings: Optional[Settings] = None, *, limit: int = 20) -> str:
    """다이제스트를 로그 + (설정 시) Slack으로 보낸다.

    메일 발송은 사내 SMTP 정보가 필요해 아직 붙이지 않았다. 본문은 그대로
    재사용 가능하므로 SMTP가 정해지면 이 함수에서 분기하면 된다.
    """
    body = build_digest(payload, limit=limit)
    settings = settings or get_settings()
    logger.info("[DIGEST]\n%s", body)
    webhook = settings.slack_webhook
    if webhook:
        try:
            httpx.post(webhook, json={"text": body}, timeout=10.0)
        except Exception as exc:  # noqa: BLE001 - 알림 실패가 본 작업을 막으면 안 됨
            logger.error("다이제스트 전송 실패: %s", exc)
    return body
