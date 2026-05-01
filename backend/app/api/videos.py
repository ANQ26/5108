import asyncio
import logging
import mimetypes
import shutil
from pathlib import Path
from typing import Any, Optional, Dict, List
from uuid import UUID
from datetime import datetime, timedelta

from fastapi import (
    APIRouter, Depends, Query, Request, HTTPException, BackgroundTasks
)
from fastapi.responses import (
    FileResponse, StreamingResponse, JSONResponse
)
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.exceptions import (
    NotFoundException, ForbiddenException, ValidationException,
    ServiceUnavailableException
)
from backend.app.api.deps import get_current_user
from backend.app.models.user import User
from backend.app.models.task import Task, TaskStatus
from backend.app.schemas.video import (
    VideoRequest, VideoResponse, LLMGeneratedResponse,
    RenderProgress, TimelineSegment, TemplateConfig
)
from backend.app.schemas.common import ApiResponse, PaginatedResponse, OperationResult
from backend.app.services.video_service import VideoService
from backend.app.services.task_service import TaskService

settings = get_settings()
router = APIRouter(prefix="/videos", tags=["videos"])

logger = logging.getLogger(__name__)


@router.post(
    "/generate",
    response_model=ApiResponse[VideoResponse],
    status_code=201
)
async def generate_video(
    video_request: VideoRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    from backend.app.schemas.task import TaskCreate
    
    task_service = TaskService(db)
    
    task_create = TaskCreate(
        title=video_request.prompt[:100] if len(video_request.prompt) > 100 else video_request.prompt,
        prompt=video_request.prompt,
        source_type=video_request.source_type or "text",
        video_width=video_request.width,
        video_height=video_request.height,
        video_fps=video_request.fps,
        video_duration=video_request.total_duration,
        template_config=video_request.template_config.model_dump() if video_request.template_config else None,
        audio_config=video_request.audio_config.model_dump() if video_request.audio_config else None
    )
    
    task = task_service.create_task(
        task_data=task_create,
        user_id=current_user.id
    )
    
    logger.info(f"Video generation task created: {task.id} by user: {current_user.id}")
    
    return ApiResponse(
        success=True,
        data=VideoResponse(
            id=task.id,
            status="queued",
            message="Video generation task has been queued",
            request_params={
                "prompt": video_request.prompt,
                "width": video_request.width,
                "height": video_request.height,
                "fps": video_request.fps,
                "total_duration": video_request.total_duration
            },
            created_at=task.created_at
        ),
        message="Video generation task created successfully"
    )


@router.post(
    "/preview/timeline",
    response_model=ApiResponse[LLMGeneratedResponse]
)
async def preview_timeline(
    video_request: VideoRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    video_service = VideoService(db)
    
    try:
        llm_response = await video_service.llm_service.generate_timeline(
            prompt=video_request.prompt,
            source_type=video_request.source_type,
            source_data=video_request.source_data,
            total_duration=video_request.total_duration,
            width=video_request.width,
            height=video_request.height
        )
        
        logger.info(f"Timeline preview generated for user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=llm_response,
            message="Timeline preview generated successfully"
        )
        
    except Exception as e:
        logger.error(f"Timeline preview error: {e}")
        raise ServiceUnavailableException(
            message=f"Failed to generate timeline preview: {str(e)}",
            service="LLM"
        )


@router.get(
    "/{task_id}",
    response_model=ApiResponse[VideoResponse]
)
async def get_video_status(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.get_task_by_id(task_id, current_user.id)
        
        video_response = VideoResponse(
            id=task.id,
            status=task.status.value if hasattr(task.status, 'value') else str(task.status),
            message=task.progress_message or f"Task is {task.status.value}",
            request_params={
                "prompt": task.prompt,
                "width": task.video_width,
                "height": task.video_height,
                "fps": task.video_fps,
                "total_duration": task.video_duration
            },
            generated_segments=task.segments,
            output_path=task.output_path,
            file_size=task.file_size_bytes,
            duration=task.video_duration,
            resolution=f"{task.video_width}x{task.video_height}",
            created_at=task.created_at,
            completed_at=task.completed_at,
            error=task.error_message
        )
        
        return ApiResponse(
            success=True,
            data=video_response,
            message="Video status retrieved successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.get(
    "/{task_id}/download"
)
async def download_video(
    task_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.get_task_by_id(task_id, current_user.id)
        
        if task.status != TaskStatus.COMPLETED:
            raise ValidationException(
                message=f"Video is not ready. Current status: {task.status.value}"
            )
        
        if not task.output_path:
            raise NotFoundException(
                message="Video file not found",
                resource_type="video",
                resource_id=str(task_id)
            )
        
        video_path = Path(task.output_path)
        
        if not video_path.exists():
            raise NotFoundException(
                message="Video file no longer exists",
                resource_type="video",
                resource_id=str(task_id)
            )
        
        media_type, _ = mimetypes.guess_type(str(video_path))
        if media_type is None:
            media_type = "video/mp4"
        
        filename = task.output_filename or f"video_{task_id}.mp4"
        
        logger.info(f"Video downloaded: {task_id} by user: {current_user.id}")
        
        return FileResponse(
            path=str(video_path),
            media_type=media_type,
            filename=filename
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e
    except ValidationException as e:
        raise e


@router.get(
    "/{task_id}/stream"
)
async def stream_video(
    task_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.get_task_by_id(task_id, current_user.id)
        
        if task.status != TaskStatus.COMPLETED:
            raise ValidationException(
                message=f"Video is not ready. Current status: {task.status.value}"
            )
        
        if not task.output_path:
            raise NotFoundException(
                message="Video file not found",
                resource_type="video",
                resource_id=str(task_id)
            )
        
        video_path = Path(task.output_path)
        
        if not video_path.exists():
            raise NotFoundException(
                message="Video file no longer exists",
                resource_type="video",
                resource_id=str(task_id)
            )
        
        file_size = video_path.stat().st_size
        media_type, _ = mimetypes.guess_type(str(video_path))
        if media_type is None:
            media_type = "video/mp4"
        
        range_header = request.headers.get("range")
        
        if range_header:
            start, end = 0, file_size - 1
            range_match = range_header.strip().lower().startswith("bytes=")
            
            if range_match:
                range_value = range_header[6:]
                if "-" in range_value:
                    start_str, end_str = range_value.split("-", 1)
                    if start_str:
                        start = int(start_str)
                    if end_str:
                        end = int(end_str)
            
            start = max(0, min(start, file_size - 1))
            end = max(start, min(end, file_size - 1))
            content_length = end - start + 1
            
            def iterfile():
                with open(video_path, mode="rb") as file_like:
                    file_like.seek(start)
                    remaining = content_length
                    chunk_size = 1024 * 1024
                    
                    while remaining > 0:
                        read_size = min(chunk_size, remaining)
                        data = file_like.read(read_size)
                        if not data:
                            break
                        yield data
                        remaining -= len(data)
            
            headers = {
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(content_length),
            }
            
            return StreamingResponse(
                iterfile(),
                status_code=206,
                media_type=media_type,
                headers=headers
            )
        
        def iterfile():
            with open(video_path, mode="rb") as file_like:
                while chunk := file_like.read(1024 * 1024):
                    yield chunk
        
        return StreamingResponse(
            iterfile(),
            media_type=media_type,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size)
            }
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e
    except ValidationException as e:
        raise e


@router.get(
    "",
    response_model=ApiResponse[PaginatedResponse[VideoResponse]]
)
async def list_videos(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    result = task_service.get_tasks_list(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        status=status,
        search=search
    )
    
    video_responses = [
        VideoResponse(
            id=task.id,
            status=task.status.value if hasattr(task.status, 'value') else str(task.status),
            message=task.progress_message or "",
            request_params={
                "prompt": task.prompt,
                "width": task.video_width,
                "height": task.video_height,
                "fps": task.video_fps
            },
            output_path=task.output_path,
            file_size=task.file_size_bytes,
            duration=task.video_duration,
            resolution=f"{task.video_width}x{task.video_height}",
            created_at=task.created_at,
            completed_at=task.completed_at
        )
        for task in result["tasks"]
    ]
    
    paginated = PaginatedResponse.create(
        items=video_responses,
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"]
    )
    
    return ApiResponse(
        success=True,
        data=paginated,
        message="Videos retrieved successfully"
    )


@router.delete(
    "/{task_id}",
    response_model=ApiResponse[OperationResult]
)
async def delete_video(
    task_id: UUID,
    permanent: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    task_service = TaskService(db)
    
    try:
        task = task_service.get_task_by_id(task_id, current_user.id)
        
        if task.output_path:
            try:
                video_path = Path(task.output_path)
                if video_path.exists():
                    video_path.unlink()
                    logger.info(f"Video file deleted: {task.output_path}")
            except Exception as e:
                logger.warning(f"Failed to delete video file: {e}")
        
        task_service.delete_task(
            task_id=task_id,
            user_id=current_user.id,
            permanent=permanent
        )
        
        logger.info(f"Video deleted: {task_id} by user: {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=OperationResult(
                success=True,
                affected_count=1,
                message="Video deleted successfully"
            ),
            message="Video deleted successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.post(
    "/cleanup-expired",
    response_model=ApiResponse[OperationResult]
)
async def cleanup_expired_videos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    from backend.app.models.user import UserRole
    
    if current_user.role != UserRole.ADMIN.value:
        raise ForbiddenException(
            message="Only admin users can perform this operation",
            permission="admin:cleanup"
        )
    
    task_service = TaskService(db)
    
    expired_count = task_service.cleanup_old_tasks(
        days=settings.task_history_retention_days
    )
    
    output_dir = Path(settings.output_dir)
    cleaned_files = 0
    if output_dir.exists():
        cutoff_date = datetime.utcnow() - timedelta(days=settings.output_file_ttl_days)
        for video_file in output_dir.glob("*.mp4"):
            try:
                file_mtime = datetime.fromtimestamp(video_file.stat().st_mtime)
                if file_mtime < cutoff_date:
                    video_file.unlink()
                    cleaned_files += 1
            except Exception as e:
                logger.warning(f"Failed to clean up expired file {video_file}: {e}")
    
    logger.info(f"Expired videos cleanup: {expired_count} tasks, {cleaned_files} files")
    
    return ApiResponse(
        success=True,
        data=OperationResult(
            success=True,
            affected_count=expired_count + cleaned_files,
            message=f"Cleaned up {expired_count} expired tasks and {cleaned_files} video files"
        ),
        message="Expired videos cleanup completed"
    )
