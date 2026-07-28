from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from .core.config import get_settings
from .core.storage import SqliteRepository
from .scheduler import CollectionScheduler
from .service import NoticeBoardService
from .web import render_board

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _deadline_within(due: str | None) -> int | None:
    return 7 if due == "7" else None


def create_app(service: NoticeBoardService | None = None) -> FastAPI:
    settings = get_settings()
    board_service = service or NoticeBoardService(SqliteRepository(settings.storage_path))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        scheduler = None
        if settings.enable_scheduler:
            scheduler = CollectionScheduler(board_service, settings=settings)
            scheduler.start()
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown()

    app = FastAPI(title="DeepScope", version="0.1.0", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "storage_path": settings.storage_path,
            "refresh_interval_hours": settings.refresh_interval_hours,
            "scheduler_enabled": settings.enable_scheduler,
            **board_service.stats(),
        }

    @app.get("/api/notices")
    def list_notices(
        category: str | None = None,
        source: str | None = None,
        tag: str | None = None,
        q: str | None = None,
        due: str | None = None,
        relevant: str | None = None,
        sort: str = "published",
    ) -> dict:
        notices = board_service.list_notices(
            category=category, source=source, tag=tag, query=q,
            deadline_within_days=_deadline_within(due),
            relevant_only=bool(relevant), sort=sort,
        )
        return {"count": len(notices), "notices": [n.to_dict() for n in notices]}

    @app.get("/", response_class=HTMLResponse)
    def index(
        category: str | None = None,
        source: str | None = None,
        tag: str | None = None,
        q: str | None = None,
        due: str | None = None,
        relevant: str | None = None,
        sort: str = "deadline",
    ) -> str:
        notices = board_service.list_notices(
            category=category, source=source, tag=tag, query=q,
            deadline_within_days=_deadline_within(due),
            relevant_only=bool(relevant), sort=sort,
        )
        filters = {
            "category": category, "source": source, "tag": tag, "q": q,
            "due": due, "relevant": relevant, "sort": sort,
        }
        return render_board(notices, board_service.facets(), filters, board_service.stats())

    return app


app = create_app()
