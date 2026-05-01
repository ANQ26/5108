import logging
from typing import Any, Optional
from uuid import UUID

from fastapi import (
    APIRouter, Depends, UploadFile, File, Form, Query, Request
)
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.exceptions import NotFoundException, ForbiddenException
from backend.app.api.deps import get_current_user, get_current_user_id
from backend.app.models.user import User
from backend.app.schemas.file import (
    FileUploadResponse, FileResponse, FileUpdate,
    FileDeleteResponse, FileScanResult
)
from backend.app.schemas.common import ApiResponse, PaginatedResponse, OperationResult
from backend.app.services.file_service import FileService

router = APIRouter(prefix="/files", tags=["files"])

logger = logging.getLogger(__name__)


@router.post(
    "/upload",
    response_model=ApiResponse[FileUploadResponse],
    status_code=201
)
async def upload_file(
    request: Request,
    file: UploadFile = File(..., description="File to upload"),
    description: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    file_service = FileService(db)
    
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    
    try:
        result = await file_service.upload_file(
            file=file,
            user_id=current_user.id,
            description=description,
            upload_ip=client_ip,
            user_agent=user_agent
        )
        
        logger.info(f"File uploaded by user {current_user.id}: {file.filename}")
        
        return ApiResponse(
            success=True,
            data=result,
            message="File uploaded successfully"
        )
        
    except Exception as e:
        logger.error(f"File upload error: {e}")
        raise


@router.get(
    "",
    response_model=ApiResponse[PaginatedResponse[FileResponse]]
)
async def list_files(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    file_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    file_service = FileService(db)
    
    result = file_service.list_user_files(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        file_type=file_type,
        search=search
    )
    
    return ApiResponse(
        success=True,
        data=result,
        message="Files retrieved successfully"
    )


@router.get(
    "/{file_id}",
    response_model=ApiResponse[FileResponse]
)
async def get_file(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    file_service = FileService(db)
    
    try:
        result = file_service.get_file_response(
            file_id=file_id,
            user_id=current_user.id
        )
        
        return ApiResponse(
            success=True,
            data=result,
            message="File retrieved successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.put(
    "/{file_id}",
    response_model=ApiResponse[FileResponse]
)
async def update_file(
    file_id: UUID,
    update_data: FileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    file_service = FileService(db)
    
    try:
        result = file_service.update_file(
            file_id=file_id,
            user_id=current_user.id,
            update_data=update_data
        )
        
        logger.info(f"File updated: {file_id} by user {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=result,
            message="File updated successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.delete(
    "/{file_id}",
    response_model=ApiResponse[FileDeleteResponse]
)
async def delete_file(
    file_id: UUID,
    permanent: bool = Query(default=False, description="Permanently delete file"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    file_service = FileService(db)
    
    try:
        result = file_service.delete_file(
            file_id=file_id,
            user_id=current_user.id,
            permanent=permanent
        )
        
        logger.info(f"File deleted: {file_id} by user {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=result,
            message="File deleted successfully"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.post(
    "/{file_id}/scan",
    response_model=ApiResponse[FileScanResult]
)
async def scan_file(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    file_service = FileService(db)
    
    try:
        result = file_service.scan_file(
            file_id=file_id,
            user_id=current_user.id
        )
        
        logger.info(f"File scan initiated: {file_id} by user {current_user.id}")
        
        return ApiResponse(
            success=True,
            data=result,
            message="File scan started"
        )
        
    except NotFoundException as e:
        raise e
    except ForbiddenException as e:
        raise e


@router.delete(
    "",
    response_model=ApiResponse[OperationResult]
)
async def delete_multiple_files(
    file_ids: str = Query(..., description="Comma-separated file IDs"),
    permanent: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    file_service = FileService(db)
    
    ids_list = [UUID(fid.strip()) for fid in file_ids.split(",") if fid.strip()]
    
    deleted_count = 0
    errors = []
    
    for file_id in ids_list:
        try:
            file_service.delete_file(
                file_id=file_id,
                user_id=current_user.id,
                permanent=permanent
            )
            deleted_count += 1
        except Exception as e:
            errors.append(f"{file_id}: {str(e)}")
    
    logger.info(
        f"Bulk delete: {deleted_count} files deleted, {len(errors)} errors "
        f"by user {current_user.id}"
    )
    
    return ApiResponse(
        success=True,
        data=OperationResult(
            success=len(errors) == 0,
            affected_count=deleted_count,
            errors=errors if errors else None,
            message=f"Deleted {deleted_count} of {len(ids_list)} files"
        ),
        message=f"Deleted {deleted_count} files"
    )
