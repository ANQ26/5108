import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, status, Request
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.exceptions import (
    ConflictException,
    UnauthorizedException,
    ValidationException
)
from backend.app.api.deps import get_current_user
from backend.app.models.user import User
from backend.app.schemas.auth import (
    UserCreate, UserLogin, UserUpdate, UserResponse,
    LoginResponse, RegisterResponse, PasswordChange
)
from backend.app.schemas.common import ApiResponse
from backend.app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["authentication"])

logger = logging.getLogger(__name__)


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED
)
async def register(
    user_data: UserCreate,
    db: Session = Depends(get_db)
) -> Any:
    auth_service = AuthService(db)
    
    try:
        result = auth_service.register(user_data)
        logger.info(f"User registered: {user_data.email}")
        return result
    except ConflictException as e:
        raise e
    except Exception as e:
        logger.error(f"Registration error: {e}")
        raise ConflictException(message="Registration failed")


@router.post(
    "/login",
    response_model=LoginResponse
)
async def login(
    login_data: UserLogin,
    request: Request,
    db: Session = Depends(get_db)
) -> Any:
    auth_service = AuthService(db)
    
    try:
        result = auth_service.login(login_data)
        logger.info(f"User logged in: {login_data.email}")
        return result
    except UnauthorizedException as e:
        raise e
    except Exception as e:
        logger.error(f"Login error: {e}")
        raise UnauthorizedException(message="Login failed")


@router.get(
    "/me",
    response_model=ApiResponse[UserResponse]
)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
) -> Any:
    return ApiResponse(
        success=True,
        data=UserResponse.model_validate(current_user),
        message="User profile retrieved"
    )


@router.put(
    "/me",
    response_model=ApiResponse[UserResponse]
)
async def update_current_user(
    update_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    auth_service = AuthService(db)
    
    try:
        updated_user = auth_service.update_user(current_user.id, update_data)
        logger.info(f"User profile updated: {current_user.email}")
        
        return ApiResponse(
            success=True,
            data=updated_user,
            message="Profile updated successfully"
        )
    except ConflictException as e:
        raise e
    except Exception as e:
        logger.error(f"Update profile error: {e}")
        raise ValidationException(message="Failed to update profile")


@router.post(
    "/change-password",
    response_model=ApiResponse[Dict]
)
async def change_password(
    password_data: PasswordChange,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    auth_service = AuthService(db)
    
    try:
        success = auth_service.change_password(
            current_user.id,
            password_data.current_password,
            password_data.new_password
        )
        
        if success:
            logger.info(f"Password changed for user: {current_user.email}")
            return ApiResponse(
                success=True,
                data={},
                message="Password changed successfully"
            )
    except ValidationException as e:
        raise e
    except Exception as e:
        logger.error(f"Change password error: {e}")
        raise ValidationException(message="Failed to change password")


@router.post(
    "/logout",
    response_model=ApiResponse[Dict]
)
async def logout(
    current_user: User = Depends(get_current_user)
) -> Any:
    logger.info(f"User logged out: {current_user.email}")
    
    return ApiResponse(
        success=True,
        data={},
        message="Logged out successfully"
    )
