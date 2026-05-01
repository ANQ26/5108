from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from enum import Enum as PyEnum

from pydantic import BaseModel, Field, field_validator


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


class SourceType(str, PyEnum):
    TEXT = "text"
    EXCEL = "excel"
    CSV = "csv"
    JSON = "json"
    MARKDOWN = "markdown"
    GIT_LOG = "git_log"


class TaskBase(BaseModel):
    title: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None)
    prompt: str = Field(..., min_length=1)
    source_type: str = Field(default="text")
    
    video_width: int = Field(default=1920, ge=100, le=4096)
    video_height: int = Field(default=1080, ge=100, le=4096)
    video_fps: int = Field(default=30, ge=1, le=120)
    video_duration: Optional[float] = Field(default=None, ge=1, le=300)
    
    priority: int = Field(default=TaskPriority.NORMAL.value, ge=1, le=4)
    
    template_config: Optional[Dict[str, Any]] = Field(default=None)
    audio_config: Optional[Dict[str, Any]] = Field(default=None)
    
    @field_validator('source_type')
    @classmethod
    def validate_source_type(cls, v: str) -> str:
        valid_types = [t.value for t in SourceType]
        if v not in valid_types:
            return "text"
        return v


class TaskCreate(TaskBase):
    file_id: Optional[UUID] = Field(default=None)
    
    @field_validator('prompt')
    @classmethod
    def validate_prompt(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 1:
            raise ValueError("Prompt cannot be empty")
        return v


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None)
    priority: Optional[int] = Field(default=None, ge=1, le=4)


class TaskProgress(BaseModel):
    task_id: UUID
    status: TaskStatus
    stage: Optional[TaskStage] = None
    progress: float = Field(ge=0, le=100)
    progress_message: Optional[str] = None
    estimated_remaining_seconds: Optional[int] = None


class TaskResponse(BaseModel):
    id: UUID
    user_id: UUID
    file_id: Optional[UUID]
    
    title: Optional[str]
    description: Optional[str]
    prompt: str
    source_type: str
    
    status: TaskStatus
    priority: TaskPriority
    stage: Optional[TaskStage]
    
    progress: float
    progress_message: Optional[str]
    
    video_width: int
    video_height: int
    video_fps: int
    video_duration: Optional[float]
    resolution: Optional[str]
    
    file_size_bytes: Optional[int]
    file_size_mb: Optional[float]
    
    retry_count: int
    max_retries: int
    
    can_cancel: bool
    can_retry: bool
    
    template_config: Optional[Dict[str, Any]] = None
    audio_config: Optional[Dict[str, Any]] = None
    segments: Optional[List[Dict[str, Any]]] = None
    
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    failed_at: Optional[datetime]
    cancelled_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    expires_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class TaskListResponse(BaseModel):
    tasks: List[TaskResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


class BatchTaskRequest(BaseModel):
    prompts: List[str] = Field(..., min_length=1, max_length=10)
    source_type: str = Field(default="text")
    video_width: int = Field(default=1920)
    video_height: int = Field(default=1080)
    video_fps: int = Field(default=30)
    priority: int = Field(default=TaskPriority.NORMAL.value)


class BatchTaskResult(BaseModel):
    task_id: UUID
    success: bool
    message: Optional[str] = None


class BatchTaskResponse(BaseModel):
    total_requested: int
    created_count: int
    failed_count: int
    results: List[BatchTaskResult]


class TaskCancelResponse(BaseModel):
    task_id: UUID
    success: bool
    message: str
    cancelled_at: datetime


class TaskRetryResponse(BaseModel):
    task_id: UUID
    new_task_id: UUID
    success: bool
    message: str


class TaskDeleteResponse(BaseModel):
    task_id: UUID
    success: bool
    message: str
