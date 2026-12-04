from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import get_settings
from core.memory import memory_store
from db.session import init_db
from integrations.telegram import start_telegram_bot_if_dev, stop_telegram_bot
from routers import approvals, auth, connect, runs, sources, watches, workflows
from scheduler.jobs import start_scheduler, stop_scheduler

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_db()
    await memory_store.init_redis()
    start_scheduler()
    await start_telegram_bot_if_dev()
    logger.info("sarathi_api_started", env=settings.ENV, postgres=settings.is_postgres)
    try:
        yield
    finally:
        await stop_telegram_bot()
        stop_scheduler()
        await memory_store.close_redis()


app = FastAPI(title="Sarathi API", version="0.1.0", lifespan=lifespan)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN, "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(connect.router, prefix=API_PREFIX)
app.include_router(runs.router, prefix=API_PREFIX)
app.include_router(approvals.router, prefix=API_PREFIX)
app.include_router(watches.router, prefix=API_PREFIX)
app.include_router(workflows.router, prefix=API_PREFIX)
app.include_router(sources.router, prefix=API_PREFIX)


@app.get(f"{API_PREFIX}/health")
def health():
    return {"status": "ok", "env": settings.ENV}
