import logging
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from backend.app.core.config import get_settings
from .cleanup import run_all_cleanup

settings = get_settings()
logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None


class SchedulerService:
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self._setup_jobs()
    
    def _setup_jobs(self):
        self.scheduler.add_job(
            func=self._run_cleanup,
            trigger=CronTrigger(hour=2, minute=0),
            id="daily_cleanup",
            name="Daily cleanup at 2 AM",
            replace_existing=True
        )
        
        self.scheduler.add_job(
            func=self._run_quick_cleanup,
            trigger=IntervalTrigger(hours=6),
            id="hourly_temp_cleanup",
            name="Hourly temp cleanup",
            replace_existing=True
        )
        
        logger.info("Scheduler jobs configured")
    
    async def _run_cleanup(self):
        logger.info("Running scheduled cleanup...")
        try:
            result = run_all_cleanup()
            logger.info(f"Scheduled cleanup result: {result}")
        except Exception as e:
            logger.error(f"Scheduled cleanup failed: {e}")
    
    async def _run_quick_cleanup(self):
        from .cleanup import cleanup_temp_files
        logger.info("Running quick temp cleanup...")
        try:
            deleted, failed = cleanup_temp_files(older_than_hours=6)
            logger.info(f"Quick cleanup: {deleted} deleted, {failed} failed")
        except Exception as e:
            logger.error(f"Quick cleanup failed: {e}")
    
    def start(self):
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("Scheduler started")
    
    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("Scheduler stopped")
    
    def add_custom_job(
        self,
        func,
        trigger,
        job_id: str,
        name: Optional[str] = None
    ):
        self.scheduler.add_job(
            func=func,
            trigger=trigger,
            id=job_id,
            name=name or job_id,
            replace_existing=True
        )
        logger.info(f"Added custom job: {job_id}")
    
    def remove_job(self, job_id: str):
        self.scheduler.remove_job(job_id)
        logger.info(f"Removed job: {job_id}")
    
    def run_cleanup_now(self, dry_run: bool = False):
        return run_all_cleanup(dry_run=dry_run)


_scheduler_service: Optional[SchedulerService] = None


def get_scheduler() -> SchedulerService:
    global _scheduler_service
    if _scheduler_service is None:
        _scheduler_service = SchedulerService()
    return _scheduler_service


def start_scheduler():
    scheduler = get_scheduler()
    scheduler.start()


def stop_scheduler():
    global _scheduler_service
    if _scheduler_service:
        _scheduler_service.stop()
        _scheduler_service = None
