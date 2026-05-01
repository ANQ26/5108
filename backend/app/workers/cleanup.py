import os
import shutil
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import and_

from backend.app.core.config import get_settings
from backend.app.core.database import SessionLocal
from backend.app.models.task import Task, TaskStatus
from backend.app.models.file import File

settings = get_settings()
logger = logging.getLogger(__name__)


def cleanup_temp_files(
    older_than_hours: Optional[int] = None,
    dry_run: bool = False
) -> Tuple[int, int]:
    temp_dir = settings.temp_dir
    older_than = older_than_hours or settings.temp_file_ttl_hours
    cutoff_time = datetime.now() - timedelta(hours=older_than)
    
    deleted_count = 0
    failed_count = 0
    
    if not temp_dir.exists():
        logger.info(f"Temp directory does not exist: {temp_dir}")
        return 0, 0
    
    try:
        for item in temp_dir.iterdir():
            try:
                if item.is_file():
                    mtime = datetime.fromtimestamp(item.stat().st_mtime)
                    if mtime < cutoff_time:
                        if not dry_run:
                            item.unlink()
                        deleted_count += 1
                        logger.debug(f"Deleted temp file: {item}")
                
                elif item.is_dir():
                    mtime = datetime.fromtimestamp(item.stat().st_mtime)
                    if mtime < cutoff_time:
                        if not dry_run:
                            shutil.rmtree(item, ignore_errors=True)
                        deleted_count += 1
                        logger.debug(f"Deleted temp directory: {item}")
                        
            except Exception as e:
                logger.error(f"Failed to delete temp item {item}: {e}")
                failed_count += 1
    
    except Exception as e:
        logger.error(f"Temp file cleanup failed: {e}")
    
    logger.info(
        f"Temp cleanup: deleted {deleted_count} items, "
        f"{failed_count} failures (older than {older_than} hours)"
    )
    
    return deleted_count, failed_count


def cleanup_old_tasks(
    older_than_days: Optional[int] = None,
    statuses: Optional[List[TaskStatus]] = None,
    dry_run: bool = False
) -> Tuple[int, int]:
    older_than = older_than_days or settings.task_history_retention_days
    cutoff_time = datetime.utcnow() - timedelta(days=older_than)
    
    if statuses is None:
        statuses = [
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.TIMED_OUT
        ]
    
    deleted_count = 0
    failed_count = 0
    
    db = SessionLocal()
    try:
        tasks = db.query(Task).filter(
            Task.created_at < cutoff_time,
            Task.status.in_([s.value for s in statuses])
        ).all()
        
        for task in tasks:
            try:
                if task.frame_dir and os.path.exists(task.frame_dir):
                    if not dry_run:
                        try:
                            shutil.rmtree(task.frame_dir, ignore_errors=True)
                        except Exception:
                            pass
                
                if task.template_path and os.path.exists(task.template_path):
                    if not dry_run:
                        try:
                            os.remove(task.template_path)
                        except Exception:
                            pass
                
                if task.output_path and os.path.exists(task.output_path):
                    if not dry_run:
                        try:
                            os.remove(task.output_path)
                        except Exception:
                            pass
                
                if not dry_run:
                    db.delete(task)
                
                deleted_count += 1
                logger.debug(f"Marked task for cleanup: {task.id}")
                
            except Exception as e:
                logger.error(f"Failed to cleanup task {task.id}: {e}")
                failed_count += 1
        
        if not dry_run:
            db.commit()
    
    except Exception as e:
        logger.error(f"Task cleanup failed: {e}")
        db.rollback()
    finally:
        db.close()
    
    logger.info(
        f"Task cleanup: processed {deleted_count} tasks, "
        f"{failed_count} failures (older than {older_than} days)"
    )
    
    return deleted_count, failed_count


def cleanup_expired_files(
    dry_run: bool = False
) -> Tuple[int, int]:
    now = datetime.utcnow()
    deleted_count = 0
    failed_count = 0
    
    db = SessionLocal()
    try:
        files = db.query(File).filter(
            File.expires_at < now,
            File.deleted_at == None
        ).all()
        
        for file in files:
            try:
                if file.file_path and os.path.exists(file.file_path):
                    if not dry_run:
                        try:
                            os.remove(file.file_path)
                        except Exception:
                            pass
                
                if not dry_run:
                    file.is_active = False
                    file.deleted_at = now
                
                deleted_count += 1
                logger.debug(f"Marked file for cleanup: {file.id}")
                
            except Exception as e:
                logger.error(f"Failed to cleanup file {file.id}: {e}")
                failed_count += 1
        
        if not dry_run:
            db.commit()
    
    except Exception as e:
        logger.error(f"File cleanup failed: {e}")
        db.rollback()
    finally:
        db.close()
    
    logger.info(
        f"Expired file cleanup: processed {deleted_count} files, "
        f"{failed_count} failures"
    )
    
    return deleted_count, failed_count


def run_all_cleanup(
    dry_run: bool = False
) -> dict:
    logger.info("Running all cleanup tasks...")
    
    results = {
        "timestamp": datetime.utcnow().isoformat(),
        "temp_files": cleanup_temp_files(dry_run=dry_run),
        "old_tasks": cleanup_old_tasks(dry_run=dry_run),
        "expired_files": cleanup_expired_files(dry_run=dry_run)
    }
    
    total_deleted = (
        results["temp_files"][0] +
        results["old_tasks"][0] +
        results["expired_files"][0]
    )
    
    total_failed = (
        results["temp_files"][1] +
        results["old_tasks"][1] +
        results["expired_files"][1]
    )
    
    results["summary"] = {
        "total_deleted": total_deleted,
        "total_failed": total_failed
    }
    
    logger.info(
        f"Cleanup complete: {total_deleted} items deleted, "
        f"{total_failed} failures"
    )
    
    return results
