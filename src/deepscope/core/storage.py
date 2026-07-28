from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from ..models import ProjectNotice, utc_now

_SCHEMA = """
CREATE TABLE IF NOT EXISTS notices (
    dedup_key     TEXT PRIMARY KEY,
    id            TEXT NOT NULL,
    title         TEXT NOT NULL,
    source        TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    category      TEXT NOT NULL,
    notice_type   TEXT NOT NULL,
    published_at  TEXT NOT NULL,
    tags          TEXT NOT NULL DEFAULT '[]',
    summary       TEXT,
    is_active     INTEGER NOT NULL DEFAULT 1,
    agency        TEXT,
    deadline      TEXT,
    external_id   TEXT,
    first_seen_at TEXT,
    last_seen_at  TEXT,
    raw_json      TEXT
);
CREATE INDEX IF NOT EXISTS idx_notices_category ON notices(category);
CREATE INDEX IF NOT EXISTS idx_notices_published_at ON notices(published_at);
"""


class SqliteRepository:
    """공고 저장소.

    - 중복 제거는 저장 시점에 dedup_key(원문 URL 기반) PRIMARY KEY 제약으로 처리한다.
      (이전 JsonStorage는 저장 시 무조건 append 하고 조회 시에만 걸러 파일이 오염됐다.)
    - 연결은 **작업 단위로 새로 연다**. FastAPI는 동기 핸들러를 스레드풀에서 실행하고
      스케줄러도 별도 스레드에서 쓰기를 하므로, 단일 커넥션을 공유하면
      "SQLite objects created in a thread can only be used in that same thread" 오류가 난다.
      커넥션 생성 비용은 저트래픽 환경에서 무시할 수준이다.
    """

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or "data/deepscope.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(_SCHEMA)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        # timeout: 스케줄러 쓰기와 API 읽기가 겹칠 때 잠금 대기 (기본 5초).
        conn = sqlite3.connect(str(self.path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    # --- 쓰기 ---
    def upsert(self, notice: ProjectNotice) -> bool:
        """공고를 저장/갱신한다. 신규 삽입이면 True, 기존 갱신이면 False.

        first_seen_at은 최초 삽입 시점을 보존하고, last_seen_at은 매번 갱신한다.
        """
        now = utc_now()
        conn = self._connect()
        try:
            existing = conn.execute(
                "SELECT first_seen_at FROM notices WHERE dedup_key = ?",
                (notice.dedup_key,),
            ).fetchone()
            is_new = existing is None

            if not is_new and existing["first_seen_at"]:
                first_seen_dt = datetime.fromisoformat(existing["first_seen_at"])
            else:
                first_seen_dt = notice.first_seen_at or now
            notice.first_seen_at = first_seen_dt
            notice.last_seen_at = now

            conn.execute(
                """
                INSERT INTO notices (
                    dedup_key, id, title, source, source_url, category, notice_type,
                    published_at, tags, summary, is_active, agency, deadline,
                    external_id, first_seen_at, last_seen_at, raw_json
                ) VALUES (
                    :dedup_key, :id, :title, :source, :source_url, :category, :notice_type,
                    :published_at, :tags, :summary, :is_active, :agency, :deadline,
                    :external_id, :first_seen_at, :last_seen_at, :raw_json
                )
                ON CONFLICT(dedup_key) DO UPDATE SET
                    id           = excluded.id,
                    title        = excluded.title,
                    source       = excluded.source,
                    source_url   = excluded.source_url,
                    category     = excluded.category,
                    notice_type  = excluded.notice_type,
                    published_at = excluded.published_at,
                    tags         = excluded.tags,
                    summary      = excluded.summary,
                    is_active    = excluded.is_active,
                    agency       = excluded.agency,
                    deadline     = excluded.deadline,
                    external_id  = excluded.external_id,
                    last_seen_at = excluded.last_seen_at,
                    raw_json     = excluded.raw_json
                """,
                self._to_row(notice),
            )
            conn.commit()
            return is_new
        finally:
            conn.close()

    # --- 읽기 ---
    def all(self) -> List[ProjectNotice]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM notices").fetchall()
            return [self._from_row(row) for row in rows]
        finally:
            conn.close()

    def count(self) -> int:
        conn = self._connect()
        try:
            return int(conn.execute("SELECT COUNT(*) AS c FROM notices").fetchone()["c"])
        finally:
            conn.close()

    # --- 직렬화 헬퍼 ---
    @staticmethod
    def _to_row(notice: ProjectNotice) -> Dict[str, Any]:
        return {
            "dedup_key": notice.dedup_key,
            "id": notice.id,
            "title": notice.title,
            "source": notice.source,
            "source_url": notice.source_url,
            "category": notice.category,
            "notice_type": notice.notice_type,
            "published_at": notice.published_at.isoformat(),
            "tags": json.dumps(notice.tags, ensure_ascii=False),
            "summary": notice.summary,
            "is_active": 1 if notice.is_active else 0,
            "agency": notice.agency,
            "deadline": notice.deadline.isoformat() if notice.deadline else None,
            "external_id": notice.external_id,
            "first_seen_at": notice.first_seen_at.isoformat() if notice.first_seen_at else None,
            "last_seen_at": notice.last_seen_at.isoformat() if notice.last_seen_at else None,
            "raw_json": json.dumps(notice.raw_json, ensure_ascii=False) if notice.raw_json else None,
        }

    @staticmethod
    def _from_row(row: sqlite3.Row) -> ProjectNotice:
        return ProjectNotice(
            id=row["id"],
            title=row["title"],
            source=row["source"],
            source_url=row["source_url"],
            category=row["category"],
            notice_type=row["notice_type"],
            published_at=row["published_at"],
            tags=json.loads(row["tags"]) if row["tags"] else [],
            summary=row["summary"],
            is_active=bool(row["is_active"]),
            agency=row["agency"],
            deadline=row["deadline"],
            external_id=row["external_id"],
            first_seen_at=row["first_seen_at"],
            last_seen_at=row["last_seen_at"],
            raw_json=json.loads(row["raw_json"]) if row["raw_json"] else None,
            dedup_key=row["dedup_key"],
        )
