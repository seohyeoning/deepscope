from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from urllib.parse import quote_plus

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from .core.config import get_settings
from .core.storage import SqliteRepository
from .insights.cache import NtisCache
from .insights.notice_insights import build_notice_insights
from .insights.ntis_client import NtisApiError, NtisClient
from .models import utc_now
from .notify import build_digest, send_digest
from .runner import COLLECTION_LOCK, build_default_runner
from .scheduler import CollectionScheduler
from .service import NoticeBoardService
from .web import (
    DEFAULT_PAGE_SIZE,
    PAGE_SIZES,
    render_board,
    render_guide,
    render_insights,
    render_releases,
    render_status,
)
from .release_notes import CURRENT_VERSION
from .sources_catalog import COLLECTED

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# httpx는 INFO에서 요청 URL을 통째로 찍는다. 우리 인증키는 전부 쿼리 파라미터로
# 들어가므로(apprvKey·serviceKey·crtfcKey) 그대로 두면 모든 수집·조회가 로그에
# 키를 남긴다. 경고 이상만 남겨 유출을 막는다.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


#: 기간 필터 허용값. 임의 숫자를 받으면 캐시·URL이 무한히 갈라지므로 고정한다.
DUE_CHOICES = {"3", "7", "14", "30"}
NEW_CHOICES = {"1", "3", "7", "14", "30"}


def _deadline_within(due: str | None) -> int | None:
    """`?due=7` → 마감까지 7일 이내. 허용값 밖은 무시(전체)."""
    return int(due) if due in DUE_CHOICES else None


def _new_within(new: str | None) -> int | None:
    """`?new=1` → 게시일이 최근 1일 이내. 허용값 밖은 무시(전체)."""
    return int(new) if new in NEW_CHOICES else None


def create_app(service: NoticeBoardService | None = None) -> FastAPI:
    settings = get_settings()
    board_service = service or NoticeBoardService(SqliteRepository(settings.storage_path))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.getLogger("deepscope").info(
            "DeepScope v%s server: %s", CURRENT_VERSION, settings.public_url
        )
        scheduler = None
        if settings.enable_scheduler:
            scheduler = CollectionScheduler(board_service, settings=settings)
            scheduler.start()
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown()

    # 앱 버전은 릴리즈 노트와 한 곳에서 관리한다(따로 두면 반드시 어긋난다).
    app = FastAPI(title="DeepScope", version=CURRENT_VERSION, lifespan=lifespan)

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "storage_path": settings.storage_path,
            "refresh_interval_hours": settings.refresh_interval_hours,
            "scheduler_enabled": settings.enable_scheduler,
            "manual_collection_enabled": settings.enable_manual_collection,
            "retention_days": settings.retention_days,
            **board_service.stats(),
        }

    @app.get("/api/notices")
    def list_notices(
        category: str | None = None,
        source: str | None = None,
        ministry: str | None = None,
        agency: str | None = None,
        tag: list[str] | None = Query(default=None),
        q: str | None = None,
        due: str | None = None,
        relevant: str | None = None,
        sort: str = "published",
    ) -> dict:
        notices = board_service.list_notices(
            category=category, source=source, ministry=ministry, agency=agency,
            tag=tag, query=q,
            deadline_within_days=_deadline_within(due),
            relevant_only=bool(relevant), sort=sort,
        )
        return {"count": len(notices), "notices": [n.to_dict() for n in notices]}

    def _filtered(
        category, source, ministry, agency, tag, q, due, new, relevant, marked, sort
    ):
        return board_service.list_notices(
            category=category, source=source, ministry=ministry, agency=agency,
            tag=tag, query=q,
            deadline_within_days=_deadline_within(due),
            new_within_days=_new_within(new),
            relevant_only=bool(relevant), bookmarked_only=bool(marked), sort=sort,
        )

    @app.get("/", response_class=HTMLResponse)
    def index(
        category: str | None = None,
        source: str | None = None,
        ministry: str | None = None,
        agency: str | None = None,
        # 관심분야는 복수 선택 — ?tag=AI&tag=의료 형태로 받는다.
        tag: list[str] | None = Query(default=None),
        q: str | None = None,
        due: str | None = None,
        new: str | None = None,
        relevant: str | None = None,
        marked: str | None = None,
        sort: str = "deadline",
        page: int = 1,
        per: int = DEFAULT_PAGE_SIZE,
    ) -> str:
        notices = _filtered(
            category, source, ministry, agency, tag, q, due, new, relevant, marked, sort
        )
        # 임의의 per 값으로 전체를 한 번에 긁어가지 못하도록 허용치로 제한한다.
        per_page = per if per in PAGE_SIZES else DEFAULT_PAGE_SIZE
        filters = {
            "category": category, "source": source, "ministry": ministry,
            "agency": agency, "tag": tag or [], "q": q, "due": due, "new": new,
            "relevant": relevant, "marked": marked, "sort": sort,
        }
        return render_board(
            notices, board_service.facets(), filters, board_service.stats(),
            page=max(1, page), per_page=per_page,
            refresh_hours=settings.refresh_interval_hours,
            retention_days=settings.retention_days,
            bookmarks=board_service.bookmarks(),
        )

    @app.get("/guide", response_class=HTMLResponse)
    def guide() -> str:
        """수집 범위 안내 — 무엇을 담고 무엇을 못 담는지, 어디를 직접 봐야 하는지.

        저장소·네트워크를 건드리지 않는 정적 안내라 항상 200으로 응답한다.
        """
        return render_guide(
            refresh_hours=settings.refresh_interval_hours,
            retention_days=settings.retention_days,
        )

    @app.get("/releases", response_class=HTMLResponse)
    def releases() -> str:
        """릴리즈 노트 — 버전별 변경 내역(Keep a Changelog + SemVer)."""
        return render_releases(
            refresh_hours=settings.refresh_interval_hours,
            retention_days=settings.retention_days,
        )

    @app.get("/bookmark/{dedup_key}")
    def toggle_bookmark(dedup_key: str, request: Request):
        """관심 공고 토글 후 원래 보던 목록으로 되돌린다."""
        if board_service.get(dedup_key) is None:
            raise HTTPException(status_code=404, detail="공고를 찾을 수 없습니다.")
        board_service.toggle_bookmark(dedup_key)
        query = request.url.query
        return RedirectResponse(f"/?{query}" if query else "/", status_code=303)

    @app.get("/export.csv")
    def export_csv(
        category: str | None = None,
        source: str | None = None,
        ministry: str | None = None,
        agency: str | None = None,
        tag: list[str] | None = Query(default=None),
        q: str | None = None,
        due: str | None = None,
        new: str | None = None,
        relevant: str | None = None,
        marked: str | None = None,
        sort: str = "deadline",
    ) -> Response:
        """현재 필터 결과를 CSV로. 팀 공유·엑셀 편집용."""
        notices = _filtered(
            category, source, ministry, agency, tag, q, due, new, relevant, marked, sort
        )
        stamp = utc_now().strftime("%Y%m%d")
        # Excel이 UTF-8을 인식하도록 BOM을 붙인다(없으면 한글이 깨진다).
        body = "﻿" + board_service.to_csv(notices)
        return Response(
            content=body,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="deepscope_{stamp}.csv"'},
        )

    @app.get("/api/digest")
    def digest(send: str | None = None) -> dict:
        """다이제스트 미리보기. `?send=1`이면 Slack으로도 보낸다."""
        payload = board_service.digest()
        body = send_digest(payload, settings) if send else build_digest(payload)
        return {
            "new": len(payload["new"]),
            "closing": len(payload["closing"]),
            "sent": bool(send and settings.slack_webhook),
            "body": body,
        }

    @app.get("/status", response_class=HTMLResponse)
    def status_dashboard(
        ran: str | None = None, msg: str | None = None, busy: str | None = None
    ) -> str:
        """헬스체크 대시보드 — 소스별 수집 성공 여부·시각·데이터 품질."""
        return render_status(
            board_service.stats(),
            board_service.source_status(),
            board_service.source_coverage(),
            refresh_hours=settings.refresh_interval_hours,
            retention_days=settings.retention_days,
            scheduler_enabled=settings.enable_scheduler,
            storage_path=settings.storage_path,
            adapters=[a.name for a in build_default_runner(board_service, settings).adapters],
            known_sources=[source.name for source in COLLECTED],
            manual_collection_enabled=settings.enable_manual_collection,
            last_result=(ran, msg) if ran else None,
            busy_source=busy,
            collection_running=COLLECTION_LOCK.locked(),
        )

    @app.post("/collect")
    def collect_now(source: str = ""):
        """대시보드에서 누른 수동 수집. 소스명을 주면 그 소스만, 없으면 전체.

        동기 실행이라 응답까지 수십 초 걸릴 수 있다(IRIS는 페이지네이션 5회 이상).
        새로고침으로 중복 실행되지 않도록 POST 후 리다이렉트한다.
        소스는 폼 본문이 아니라 **쿼리 파라미터**로 받는다 — 폼 본문을 쓰면
        `python-multipart` 의존성이 추가로 필요해진다.
        """
        if not settings.enable_manual_collection:
            raise HTTPException(status_code=503, detail="수동 수집 기능이 비활성화되어 있습니다.")
        runner = build_default_runner(board_service, settings)
        if source:
            runner.adapters = [a for a in runner.adapters if a.name == source]
            if not runner.adapters:
                raise HTTPException(status_code=404, detail=f"알 수 없는 소스: {source}")
        # 정기 수집이나 다른 사람의 수동 수집이 진행 중이면 기다리지 않고 바로 알린다.
        if not COLLECTION_LOCK.acquire(blocking=False):
            return RedirectResponse(f"/status?busy={quote_plus(source or '전체')}", status_code=303)
        try:
            result = runner.run()
            summary = " / ".join(r.summary() for r in result.results)
            # 수동 수집도 스케줄러와 같은 보존 정책을 적용해, 오래 지난 공고가 쌓이지 않게 한다.
            removed = board_service.purge_expired(settings.retention_days, vacuum=True)
        finally:
            COLLECTION_LOCK.release()
        if removed:
            summary += f" / 정리 {removed}건(마감 {settings.retention_days}일 초과)"
        return RedirectResponse(
            f"/status?ran={quote_plus(source or '전체')}&msg={quote_plus(summary[:400])}",
            status_code=303,
        )

    @app.get("/api/status")
    def status_api() -> dict:
        """대시보드와 같은 데이터의 JSON 형태(모니터링 연동용)."""
        sources = board_service.source_status()
        return {
            "healthy": all(s["ok"] for s in sources) if sources else None,
            "scheduler_enabled": settings.enable_scheduler,
            "manual_collection_enabled": settings.enable_manual_collection,
            "refresh_interval_hours": settings.refresh_interval_hours,
            "retention_days": settings.retention_days,
            "sources": sources,
            "coverage": board_service.source_coverage(),
            **board_service.stats(),
        }

    @app.get("/insights/{dedup_key}", response_class=HTMLResponse)
    def insights(dedup_key: str) -> str:
        """공고 1건의 NTIS 유사과제 분석.

        온디맨드 조회이므로 목록 렌더링에는 영향이 없다. 키가 없으면 503으로
        분명히 알린다(빈 화면을 보여주면 원인 파악이 어렵다).
        """
        notice = board_service.get(dedup_key)
        if notice is None:
            raise HTTPException(status_code=404, detail="공고를 찾을 수 없습니다.")
        if not settings.ntis_key:
            raise HTTPException(
                status_code=503,
                detail="NTIS 인증키가 없습니다. .env의 DEEPSCOPE_NTIS_KEY를 설정하세요.",
            )
        try:
            client = NtisClient(settings.ntis_key)
        except NtisApiError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        result = build_notice_insights(
            notice, client, cache=NtisCache(settings.storage_path)
        )
        return render_insights(notice, result)

    return app


app = create_app()
