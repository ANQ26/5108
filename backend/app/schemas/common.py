from typing import Optional, Generic, TypeVar, List, Any, Dict
from datetime import datetime
from enum import Enum as PyEnum

from pydantic import BaseModel, Field, field_validator


T = TypeVar('T')


class SortDirection(str, PyEnum):
    ASC = "asc"
    DESC = "desc"


class ApiResponse(BaseModel, Generic[T]):
    success: bool = True
    data: Optional[T] = None
    message: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class ErrorDetail(BaseModel):
    code: str
    message: str
    field: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class ErrorResponse(BaseModel):
    success: bool = False
    error: ErrorDetail
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1, description="Page number starting from 1")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")
    
    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size
    
    @property
    def limit(self) -> int:
        return self.page_size


class SortParams(BaseModel):
    sort_by: str = Field(default="created_at", description="Field to sort by")
    sort_direction: SortDirection = Field(default=SortDirection.DESC, description="Sort direction")
    
    @field_validator('sort_by')
    @classmethod
    def validate_sort_field(cls, v: str) -> str:
        allowed_fields = [
            'created_at', 'updated_at', 'status', 'priority',
            'title', 'file_size_bytes', 'video_duration'
        ]
        if v not in allowed_fields:
            return 'created_at'
        return v


class FilterParams(BaseModel):
    status: Optional[str] = None
    search: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool
    
    @classmethod
    def create(
        cls,
        items: List[T],
        total: int,
        page: int,
        page_size: int
    ) -> 'PaginatedResponse[T]':
        total_pages = (total + page_size - 1) // page_size
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1
        )


class HealthCheckResponse(BaseModel):
    status: str = "healthy"
    app_name: str
    version: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    database_status: str = "connected"
    uptime_seconds: float = 0.0


class OperationResult(BaseModel):
    success: bool
    affected_count: int = 0
    message: Optional[str] = None
    errors: Optional[List[str]] = None
