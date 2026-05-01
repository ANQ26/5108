import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import Dict, Any, Optional, List

from sqlalchemy import (
    Column, String, DateTime, Integer, Float, Text,
    ForeignKey, Boolean, JSON, Enum as SQLEnum
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from backend.app.core.database import Base


class TaskStatus(str, PyEnum):
    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


class TaskPriority(int, PyEnum):
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4


class TaskStage(str, PyEnum):
    INITIALIZING = "initializing"
    LLM_PROCESSING = "llm_processing"
    DATA_PROCESSING = "data_processing"
    TEMPLATE_GENERATING = "template_generating"
    RENDERING = "rendering"
    VIDEO_ENCODING = "video_encoding"
    CLEANUP = "cleanup"


class Task(Base):
    __tablename__ = "tasks"
    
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
    
    file_id = Column(
        UUID(as_uuid=True) if hasattr(UUID, 'as_uuid') else String(36),
        ForeignKey("files.id", ondelete="SET NULL"),
        nullable=True
    )
    
    title = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    prompt = Column(Text, nullable=False)
    source_type = Column(String(50), default="text", nullable=False)
    
    status = Column(
        SQLEnum(TaskStatus),
        default=TaskStatus.PENDING,
        nullable=False,
        index=True
    )
    priority = Column(
        SQLEnum(TaskPriority),
        default=TaskPriority.NORMAL,
        nullable=False
    )
    stage = Column(
        SQLEnum(TaskStage),
        nullable=True
    )
    
    progress = Column(Float, default=0.0, nullable=False)
    progress_message = Column(String(500), nullable=True)
    
    video_width = Column(Integer, default=1920, nullable=False)
    video_height = Column(Integer, default=1080, nullable=False)
    video_fps = Column(Integer, default=30, nullable=False)
    video_duration = Column(Float, nullable=True)
    
    template_config = Column(JSON, nullable=True)
    audio_config = Column(JSON, nullable=True)
    segments = Column(JSON, nullable=True)
    chart_configs = Column(JSON, nullable=True)
    
    template_path = Column(String(1000), nullable=True)
    frame_dir = Column(String(1000), nullable=True)
    output_path = Column(String(1000), nullable=True)
    output_filename = Column(String(500), nullable=True)
    
    file_size_bytes = Column(Integer, nullable=True)
    
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=1, nullable=False)
    
    error_message = Column(Text, nullable=True)
    error_details = Column(JSON, nullable=True)
    
    worker_id = Column(String(100), nullable=True)
    
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    failed_at = Column(DateTime, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    
    estimated_remaining_seconds = Column(Integer, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    
    is_deleted = Column(Boolean, default=False, nullable=False)
    
    user = relationship("User", back_populates="tasks")
    file = relationship("File", back_populates="tasks")
    
    def get_duration_seconds(self) -> Optional[float]:
        if self.video_duration:
            return self.video_duration
        return None
    
    def get_resolution(self) -> str:
        return f"{self.video_width}x{self.video_height}"
    
    def get_file_size_mb(self) -> Optional[float]:
        if self.file_size_bytes:
            return self.file_size_bytes / (1024 * 1024)
        return None
    
    def can_cancel(self) -> bool:
        return self.status in [
            TaskStatus.PENDING,
            TaskStatus.QUEUED,
            TaskStatus.PROCESSING
        ]
    
    def can_retry(self) -> bool:
        return (
            self.status in [TaskStatus.FAILED, TaskStatus.TIMED_OUT] and
            self.retry_count < self.max_retries
        )
    
    def to_dict(self, include_sensitive: bool = False) -> dict:
        data = {
            "id": str(self.id) if self.id else None,
            "user_id": str(self.user_id) if self.user_id else None,
            "file_id": str(self.file_id) if self.file_id else None,
            "title": self.title,
            "description": self.description,
            "prompt": self.prompt,
            "source_type": self.source_type,
            "status": self.status.value if self.status else None,
            "priority": self.priority.value if self.priority else None,
            "stage": self.stage.value if self.stage else None,
            "progress": self.progress,
            "progress_message": self.progress_message,
            "video_width": self.video_width,
            "video_height": self.video_height,
            "video_fps": self.video_fps,
            "video_duration": self.video_duration,
            "resolution": self.get_resolution(),
            "file_size_bytes": self.file_size_bytes,
            "file_size_mb": self.get_file_size_mb(),
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "can_cancel": self.can_cancel(),
            "can_retry": self.can_retry(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "failed_at": self.failed_at.isoformat() if self.failed_at else None,
            "cancelled_at": self.cancelled_at.isoformat() if self.cancelled_at else None,
            "estimated_remaining_seconds": self.estimated_remaining_seconds,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None
        }
        
        if self.template_config:
            data["template_config"] = self.template_config
        if self.audio_config:
            data["audio_config"] = self.audio_config
        if self.segments:
            data["segments"] = self.segments
        
        if include_sensitive:
            data.update({
                "template_path": self.template_path,
                "frame_dir": self.frame_dir,
                "output_path": self.output_path,
                "output_filename": self.output_filename,
                "error_message": self.error_message,
                "error_details": self.error_details,
                "worker_id": self.worker_id,
                "is_deleted": self.is_deleted
            })
        
        return data
    
    def __repr__(self) -> str:
        return f"<Task {self.id} [{self.status.value}]>"
