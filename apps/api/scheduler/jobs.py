from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
import structlog

from db.models import Watch
from db.session import SessionLocal
from scheduler.probes import run_cheap_probe

logger = structlog.get_logger()

scheduler = AsyncIOScheduler()


async def poll_all_watches() -> None:
    db = SessionLocal()
    try:
        watches = db.query(Watch).filter(Watch.enabled == 1).all()
        ids = [w.id for w in watches]
    finally:
        db.close()

    for wid in ids:
        await run_cheap_probe(wid)


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.add_job(
            poll_all_watches,
            trigger=IntervalTrigger(minutes=5),
            id="sarathi_watch_poller",
            replace_existing=True,
            misfire_grace_time=300,
        )
        scheduler.start()
        logger.info("apscheduler_started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
