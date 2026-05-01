import os
import io
import uuid
import hashlib
import logging
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID

import pandas as pd
from sqlalchemy.orm import Session
from fastapi import UploadFile

from backend.app.core.config import get_settings
from backend.app.core.exceptions import (
    NotFoundException,
    FileUploadException,
    ForbiddenException,
    ValidationException
)
from backend.app.models.file import File, FileType, FileScanStatus
from backend.app.schemas.file import (
    FileUploadResponse, FileResponse, FileListResponse,
    FileUpdate, FileDeleteResponse, FileScanResult
)
from backend.app.schemas.common import PaginatedResponse

settings = get_settings()
logger = logging.getLogger(__name__)


DANGEROUS_EXTENSIONS = {
    '.exe', '.bat', '.cmd', '.sh', '.bash', '.php', '.js', '.py',
    '.dll', '.so', '.dylib', '.phtml', '.php3', '.php4', '.php5',
    '.phar', '.cgi', '.pl', '.cgi', '.asp', '.aspx', '.jsp', '.jspx'
}

MAGIC_SIGNATURES = {
    b'\x4D\x5A': 'exe/dll',
    b'\x7F\x45\x4C\x46': 'elf/so',
    b'\xCA\xFE\xBA\xBE': 'java/class',
    b'\x23\x21': 'script',
    b'\x3C\x3F\x70\x68\x70': 'php',
    b'\x3C\x73\x63\x72\x69\x70\x74': 'script_tag'
}


class FileService:
    def __init__(self, db: Session):
        self.db = db
    
    async def upload_file(
        self,
        file: UploadFile,
        user_id: UUID,
        description: Optional[str] = None,
        upload_ip: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> FileUploadResponse:
        if not file.filename:
            raise FileUploadException(
                message="No filename provided",
                reason="empty_filename"
            )
        
        original_filename = file.filename
        file_extension = Path(original_filename).suffix.lower()
        
        self._validate_file_extension(file_extension, original_filename)
        
        content = await file.read()
        
        self._validate_file_size(len(content), original_filename)
        
        self._validate_file_content(content, file_extension, original_filename)
        
        file_type = self._detect_file_type(file_extension, content)
        
        file_hash = hashlib.sha256(content).hexdigest()
        
        stored_filename = f"{uuid.uuid4().hex}{file_extension}"
        
        relative_path = Path(str(user_id)) / stored_filename
        absolute_path = settings.upload_dir / relative_path
        
        absolute_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(absolute_path, 'wb') as f:
            f.write(content)
        
        file_record = File(
            user_id=user_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_path=str(absolute_path),
            file_type=file_type,
            mime_type=file.content_type,
            file_size_bytes=len(content),
            file_extension=file_extension,
            file_hash=file_hash,
            description=description,
            scan_status=FileScanStatus.PENDING,
            is_active=True,
            is_private=True,
            upload_ip=upload_ip,
            user_agent=user_agent,
            expires_at=datetime.utcnow() + timedelta(days=30)
        )
        
        self.db.add(file_record)
        self.db.commit()
        self.db.refresh(file_record)
        
        asyncio.create_task(self._scan_file_async(file_record.id))
        
        return FileUploadResponse.model_validate(file_record)
    
    def _validate_file_extension(self, extension: str, filename: str) -> None:
        if not extension:
            raise FileUploadException(
                message=f"File has no extension",
                reason="no_extension",
                filename=filename
            )
        
        if extension in DANGEROUS_EXTENSIONS:
            raise FileUploadException(
                message=f"File type not allowed",
                reason="dangerous_extension",
                filename=filename,
                details={"extension": extension}
            )
        
        allowed_types_lower = [ext.lower() for ext in settings.allowed_upload_types]
        if extension.lower() not in allowed_types_lower:
            raise FileUploadException(
                message=f"File type not allowed",
                reason="invalid_extension",
                filename=filename,
                details={
                    "extension": extension,
                    "allowed": settings.allowed_upload_types
                }
            )
    
    def _validate_file_size(self, size: int, filename: str) -> None:
        if size <= 0:
            raise FileUploadException(
                message="File is empty",
                reason="empty_file",
                filename=filename
            )
        
        if size > settings.max_upload_size:
            max_mb = settings.max_upload_size / (1024 * 1024)
            actual_mb = size / (1024 * 1024)
            raise FileUploadException(
                message=f"File too large. Max {max_mb:.1f}MB, got {actual_mb:.1f}MB",
                reason="file_too_large",
                filename=filename,
                details={
                    "max_size_bytes": settings.max_upload_size,
                    "actual_size_bytes": size
                }
            )
    
    def _validate_file_content(
        self,
        content: bytes,
        extension: str,
        filename: str
    ) -> None:
        for signature, file_type in MAGIC_SIGNATURES.items():
            if content.startswith(signature):
                raise FileUploadException(
                    message=f"File contains dangerous content",
                    reason="malicious_content",
                    filename=filename,
                    details={"detected_type": file_type}
                )
        
        if extension == '.xlsx' or extension == '.xls':
            if not (
                content.startswith(b'PK\x03\x04') or
                content.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1')
            ):
                raise FileUploadException(
                    message="Invalid Excel file format",
                    reason="invalid_format",
                    filename=filename
                )
        
        if extension == '.csv' or extension == '.txt':
            try:
                content.decode('utf-8')
            except UnicodeDecodeError:
                try:
                    content.decode('gbk')
                except UnicodeDecodeError:
                    raise FileUploadException(
                        message="File encoding not supported",
                        reason="invalid_encoding",
                        filename=filename
                    )
    
    def _detect_file_type(self, extension: str, content: bytes) -> FileType:
        ext_map = {
            '.xlsx': FileType.EXCEL,
            '.xls': FileType.EXCEL,
            '.xlsm': FileType.EXCEL,
            '.csv': FileType.CSV,
            '.json': FileType.JSON,
            '.md': FileType.MARKDOWN,
            '.markdown': FileType.MARKDOWN,
            '.txt': FileType.TEXT,
        }
        
        return ext_map.get(extension.lower(), FileType.OTHER)
    
    async def _scan_file_async(self, file_id: UUID) -> FileScanResult:
        try:
            with settings.get_db_context() as db:
                file_record = db.query(File).filter(File.id == file_id).first()
                
                if not file_record:
                    return FileScanResult(
                        file_id=file_id,
                        scan_status=FileScanStatus.FAILED,
                        scan_message="File not found",
                        is_safe=False
                    )
                
                file_record.scan_status = FileScanStatus.SCANNING
                db.commit()
                
                is_safe = True
                scan_message = "File is clean"
                scan_result = {}
                
                if file_record.file_path and os.path.exists(file_record.file_path):
                    try:
                        with open(file_record.file_path, 'rb') as f:
                            content = f.read()
                        
                        for signature, detected_type in MAGIC_SIGNATURES.items():
                            if content.startswith(signature):
                                is_safe = False
                                scan_message = f"Suspicious content detected: {detected_type}"
                                scan_result = {
                                    "suspicious": True,
                                    "type": detected_type,
                                    "severity": "high"
                                }
                                break
                        
                        if is_safe and file_record.file_extension in ['.xlsx', '.xls', '.csv']:
                            try:
                                import pandas as pd
                                import io
                                
                                if file_record.file_extension in ['.xlsx', '.xls']:
                                    df = pd.read_excel(io.BytesIO(content))
                                else:
                                    df = pd.read_csv(io.BytesIO(content))
                                
                                scan_result["data_info"] = {
                                    "rows": len(df),
                                    "columns": list(df.columns)
                                }
                            except Exception as e:
                                logger.warning(f"Could not parse data file: {e}")
                    
                    except Exception as e:
                        logger.error(f"File scan error: {e}")
                        is_safe = False
                        scan_message = f"Scan failed: {str(e)}"
                
                file_record.scan_status = (
                    FileScanStatus.CLEAN if is_safe else
                    FileScanStatus.SUSPICIOUS if not is_safe and scan_result.get("suspicious") else
                    FileScanStatus.MALICIOUS
                )
                file_record.scan_message = scan_message
                file_record.scan_result = scan_result
                db.commit()
                db.refresh(file_record)
                
                return FileScanResult(
                    file_id=file_id,
                    scan_status=file_record.scan_status,
                    scan_message=scan_message,
                    scan_result=scan_result,
                    is_safe=is_safe
                )
                
        except Exception as e:
            logger.error(f"Async scan error: {e}")
            return FileScanResult(
                file_id=file_id,
                scan_status=FileScanStatus.FAILED,
                scan_message=str(e),
                is_safe=False
            )
    
    def get_file_by_id(
        self,
        file_id: UUID,
        user_id: Optional[UUID] = None
    ) -> File:
        file_record = self.db.query(File).filter(File.id == file_id).first()
        
        if not file_record:
            raise NotFoundException(
                message="File not found",
                resource_type="file",
                resource_id=str(file_id)
            )
        
        if user_id and file_record.user_id != user_id:
            if file_record.is_private:
                raise ForbiddenException(
                    message="Access to this file is forbidden"
                )
        
        return file_record
    
    def get_file_response(
        self,
        file_id: UUID,
        user_id: UUID
    ) -> FileResponse:
        file_record = self.get_file_by_id(file_id, user_id)
        return FileResponse.model_validate(file_record)
    
    def list_user_files(
        self,
        user_id: UUID,
        page: int = 1,
        page_size: int = 20,
        file_type: Optional[str] = None,
        search: Optional[str] = None
    ) -> PaginatedResponse[FileResponse]:
        query = self.db.query(File).filter(
            File.user_id == user_id,
            File.is_active == True,
            File.deleted_at == None
        )
        
        if file_type:
            query = query.filter(File.file_type == file_type)
        
        if search:
            query = query.filter(
                File.original_filename.ilike(f"%{search}%")
            )
        
        total = query.count()
        
        offset = (page - 1) * page_size
        files = query.order_by(
            File.created_at.desc()
        ).offset(offset).limit(page_size).all()
        
        file_responses = [FileResponse.model_validate(f) for f in files]
        
        return PaginatedResponse.create(
            items=file_responses,
            total=total,
            page=page,
            page_size=page_size
        )
    
    def update_file(
        self,
        file_id: UUID,
        user_id: UUID,
        update_data: FileUpdate
    ) -> FileResponse:
        file_record = self.get_file_by_id(file_id, user_id)
        
        if file_record.user_id != user_id:
            raise ForbiddenException(
                message="You cannot update this file"
            )
        
        update_dict = update_data.model_dump(exclude_unset=True)
        
        for key, value in update_dict.items():
            setattr(file_record, key, value)
        
        self.db.commit()
        self.db.refresh(file_record)
        
        return FileResponse.model_validate(file_record)
    
    def delete_file(
        self,
        file_id: UUID,
        user_id: UUID,
        permanent: bool = False
    ) -> FileDeleteResponse:
        file_record = self.get_file_by_id(file_id, user_id)
        
        if file_record.user_id != user_id:
            raise ForbiddenException(
                message="You cannot delete this file"
            )
        
        if permanent:
            if file_record.file_path and os.path.exists(file_record.file_path):
                try:
                    os.remove(file_record.file_path)
                except Exception as e:
                    logger.warning(f"Could not delete file: {e}")
            
            self.db.delete(file_record)
            message = "File permanently deleted"
        else:
            file_record.is_active = False
            file_record.deleted_at = datetime.utcnow()
            message = "File deleted (soft delete)"
        
        self.db.commit()
        
        return FileDeleteResponse(
            file_id=file_id,
            success=True,
            message=message
        )
    
    def scan_file(self, file_id: UUID, user_id: UUID) -> FileScanResult:
        file_record = self.get_file_by_id(file_id, user_id)
        
        if file_record.scan_status == FileScanStatus.SCANNING:
            raise ValidationException(
                message="File is already being scanned"
            )
        
        file_record.scan_status = FileScanStatus.PENDING
        self.db.commit()
        
        import asyncio
        asyncio.create_task(self._scan_file_async(file_id))
        
        return FileScanResult(
            file_id=file_id,
            scan_status=FileScanStatus.SCANNING,
            scan_message="Scan started",
            is_safe=False
        )
    
    def get_file_path_for_processing(
        self,
        file_id: UUID,
        user_id: UUID
    ) -> Tuple[str, str]:
        file_record = self.get_file_by_id(file_id, user_id)
        
        if not file_record.is_safe():
            if file_record.scan_status == FileScanStatus.PENDING:
                raise ValidationException(
                    message="File is still being scanned. Please wait."
                )
            elif file_record.scan_status == FileScanStatus.SUSPICIOUS:
                raise ForbiddenException(
                    message="File is marked as suspicious. Cannot use for processing."
                )
            elif file_record.scan_status == FileScanStatus.MALICIOUS:
                raise ForbiddenException(
                    message="File is marked as malicious. Cannot use for processing."
                )
        
        if not file_record.path_exists():
            raise NotFoundException(
                message="File no longer exists on disk",
                resource_type="file",
                resource_id=str(file_id)
            )
        
        return file_record.file_path, file_record.original_filename
