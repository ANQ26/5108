import uuid
from datetime import datetime
from enum import Enum as PyEnum
from pathlib import Path

from sqlalchemy import (
    Column, String, DateTime, Integer, Text,
    ForeignKey, Boolean, JSON, Enum as SQLEnum
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from backend.app.core.database import Base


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


class File(Base):
    __tablename__ = "files"
    
    id = Column(
        UUID(as_uuid=True) if hasattr(UUID, 'as_uuid') else String(36),
        primary_key=True,
        default=uuid.uuid4
    )
    
    user_id = Column(
        UUID(as_uuid=True) if hasattr(UUID, 'as_uuid') else String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    original_filename = Column(String(500), nullable=False)
    stored_filename = Column(String(500), nullable=False, unique=True)
    file_path = Column(String(1000), nullable=False)
    
    file_type = Column(
        SQLEnum(FileType),
        default=FileType.OTHER,
        nullable=False
    )
    mime_type = Column(String(100), nullable=True)
    
    file_size_bytes = Column(Integer, nullable=False)
    file_extension = Column(String(20), nullable=True)
    
    scan_status = Column(
        SQLEnum(FileScanStatus),
        default=FileScanStatus.PENDING,
        nullable=False
    )
    scan_result = Column(JSON, nullable=True)
    scan_message = Column(String(500), nullable=True)
    
    file_hash = Column(String(128), nullable=True)
    
    description = Column(Text, nullable=True)
    metadata = Column(JSON, nullable=True)
    
    is_active = Column(Boolean, default=True, nullable=False)
    is_private = Column(Boolean, default=True, nullable=False)
    
    used_in_tasks_count = Column(Integer, default=0, nullable=False)
    
    upload_ip = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    last_accessed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True)
    
    tasks = relationship("Task", back_populates="file", lazy="dynamic")
    user = relationship("User", back_populates="files")
    
    def get_file_size_kb(self) -> float:
        return self.file_size_bytes / 1024
    
    def get_file_size_mb(self) -> float:
        return self.file_size_bytes / (1024 * 1024)
    
    def get_file_size_gb(self) -> float:
        return self.file_size_bytes / (1024 * 1024 * 1024)
    
    def get_human_readable_size(self) -> str:
        size = self.file_size_bytes
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.2f} {unit}"
            size /= 1024
        return f"{size:.2f} PB"
    
    def is_scan_complete(self) -> bool:
        return self.scan_status in [
            FileScanStatus.CLEAN,
            FileScanStatus.SUSPICIOUS,
            FileScanStatus.MALICIOUS
        ]
    
    def is_safe(self) -> bool:
        return self.scan_status == FileScanStatus.CLEAN
    
    def path_exists(self) -> bool:
        return Path(self.file_path).exists() if self.file_path else False
    
    def to_dict(self, include_sensitive: bool = False) -> dict:
        data = {
            "id": str(self.id) if self.id else None,
            "user_id": str(self.user_id) if self.user_id else None,
            "original_filename": self.original_filename,
            "file_type": self.file_type.value if self.file_type else None,
            "mime_type": self.mime_type,
            "file_size_bytes": self.file_size_bytes,
            "file_size_kb": self.get_file_size_kb(),
            "file_size_mb": self.get_file_size_mb(),
            "file_size_human": self.get_human_readable_size(),
            "file_extension": self.file_extension,
            "scan_status": self.scan_status.value if self.scan_status else None,
            "scan_message": self.scan_message,
            "is_scan_complete": self.is_scan_complete(),
            "is_safe": self.is_safe(),
            "description": self.description,
            "metadata": self.metadata,
            "is_active": self.is_active,
            "is_private": self.is_private,
            "used_in_tasks_count": self.used_in_tasks_count,
            "path_exists": self.path_exists(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_accessed_at": self.last_accessed_at.isoformat() if self.last_accessed_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None
        }
        
        if include_sensitive:
            data.update({
                "stored_filename": self.stored_filename,
                "file_path": self.file_path,
                "file_hash": self.file_hash,
                "scan_result": self.scan_result,
                "upload_ip": self.upload_ip,
                "user_agent": self.user_agent,
                "deleted_at": self.deleted_at.isoformat() if self.deleted_at else None
            })
        
        return data
    
    def __repr__(self) -> str:
        return f"<File {self.id}: {self.original_filename} [{self.file_type.value}]>"
