import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Callable
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc, func

from backend.app.core.config import get_settings
from backend.app.core.exceptions import (
    NotFoundException,
    ForbiddenException,
    ValidationException,
    TaskProcessingException,
    InsufficientQuotaException,
    ServiceUnavailableException
)
from backend.app.models.task import Task, TaskStatus, TaskPriority, TaskStage
from backend.app.models.user import User
from backend.app.models.file import File
from backend.app.schemas.task import (
    TaskCreate,
    TaskUpdate,
    TaskResponse,
    TaskListResponse,
    BatchTaskRequest,
    BatchTaskResponse,
    BatchTaskResult,
    TaskCancelResponse,
    TaskRetryResponse,
    TaskDeleteResponse,
    TaskProgress
)
from backend.app.schemas.common import ApiResponse

settings = get_settings()
logger = logging.getLogger(__name__)


class TaskService:
    def __init__(self, db: Session):
        self.db = db
        self._active_tasks: Dict[UUID, asyncio.Task] = {}
        self._cancellation_flags: Dict[UUID, bool] = {}
    
    def create_task(
        self,
        task_data: TaskCreate,
        user_id: UUID,
        file_id: Optional[UUID] = None
    ) -> Task:
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise NotFoundException(
                message="User not found",
                resource_type="user",
                resource_id=str(user_id)
            )
        
        if user.quota_used >= user.quota_limit:
            raise InsufficientQuotaException(
                message="You have reached your video generation quota",
                quota_type="video_generation",
                used=user.quota_used,
                limit=user.quota_limit
            )
        
        file = None
        if file_id:
            file = self.db.query(File).filter(
                File.id == file_id,
                File.user_id == user_id,
                File.is_deleted == False
            ).first()
            if not file:
                raise NotFoundException(
                    message="File not found or access denied",
                    resource_type="file",
                    resource_id=str(file_id)
                )
        
        expires_at = None
        if settings.output_file_ttl_days > 0:
            expires_at = datetime.utcnow() + timedelta(days=settings.output_file_ttl_days)
        
        task = Task(
            user_id=user_id,
            file_id=file_id if file else None,
            title=task_data.title or f"Video Task - {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}",
            description=task_data.description,
            prompt=task_data.prompt,
            source_type=task_data.source_type,
            status=TaskStatus.PENDING,
            priority=TaskPriority(task_data.priority) if task_data.priority else TaskPriority.NORMAL,
            video_width=task_data.video_width,
            video_height=task_data.video_height,
            video_fps=task_data.video_fps,
            video_duration=task_data.video_duration,
            template_config=task_data.template_config,
            audio_config=task_data.audio_config,
            max_retries=settings.max_task_retries,
            expires_at=expires_at
        )
        
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        
        logger.info(f"Task created: {task.id} for user: {user_id}")
        
        return task
    
    def get_task_by_id(self, task_id: UUID, user_id: Optional[UUID] = None) -> Task:
        query = self.db.query(Task).filter(Task.id == task_id, Task.is_deleted == False)
        
        if user_id:
            query = query.filter(Task.user_id == user_id)
        
        task = query.first()
        
        if not task:
            raise NotFoundException(
                message="Task not found",
                resource_type="task",
                resource_id=str(task_id)
            )
        
        return task
    
    def get_tasks_list(
        self,
        user_id: UUID,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
        source_type: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc"
    ) -> Dict[str, Any]:
        query = self.db.query(Task).filter(
            Task.user_id == user_id,
            Task.is_deleted == False
        )
        
        if status:
            try:
                task_status = TaskStatus(status.lower())
                query = query.filter(Task.status == task_status)
            except ValueError:
                pass
        
        if source_type:
            query = query.filter(Task.source_type == source_type)
        
        if search:
            search_term = f"%{search}%"
            query = query.filter(
                or_(
                    Task.title.ilike(search_term),
                    Task.description.ilike(search_term),
                    Task.prompt.ilike(search_term)
                )
            )
        
        total = query.with_entities(func.count(Task.id)).scalar()
        
        sort_column = getattr(Task, sort_by, Task.created_at)
        if sort_order.lower() == "desc":
            query = query.order_by(desc(sort_column))
        else:
            query = query.order_by(sort_column)
        
        offset = (page - 1) * page_size
        tasks = query.offset(offset).limit(page_size).all()
        
        total_pages = (total + page_size - 1) // page_size
        
        return {
            "tasks": tasks,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1
        }
    
    def get_task_history(
        self,
        user_id: UUID,
        page: int = 1,
        page_size: int = 50
    ) -> Dict[str, Any]:
        completed_statuses = [
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.TIMED_OUT
        ]
        
        return self.get_tasks_list(
            user_id=user_id,
            page=page,
            page_size=page_size,
            sort_by="created_at",
            sort_order="desc"
        )
    
    def update_task(
        self,
        task_id: UUID,
        update_data: TaskUpdate,
        user_id: UUID
    ) -> Task:
        task = self.get_task_by_id(task_id, user_id)
        
        if task.status not in [TaskStatus.PENDING, TaskStatus.QUEUED]:
            raise ValidationException(
                message="Cannot update task that has already started processing"
            )
        
        update_dict = update_data.model_dump(exclude_unset=True)
        
        for key, value in update_dict.items():
            if hasattr(task, key):
                setattr(task, key, value)
        
        task.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(task)
        
        logger.info(f"Task updated: {task_id}")
        
        return task
    
    def cancel_task(
        self,
        task_id: UUID,
        user_id: UUID
    ) -> TaskCancelResponse:
        task = self.get_task_by_id(task_id, user_id)
        
        if not task.can_cancel():
            raise ValidationException(
                message=f"Cannot cancel task in status: {task.status.value}"
            )
        
        if task_id in self._cancellation_flags:
            self._cancellation_flags[task_id] = True
        
        task.status = TaskStatus.CANCELLED
        task.cancelled_at = datetime.utcnow()
        task.progress_message = "Task cancelled by user"
        
        self.db.commit()
        self.db.refresh(task)
        
        logger.info(f"Task cancelled: {task_id} by user: {user_id}")
        
        return TaskCancelResponse(
            task_id=task.id,
            success=True,
            message="Task cancelled successfully",
            cancelled_at=task.cancelled_at
        )
    
    def retry_task(
        self,
        task_id: UUID,
        user_id: UUID
    ) -> TaskRetryResponse:
        task = self.get_task_by_id(task_id, user_id)
        
        if not task.can_retry():
            raise ValidationException(
                message=f"Cannot retry task. Status: {task.status.value}, Retries: {task.retry_count}/{task.max_retries}"
            )
        
        new_task = Task(
            user_id=task.user_id,
            file_id=task.file_id,
            title=f"{task.title} (Retry)",
            description=task.description,
            prompt=task.prompt,
            source_type=task.source_type,
            status=TaskStatus.PENDING,
            priority=task.priority,
            video_width=task.video_width,
            video_height=task.video_height,
            video_fps=task.video_fps,
            video_duration=task.video_duration,
            template_config=task.template_config,
            audio_config=task.audio_config,
            max_retries=task.max_retries,
            retry_count=task.retry_count + 1,
            expires_at=task.expires_at
        )
        
        self.db.add(new_task)
        self.db.commit()
        self.db.refresh(new_task)
        
        logger.info(f"Task retry created: {new_task.id} from original: {task_id}")
        
        return TaskRetryResponse(
            task_id=task.id,
            new_task_id=new_task.id,
            success=True,
            message=f"Retry task created. Attempt {new_task.retry_count + 1}"
        )
    
    def delete_task(
        self,
        task_id: UUID,
        user_id: UUID,
        permanent: bool = False
    ) -> TaskDeleteResponse:
        task = self.get_task_by_id(task_id, user_id)
        
        if task.can_cancel():
            self.cancel_task(task_id, user_id)
        
        if permanent:
            self.db.delete(task)
            logger.info(f"Task permanently deleted: {task_id}")
        else:
            task.is_deleted = True
            task.updated_at = datetime.utcnow()
            logger.info(f"Task soft deleted: {task_id}")
        
        self.db.commit()
        
        return TaskDeleteResponse(
            task_id=task.id,
            success=True,
            message="Task deleted successfully"
        )
    
    def create_batch_tasks(
        self,
        batch_data: BatchTaskRequest,
        user_id: UUID
    ) -> BatchTaskResponse:
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise NotFoundException(
                message="User not found",
                resource_type="user",
                resource_id=str(user_id)
            )
        
        remaining_quota = user.quota_limit - user.quota_used
        if remaining_quota <= 0:
            raise InsufficientQuotaException(
                message="No remaining quota",
                quota_type="video_generation",
                used=user.quota_used,
                limit=user.quota_limit
            )
        
        prompts_to_process = batch_data.prompts[:remaining_quota]
        results: List[BatchTaskResult] = []
        created_count = 0
        failed_count = 0
        
        for prompt in prompts_to_process:
            try:
                task_create = TaskCreate(
                    title=f"Batch Task - {created_count + 1}",
                    prompt=prompt,
                    source_type=batch_data.source_type,
                    video_width=batch_data.video_width,
                    video_height=batch_data.video_height,
                    video_fps=batch_data.video_fps,
                    priority=batch_data.priority
                )
                
                task = self.create_task(task_create, user_id)
                results.append(BatchTaskResult(
                    task_id=task.id,
                    success=True,
                    message="Task created successfully"
                ))
                created_count += 1
                
            except Exception as e:
                results.append(BatchTaskResult(
                    task_id=uuid.uuid4(),
                    success=False,
                    message=str(e)
                ))
                failed_count += 1
        
        logger.info(f"Batch task creation: {created_count} created, {failed_count} failed")
        
        return BatchTaskResponse(
            total_requested=len(batch_data.prompts),
            created_count=created_count,
            failed_count=failed_count,
            results=results
        )
    
    def update_task_progress(
        self,
        task_id: UUID,
        progress: float,
        stage: Optional[str] = None,
        message: Optional[str] = None
    ) -> bool:
        try:
            task = self.db.query(Task).filter(Task.id == task_id).first()
            if not task:
                return False
            
            task.progress = min(max(progress, 0.0), 100.0)
            if stage:
                try:
                    task.stage = TaskStage(stage)
                except ValueError:
                    pass
            if message:
                task.progress_message = message
            task.updated_at = datetime.utcnow()
            
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"Failed to update task progress: {e}")
            return False
    
    def mark_task_started(self, task_id: UUID) -> bool:
        try:
            task = self.db.query(Task).filter(Task.id == task_id).first()
            if not task:
                return False
            
            task.status = TaskStatus.PROCESSING
            task.stage = TaskStage.INITIALIZING
            task.started_at = datetime.utcnow()
            task.progress = 0.0
            task.progress_message = "Task started processing"
            
            self.db.commit()
            return True
        except Exception as e:
            logger.error(f"Failed to mark task started: {e}")
            return False
    
    def mark_task_completed(
        self,
        task_id: UUID,
        output_path: str,
        file_size: int,
        duration: float
    ) -> bool:
        try:
            task = self.db.query(Task).filter(Task.id == task_id).first()
            if not task:
                return False
            
            task.status = TaskStatus.COMPLETED
            task.stage = TaskStage.CLEANUP
            task.progress = 100.0
            task.progress_message = "Task completed successfully"
            task.completed_at = datetime.utcnow()
            task.output_path = output_path
            task.output_filename = output_path.split("/")[-1] if "/" in output_path else output_path
            task.file_size_bytes = file_size
            task.video_duration = duration
            
            user = self.db.query(User).filter(User.id == task.user_id).first()
            if user:
                user.quota_used += 1
                user.tasks_count += 1
                user.total_duration_seconds += int(duration)
            
            self.db.commit()
            
            logger.info(f"Task completed: {task_id}, output: {output_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to mark task completed: {e}")
            return False
    
    def mark_task_failed(
        self,
        task_id: UUID,
        error_message: str,
        error_details: Optional[Dict[str, Any]] = None
    ) -> bool:
        try:
            task = self.db.query(Task).filter(Task.id == task_id).first()
            if not task:
                return False
            
            task.status = TaskStatus.FAILED
            task.progress_message = error_message
            task.error_message = error_message
            task.error_details = error_details or {}
            task.failed_at = datetime.utcnow()
            
            self.db.commit()
            
            logger.error(f"Task failed: {task_id}, error: {error_message}")
            return True
        except Exception as e:
            logger.error(f"Failed to mark task failed: {e}")
            return False
    
    def is_cancelled(self, task_id: UUID) -> bool:
        if task_id in self._cancellation_flags:
            return self._cancellation_flags[task_id]
        
        try:
            task = self.db.query(Task).filter(Task.id == task_id).first()
            if task and task.status == TaskStatus.CANCELLED:
                return True
        except Exception:
            pass
        
        return False
    
    def cleanup_old_tasks(self, days: int = 30) -> int:
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        try:
            old_tasks = self.db.query(Task).filter(
                Task.created_at < cutoff_date,
                Task.is_deleted == False
            ).all()
            
            count = 0
            for task in old_tasks:
                task.is_deleted = True
                task.updated_at = datetime.utcnow()
                count += 1
            
            self.db.commit()
            
            logger.info(f"Cleaned up {count} old tasks (older than {days} days)")
            return count
        except Exception as e:
            logger.error(f"Failed to cleanup old tasks: {e}")
            return 0
    
    def get_task_stats(self, user_id: UUID) -> Dict[str, Any]:
        query = self.db.query(Task).filter(
            Task.user_id == user_id,
            Task.is_deleted == False
        )
        
        total = query.with_entities(func.count(Task.id)).scalar()
        
        completed = query.filter(Task.status == TaskStatus.COMPLETED).with_entities(func.count(Task.id)).scalar()
        failed = query.filter(Task.status == TaskStatus.FAILED).with_entities(func.count(Task.id)).scalar()
        processing = query.filter(Task.status == TaskStatus.PROCESSING).with_entities(func.count(Task.id)).scalar()
        pending = query.filter(
            or_(
                Task.status == TaskStatus.PENDING,
                Task.status == TaskStatus.QUEUED
            )
        ).with_entities(func.count(Task.id)).scalar()
        
        total_duration = query.filter(
            Task.status == TaskStatus.COMPLETED
        ).with_entities(func.sum(Task.video_duration)).scalar() or 0
        
        return {
            "total_tasks": total,
            "completed": completed,
            "failed": failed,
            "processing": processing,
            "pending": pending,
            "total_duration_seconds": int(total_duration),
            "total_duration_minutes": int(total_duration / 60)
        }
