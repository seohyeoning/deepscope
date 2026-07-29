"""NTIS 조회 결과 캐시(SQLite).

NTIS 호출은 건당 1초 이상 걸리고 초당 30회 상한이 있다. 공고 하나를 열 때
①과제검색 + ⑧연관컨텐츠 여러 번 + ③기관현황을 부르면 매 조회가 수 초짜리가 되므로,
결과를 TTL과 함께 캐시한다.

공고 저장소(`core/storage.py`)와 같은 DB 파일을 쓰되 테이블을 분리한다.
캐시는 언제 비워도 되는 데이터라 실패 시 조용히 통과시킨다(조회를 막지 않는다).
"""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any, Optional

from ..models import utc_now

logger = logging.getLogger("deepscope.insights.cache")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ntis_cache (
    cache_key  TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    stored_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ntis_cache_stored_at ON ntis_cache(stored_at);
"""


class NtisCache:
    """TTL 기반 JSON 캐시."""

    def __init__(self, path: str | Path | None = None, *, ttl_hours: int = 24) -> None:
        self.path = Path(path or "data/deepscope.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl = timedelta(hours=ttl_hours)
        conn = self._connect()
        try:
            conn.executescript(_SCHEMA)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def get(self, key: str) -> Optional[Any]:
        """캐시 적중이면 값을, 없거나 만료면 None."""
        try:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT payload, stored_at FROM ntis_cache WHERE cache_key = ?", (key,)
                ).fetchone()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("NTIS 캐시 읽기 실패(무시하고 원본 조회): %s", exc)
            return None
        if row is None:
            return None
        try:
            stored_at = utc_now().fromisoformat(row["stored_at"])
        except (TypeError, ValueError):
            return None
        if utc_now() - stored_at > self.ttl:
            return None
        try:
            return json.loads(row["payload"])
        except json.JSONDecodeError:
            return None

    def set(self, key: str, value: Any) -> None:
        try:
            payload = json.dumps(value, ensure_ascii=False, default=str)
        except (TypeError, ValueError) as exc:
            logger.warning("NTIS 캐시 직렬화 실패(저장 생략): %s", exc)
            return
        try:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO ntis_cache (cache_key, payload, stored_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(cache_key) DO UPDATE SET payload=excluded.payload, "
                    "stored_at=excluded.stored_at",
                    (key, payload, utc_now().isoformat()),
                )
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("NTIS 캐시 저장 실패(무시): %s", exc)

    def purge_expired(self) -> int:
        cutoff = (utc_now() - self.ttl).isoformat()
        try:
            conn = self._connect()
            try:
                cur = conn.execute("DELETE FROM ntis_cache WHERE stored_at < ?", (cutoff,))
                conn.commit()
                return cur.rowcount
            finally:
                conn.close()
        except sqlite3.Error as exc:
            logger.warning("NTIS 캐시 정리 실패: %s", exc)
            return 0
