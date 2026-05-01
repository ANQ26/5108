from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from enum import Enum as PyEnum

from pydantic import BaseModel, Field


class FileType(str, PyEnum):
    EXCEL = "excel"
    CSV = "csv"
    JSON = "json"
    MARKDOWN = "markdown"
    TEXT = "text"
    GIT_LOG = "git_log"
    AUDIO = "audio"
    VIDEO = "video"
    OTHER = "other"


class FileScanStatus(str, PyEnum):
    PENDING = "pending"
    SCANNING = "scanning"
    CLEAN = "clean"
    SUSPICIOUS = "suspicious"
    MALICIOUS = "malicious"
    FAILED = "failed"


class FileBase(BaseModel):
    description: Optional[str] = Field(default=None, max_length=1000)


class FileUploadResponse(BaseModel):
    id: UUID
    user_id: UUID
    
    original_filename: str
    stored_filename: str
    
    file_type: FileType
    mime_type: Optional[str]
    
    file_size_bytes: int
    file_size_kb: float
    file_size_mb: float
    file_size_human: str
    file_extension: Optional[str]
    
    scan_status: FileScanStatus
    scan_message: Optional[str]
    is_scan_complete: bool
    is_safe: bool
    
    is_active: bool
    is_private: bool
    
    created_at: datetime
    
    class Config:
        from_attributes = True


class FileResponse(BaseModel):
    id: UUID
    user_id: UUID
    
    original_filename: str
    file_type: FileType
    mime_type: Optional[str]
    
    file_size_bytes: int
    file_size_kb: float
    file_size_mb: float
    file_size_human: str
    file_extension: Optional[str]
    
    description: Optional[str]
    metadata: Optional[Dict[str, Any]]
    
    scan_status: FileScanStatus
    scan_message: Optional[str]
    is_scan_complete: bool
    is_safe: bool
    
    is_active: bool
    is_private: bool
    used_in_tasks_count: int
    
    created_at: datetime
    updated_at: datetime
    last_accessed_at: Optional[datetime]
    expires_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class FileListResponse(BaseModel):
    files: List[FileResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


class FileUpdate(BaseModel):
    description: Optional[str] = Field(default=None, max_length=1000)
    is_private: Optional[bool] = None


class FileDeleteResponse(BaseModel):
    file_id: UUID
    success: bool
    message: str


class FileScanResult(BaseModel):
    file_id: UUID
    scan_status: FileScanStatus
    scan_message: Optional[str]
    scan_result: Optional[Dict[str, Any]]
    is_safe: bool
