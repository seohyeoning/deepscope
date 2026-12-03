from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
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
    ministry      TEXT,
    deadline      TEXT,
    external_id   TEXT,
    first_seen_at TEXT,
    last_seen_at  TEXT,
    raw_json      TEXT
);
CREATE INDEX IF NOT EXISTS idx_notices_category ON notices(category);
CREATE INDEX IF NOT EXISTS idx_notices_published_at ON notices(published_at);

-- 수집 이력. 이전에는 실행 결과가 로그로만 남아 사라져서 "언제 마지막으로 수집됐고
-- 어느 소스가 실패 중인지"를 화면에서 볼 수 없었다.
CREATE TABLE IF NOT EXISTS collection_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    ok          INTEGER NOT NULL,
    fetched     INTEGER NOT NULL DEFAULT 0,
    new_count   INTEGER NOT NULL DEFAULT 0,
    updated     INTEGER NOT NULL DEFAULT 0,
    error       TEXT,
    finished_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_source ON collection_runs(source, finished_at);
CREATE INDEX IF NOT EXISTS idx_runs_finished ON collection_runs(finished_at);

-- 관심 공고 북마크(사내 단일 보드라 사용자 구분 없이 팀 공용으로 둔다).
CREATE TABLE IF NOT EXISTS bookmarks (
    dedup_key TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);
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
            self._migrate(conn)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """기존 DB에 뒤늦게 추가된 컬럼을 채운다.

        CREATE TABLE IF NOT EXISTS는 이미 있는 테이블을 바꾸지 않으므로,
        운영 중인 DB는 여기서 ALTER 해줘야 새 필드가 붙는다.
        """
        have = {r["name"] for r in conn.execute("PRAGMA table_info(notices)")}
        for column, ddl in (("ministry", "TEXT"),):
            if column not in have:
                conn.execute(f"ALTER TABLE notices ADD COLUMN {column} {ddl}")

    def _connect(self) -> sqlite3.Connection:
        # timeout: 수집 쓰기와 화면 읽기가 겹칠 때 잠금 대기.
        # 5초로는 수집 중 대시보드를 새로고침하면 수집이 'database is locked'로 실패했다.
        # (WAL 모드는 Windows Docker 바인드 마운트에서 불안정해 쓰지 않는다.)
        conn = sqlite3.connect(str(self.path), timeout=30.0)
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
                    published_at, tags, summary, is_active, agency, ministry, deadline,
                    external_id, first_seen_at, last_seen_at, raw_json
                ) VALUES (
                    :dedup_key, :id, :title, :source, :source_url, :category, :notice_type,
                    :published_at, :tags, :summary, :is_active, :agency, :ministry, :deadline,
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
                    ministry     = excluded.ministry,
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

    def get(self, dedup_key: str) -> ProjectNotice | None:
        """dedup_key로 공고 1건을 조회한다(상세/분석 화면용). 없으면 None."""
        if not dedup_key:
            return None
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM notices WHERE dedup_key = ?", (dedup_key,)
            ).fetchone()
            return self._from_row(row) if row is not None else None
        finally:
            conn.close()

    def count(self) -> int:
        conn = self._connect()
        try:
            return int(conn.execute("SELECT COUNT(*) AS c FROM notices").fetchone()["c"])
        finally:
            conn.close()

    def prune_missing(self, source: str, keep_keys: set) -> int:
        """해당 소스에서 이번 수집에 나오지 않은 공고를 지운다.

        **fetch()가 전량을 돌려주는 소스에만** 쓴다(`SourceAdapter.exhaustive`).
        마감돼 목록에서 내려간 공고와, 식별키 체계가 바뀌어 남은 고아 레코드를 함께 정리한다.
        북마크한 공고는 사용자가 일부러 담아둔 것이므로 남긴다.
        """
        conn = self._connect()
        try:
            marked = {r["dedup_key"] for r in conn.execute("SELECT dedup_key FROM bookmarks")}
            existing = {
                r["dedup_key"]
                for r in conn.execute("SELECT dedup_key FROM notices WHERE source = ?", (source,))
            }
            stale = existing - set(keep_keys) - marked
            if not stale:
                return 0
            conn.executemany(
                "DELETE FROM notices WHERE dedup_key = ?", [(k,) for k in stale]
            )
            conn.commit()
            return len(stale)
        finally:
            conn.close()

    def purge_expired(self, cutoff: date, *, keep_bookmarked: bool = True) -> int:
        """마감일이 `cutoff` 이전인 공고를 지운다(리소스 관리용 보존 정책).

        지우는 대상은 **마감일이 실제로 지난 공고뿐**이다.
          - 마감일이 `NULL`인 공고는 건드리지 않는다. 상시·수시 모집이거나 원본이 마감일을
            주지 않는 경우라서, 지나간 공고가 아니라 **아직 유효한 공고**다.
          - 북마크한 공고는 사용자가 일부러 담아둔 것이므로 남긴다(`prune_missing`과 동일 원칙).

        `deadline`은 ISO 8601 문자열(`YYYY-MM-DDTHH:MM:SS`)로 저장되므로 같은 형식의
        날짜 문자열과의 사전식 비교가 곧 시간순 비교다. `cutoff`를 `'2026-07-01'`로 주면
        `'2026-07-01T00:00:00'`은 더 크므로 살아남는다(경계일은 보존).
        """
        conn = self._connect()
        try:
            limit = cutoff.isoformat()
            marked = (
                {r["dedup_key"] for r in conn.execute("SELECT dedup_key FROM bookmarks")}
                if keep_bookmarked else set()
            )
            doomed = [
                r["dedup_key"]
                for r in conn.execute(
                    "SELECT dedup_key FROM notices "
                    "WHERE deadline IS NOT NULL AND deadline < ?",
                    (limit,),
                )
                if r["dedup_key"] not in marked
            ]
            if not doomed:
                return 0
            conn.executemany(
                "DELETE FROM notices WHERE dedup_key = ?", [(k,) for k in doomed]
            )
            conn.commit()
            return len(doomed)
        finally:
            conn.close()

    def vacuum(self) -> None:
        """삭제로 생긴 빈 페이지를 실제로 반납한다.

        SQLite는 DELETE만으로는 파일이 줄지 않는다(빈 페이지를 재사용용으로 남긴다).
        보존 정책으로 대량 삭제한 뒤에만 호출한다 — VACUUM은 파일 전체를 다시 쓰므로
        매 수집마다 돌릴 작업이 아니다.
        """
        conn = self._connect()
        try:
            conn.execute("VACUUM")
        finally:
            conn.close()

    # --- 북마크 ---
    def bookmarks(self) -> set:
        conn = self._connect()
        try:
            return {r["dedup_key"] for r in conn.execute("SELECT dedup_key FROM bookmarks")}
        finally:
            conn.close()

    def toggle_bookmark(self, dedup_key: str) -> bool:
        """북마크를 켜고 끈다. 켜졌으면 True."""
        conn = self._connect()
        try:
            exists = conn.execute(
                "SELECT 1 FROM bookmarks WHERE dedup_key = ?", (dedup_key,)
            ).fetchone()
            if exists:
                conn.execute("DELETE FROM bookmarks WHERE dedup_key = ?", (dedup_key,))
                conn.commit()
                return False
            conn.execute(
                "INSERT INTO bookmarks (dedup_key, created_at) VALUES (?, ?)",
                (dedup_key, utc_now().isoformat()),
            )
            conn.commit()
            return True
        finally:
            conn.close()

    # --- 수집 이력 ---
    def record_runs(self, rows: List[Dict[str, Any]], finished_at: str) -> None:
        """수집 1회의 소스별 결과를 남긴다.

        이력 기록 실패가 수집 자체를 망치면 안 되므로 호출부에서 예외를 삼킨다.
        """
        if not rows:
            return
        conn = self._connect()
        try:
            conn.executemany(
                "INSERT INTO collection_runs "
                "(source, ok, fetched, new_count, updated, error, finished_at) "
                "VALUES (:source, :ok, :fetched, :new_count, :updated, :error, :finished_at)",
                [{**r, "finished_at": finished_at} for r in rows],
            )
            conn.commit()
        finally:
            conn.close()

    def source_status(self, *, history: int = 12) -> List[Dict[str, Any]]:
        """소스별 최신 수집 상태 + 최근 이력(성공/실패 시퀀스)을 돌려준다.

        대시보드가 "어느 소스가 언제부터 죽어 있나"를 한눈에 보여주기 위한 집계.
        """
        conn = self._connect()
        try:
            sources = [
                r["source"]
                for r in conn.execute(
                    "SELECT DISTINCT source FROM collection_runs ORDER BY source"
                ).fetchall()
            ]
            out: List[Dict[str, Any]] = []
            for source in sources:
                runs = conn.execute(
                    "SELECT ok, fetched, new_count, updated, error, finished_at "
                    "FROM collection_runs WHERE source = ? "
                    "ORDER BY finished_at DESC, id DESC LIMIT ?",
                    (source, history),
                ).fetchall()
                if not runs:
                    continue
                latest = runs[0]
                oks = [bool(r["ok"]) for r in runs]
                streak = 0
                for value in oks:  # 최신부터 연속 실패 횟수
                    if value:
                        break
                    streak += 1
                out.append({
                    "source": source,
                    "ok": bool(latest["ok"]),
                    "fetched": int(latest["fetched"]),
                    "new_count": int(latest["new_count"]),
                    "updated": int(latest["updated"]),
                    "error": latest["error"],
                    "last_run": latest["finished_at"],
                    "history": list(reversed(oks)),  # 오래된 → 최신
                    "success_rate": round(sum(oks) / len(oks) * 100),
                    "fail_streak": streak,
                })
            return out
        finally:
            conn.close()

    def last_run_at(self) -> str | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT MAX(finished_at) AS t FROM collection_runs"
            ).fetchone()
            return row["t"] if row and row["t"] else None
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
            "ministry": notice.ministry,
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
            ministry=row["ministry"] if "ministry" in row.keys() else None,
            deadline=row["deadline"],
            external_id=row["external_id"],
            first_seen_at=row["first_seen_at"],
            last_seen_at=row["last_seen_at"],
            raw_json=json.loads(row["raw_json"]) if row["raw_json"] else None,
            dedup_key=row["dedup_key"],
        )
