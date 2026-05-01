import asyncio
import logging
from typing import Any, Optional, Dict
from uuid import UUID
from datetime import datetime

from fastapi import (
    APIRouter, Depends, Query, BackgroundTasks, Request
)
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.exceptions import NotFoundException, ForbiddenException, ValidationException
from backend.app.api.deps import get_current_user
from backend.app.models.user import User
from backend.app.models.task import Task, TaskStatus
from backend.app.schemas.task import (
    TaskCreate, TaskUpdate, TaskResponse, TaskListResponse,
    BatchTaskRequest, BatchTaskResponse, TaskCancelResponse,
    TaskRetryResponse, TaskDeleteResponse, TaskProgress
)
from backend.app.schemas.common import ApiResponse, PaginatedResponse, OperationResult
from backend.app.services.task_service import TaskService
from backend.app.services.video_service import VideoService

router = APIRouter(prefix="/tasks", tags=["tasks"])

logger = logging.getLogger(__name__)

_active_processing_tasks: Dict[UUID, asyncio.Task] = {}


async def process_task_background(
    task_id: UUID,
    db_session_factory,
    progress_callback=None
):
    """后台任务处理函数"""
    db = db_session_factory()
    try:
        video_service = VideoService(db)
        
        def on_progress(progress: float, message: str, stage: Optional[str] = None):
            if progress_callback:
                progress_callback(progress, message, stage)
        
        result = await video_service.process_task(
            task_id=task_id,
            progress_callback=on_progress
        )
        
        logger.info(f"Background task completed: {task_id}")
        return result
        
    except Exception as e:
        logger.error(f"Background task failed: {task_id}, error: {e}")
        raise
    finally:
        db.close()
        if task_id in _active_processing_tasks:
            del _active_processing_tasks[task_id]


@router.post(
    "",
    response_model=ApiResponse[TaskResponse],
    status_code=201
)
async def create_task(
    task_data: TaskCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.create_task(
            task_data=task_data,
            user_id=current_user.id,
            file_id=task_data.file_id
        )
        
        logger.info(f"Task created: {task.id} by user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=TaskResponse.model_validate(task.to_dict()),
            message="Task created successfully"
        )
        
    except Exception as e:
        logger.error(f"Task creation error: {e}")
        raise


@router.post(
    "/{task_id}/start",
    response_model=ApiResponse[TaskResponse]
)
async def start_task(
    task_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.get_task_by_id(task_id, current_user.id)
        
        if task.status not in [TaskStatus.PENDING, TaskStatus.QUEUED]:
            raise ValidationException(
                message=f"Cannot start task in status: {task.status.value}"
            )
        
        if task_id in _active_processing_tasks:
            raise ValidationException(
                message="Task is already being processed"
            )
        
        task.status = TaskStatus.QUEUED
        db.commit()
        db.refresh(task)
        
        async def start_processing():
            try:
                video_service = VideoService(db)
                await video_service.process_task(task_id=task_id)
            except Exception as e:
                logger.error(f"Task processing failed: {e}")
        
        processing_task = asyncio.create_task(start_processing())
        _active_processing_tasks[task_id] = processing_task
        
        logger.info(f"Task started: {task_id} by user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=TaskResponse.model_validate(task.to_dict()),
            message="Task started successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.get(
    "",
    response_model=ApiResponse[PaginatedResponse[TaskResponse]]
)
async def list_tasks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: Optional[str] = Query(default=None),
    source_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    result = task_service.get_tasks_list(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        status=status,
        source_type=source_type,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order
    )
    
    task_responses = [
        TaskResponse.model_validate(task.to_dict())
        for task in result["tasks"]
    ]
    
    paginated = PaginatedResponse.create(
        items=task_responses,
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"]
    )
    
    return ApiResponse(
        success=True,
        data=paginated,
        message="Tasks retrieved successfully"
    )


@router.get(
    "/history",
    response_model=ApiResponse[PaginatedResponse[TaskResponse]]
)
async def get_task_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    result = task_service.get_task_history(
        user_id=current_user.id,
        page=page,
        page_size=page_size
    )
    
    task_responses = [
        TaskResponse.model_validate(task.to_dict())
        for task in result["tasks"]
    ]
    
    paginated = PaginatedResponse.create(
        items=task_responses,
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"]
    )
    
    return ApiResponse(
        success=True,
        data=paginated,
        message="Task history retrieved successfully"
    )


@router.get(
    "/{task_id}",
    response_model=ApiResponse[TaskResponse]
)
async def get_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.get_task_by_id(task_id, current_user.id)
        
        return ApiResponse(
            success=True,
            data=TaskResponse.model_validate(task.to_dict()),
            message="Task retrieved successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.get(
    "/{task_id}/progress",
    response_model=ApiResponse[TaskProgress]
)
async def get_task_progress(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.get_task_by_id(task_id, current_user.id)
        
        progress = TaskProgress(
            task_id=task.id,
            status=task.status,
            stage=task.stage,
            progress=task.progress,
            progress_message=task.progress_message,
            estimated_remaining_seconds=task.estimated_remaining_seconds
        )
        
        return ApiResponse(
            success=True,
            data=progress,
            message="Task progress retrieved successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.put(
    "/{task_id}",
    response_model=ApiResponse[TaskResponse]
)
async def update_task(
    task_id: UUID,
    update_data: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.update_task(
            task_id=task_id,
            update_data=update_data,
            user_id=current_user.id
        )
        
        logger.info(f"Task updated: {task_id} by user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=TaskResponse.model_validate(task.to_dict()),
            message="Task updated successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e
    except ValidationException as e:
        raise e


@router.post(
    "/{task_id}/cancel",
    response_model=ApiResponse[TaskCancelResponse]
)
async def cancel_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        if task_id in _active_processing_tasks:
            processing_task = _active_processing_tasks[task_id]
            processing_task.cancel()
            
            try:
                await processing_task
            except asyncio.CancelledError:
                logger.info(f"Task cancelled: {task_id}")
        
        result = task_service.cancel_task(
            task_id=task_id,
            user_id=current_user.id
        )
        
        logger.info(f"Task cancelled: {task_id} by user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=result,
            message="Task cancelled successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e
    except ValidationException as e:
        raise e


@router.post(
    "/{task_id}/retry",
    response_model=ApiResponse[TaskRetryResponse]
)
async def retry_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        result = task_service.retry_task(
            task_id=task_id,
            user_id=current_user.id
        )
        
        logger.info(f"Task retry created: {task_id} -> {result.new_task_id} by user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=result,
            message=result.message
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e
    except ValidationException as e:
        raise e


@router.delete(
    "/{task_id}",
    response_model=ApiResponse[TaskDeleteResponse]
)
async def delete_task(
    task_id: UUID,
    permanent: bool = Query(default=False, description="Permanently delete task"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        if task_id in _active_processing_tasks:
            processing_task = _active_processing_tasks[task_id]
            processing_task.cancel()
        
        result = task_service.delete_task(
            task_id=task_id,
            user_id=current_user.id,
            permanent=permanent
        )
        
        logger.info(f"Task deleted: {task_id} by user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=result,
            message="Task deleted successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.post(
    "/batch",
    response_model=ApiResponse[BatchTaskResponse],
    status_code=201
)
async def create_batch_tasks(
    batch_data: BatchTaskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        result = task_service.create_batch_tasks(
            batch_data=batch_data,
            user_id=current_user.id
        )
        
        logger.info(
            f"Batch tasks created: {result.created_count} created, {result.failed_count} failed "
            f"by user: {current_user.id}"
        )
        
        return ApiResponse(
            success=True,
            data=result,
            message=f"Created {result.created_count} tasks"
        )
        
    except Exception as e:
        logger.error(f"Batch task creation error: {e}")
        raise


@router.delete(
    "",
    response_model=ApiResponse[OperationResult]
)
async def delete_multiple_tasks(
    task_ids: str = Query(..., description="Comma-separated task IDs"),
    permanent: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    ids_list = [UUID(tid.strip()) for tid in task_ids.split(",") if tid.strip()]
    
    deleted_count = 0
    errors = []
    
    for task_id in ids_list:
        if task_id in _active_processing_tasks:
            processing_task = _active_processing_tasks[task_id]
            processing_task.cancel()
        
        try:
            task_service.delete_task(
                task_id=task_id,
                user_id=current_user.id,
                permanent=permanent
            )
            deleted_count += 1
        except Exception as e:
            errors.append(f"{task_id}: {str(e)}")
    
    logger.info(
        f"Bulk delete: {deleted_count} tasks deleted, {len(errors)} errors "
        f"by user {current_user.id}"
    )
    
    return ApiResponse(
        success=True,
        data=OperationResult(
            success=len(errors) == 0,
            affected_count=deleted_count,
            errors=errors if errors else None,
            message=f"Deleted {deleted_count} of {len(ids_list)} tasks"
        ),
        message=f"Deleted {deleted_count} tasks"
    )


@router.get(
    "/stats/overview",
    response_model=ApiResponse[Dict[str, Any]]
)
async def get_task_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    stats = task_service.get_task_stats(user_id=current_user.id)
    
    return ApiResponse(
        success=True,
        data=stats,
        message="Task stats retrieved successfully"
    )
