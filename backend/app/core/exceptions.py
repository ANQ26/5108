from typing import Optional, Any, Dict
from fastapi import HTTPException, status


class AppException(Exception):
    def __init__(
        self,
        message: str = "An unexpected error occurred",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code: str = "INTERNAL_ERROR",
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": False,
            "error": {
                "code": self.error_code,
                "message": self.message,
                "details": self.details
            }
        }
    
    def to_http_exception(self) -> HTTPException:
        return HTTPException(
            status_code=self.status_code,
            detail=self.to_dict()
        )


class NotFoundException(AppException):
    def __init__(
        self,
        message: str = "Resource not found",
        resource_type: str = "resource",
        resource_id: Optional[str] = None
    ):
        details = {"resource_type": resource_type}
        if resource_id:
            details["resource_id"] = resource_id
        
        super().__init__(
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
            details=details
        )


class UnauthorizedException(AppException):
    def __init__(
        self,
        message: str = "Authentication required",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="UNAUTHORIZED",
            details=details
        )


class ForbiddenException(AppException):
    def __init__(
        self,
        message: str = "Access forbidden",
        permission: Optional[str] = None
    ):
        details = {}
        if permission:
            details["required_permission"] = permission
        
        super().__init__(
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="FORBIDDEN",
            details=details
        )


class ValidationException(AppException):
    def __init__(
        self,
        message: str = "Validation failed",
        errors: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            details={"errors": errors or {}}
        )


class ConflictException(AppException):
    def __init__(
        self,
        message: str = "Resource conflict",
        conflict_type: str = "duplicate",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            error_code="CONFLICT",
            details={"conflict_type": conflict_type, **(details or {})}
        )


class ServiceUnavailableException(AppException):
    def __init__(
        self,
        message: str = "Service temporarily unavailable",
        service: Optional[str] = None,
        retry_after: Optional[int] = None
    ):
        details = {}
        if service:
            details["service"] = service
        if retry_after:
            details["retry_after_seconds"] = retry_after
        
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="SERVICE_UNAVAILABLE",
            details=details
        )


class RateLimitException(AppException):
    def __init__(
        self,
        message: str = "Rate limit exceeded",
        limit: Optional[int] = None,
        window_seconds: Optional[int] = None
    ):
        details = {}
        if limit:
            details["limit"] = limit
        if window_seconds:
            details["window_seconds"] = window_seconds
        
        super().__init__(
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="RATE_LIMIT_EXCEEDED",
            details=details
        )


class FileUploadException(AppException):
    def __init__(
        self,
        message: str = "File upload failed",
        reason: str = "unknown",
        filename: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        error_details = {"reason": reason, **(details or {})}
        if filename:
            error_details["filename"] = filename
        
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="FILE_UPLOAD_ERROR",
            details=error_details
        )


class TaskProcessingException(AppException):
    def __init__(
        self,
        message: str = "Task processing failed",
        task_id: Optional[str] = None,
        stage: Optional[str] = None,
        original_error: Optional[str] = None
    ):
        details = {}
        if task_id:
            details["task_id"] = task_id
        if stage:
            details["stage"] = stage
        if original_error:
            details["original_error"] = original_error
        
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="TASK_PROCESSING_ERROR",
            details=details
        )


class TimeoutException(AppException):
    def __init__(
        self,
        message: str = "Operation timed out",
        operation: Optional[str] = None,
        timeout_seconds: Optional[float] = None
    ):
        details = {}
        if operation:
            details["operation"] = operation
        if timeout_seconds:
            details["timeout_seconds"] = timeout_seconds
        
        super().__init__(
            message=message,
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            error_code="TIMEOUT",
            details=details
        )


class InsufficientQuotaException(AppException):
    def __init__(
        self,
        message: str = "Insufficient quota",
        quota_type: str = "unknown",
        used: Optional[int] = None,
        limit: Optional[int] = None
    ):
        details = {"quota_type": quota_type}
        if used is not None:
            details["used"] = used
        if limit is not None:
            details["limit"] = limit
        
        super().__init__(
            message=message,
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            error_code="INSUFFICIENT_QUOTA",
            details=details
        )
