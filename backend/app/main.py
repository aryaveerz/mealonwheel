"""FastAPI application entrypoint for MealOnWheel (EN2-47)."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.api.v1.admin import router as admin_router
from app.api.v1.ai import router as ai_router
from app.api.v1.allocations import router as allocations_router
from app.api.v1.auth import router as auth_router
from app.api.v1.donations import router as donations_router
from app.api.v1.events import router as events_router
from app.api.v1.groups import collector_router
from app.api.v1.groups import router as groups_router
from app.api.v1.health import router as health_router
from app.api.v1.locations import router as locations_router
from app.api.v1.ngos import router as ngos_router
from app.api.v1.uploads import router as uploads_router
from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.services.allocation import sweep_expired_offers


def create_app() -> FastAPI:
    """Construct and configure the MealOnWheel FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("app.http")

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        sweep_task: asyncio.Task[None] | None = None

        async def _sweep_loop() -> None:
            session_factory = get_session_factory()
            while True:
                await asyncio.sleep(30)
                try:
                    async with session_factory() as db:
                        expired = await sweep_expired_offers(db)
                        if expired:
                            logger.info("swept_expired_offers", count=len(expired))
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning("sweep_expired_offers_failed", error=str(exc))

        if settings.app_env != "test":
            sweep_task = asyncio.create_task(_sweep_loop())
        try:
            yield
        finally:
            if sweep_task is not None:
                sweep_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sweep_task

    app = FastAPI(
        title="MealOnWheel API",
        version="0.1.0",
        description=(
            "Hyperlocal Surplus Food Rescue & Cold-Chain Redistribution Network (EN2-47). "
            "FastAPI serves as the sole data-access boundary."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Demo-Role",
            "X-Demo-User-Id",
            "X-Demo-Email",
        ],
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-Id", str(uuid.uuid4()))
        clear_contextvars()
        bind_contextvars(request_id=request_id, method=request.method, path=request.url.path)
        started = time.perf_counter()
        response = await call_next(request)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-Id"] = request_id
        logger.info("request_completed", status_code=response.status_code, latency_ms=latency_ms)
        return response

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(uploads_router)
    app.include_router(locations_router)
    app.include_router(ngos_router)
    app.include_router(donations_router)
    app.include_router(allocations_router)
    app.include_router(groups_router)
    app.include_router(collector_router)
    app.include_router(ai_router)
    app.include_router(events_router)
    app.include_router(admin_router)

    return app


app = create_app()
