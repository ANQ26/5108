from typing import Optional, Generator
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import JWTError

from backend.app.core.database import get_db
from backend.app.core.security import decode_access_token
from backend.app.core.exceptions import UnauthorizedException, ForbiddenException
from backend.app.models.user import User, UserRole
from backend.app.services.auth_service import AuthService

security = HTTPBearer(auto_error=False)


def get_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> UUID:
    if credentials is None:
        raise UnauthorizedException(
            message="Authentication token is required"
        )
    
    token = credentials.credentials
    
    try:
        payload = decode_access_token(token)
        if payload is None:
            raise UnauthorizedException(
                message="Invalid or expired token"
            )
        
        user_id_str = payload.get("sub")
        if user_id_str is None:
            raise UnauthorizedException(
                message="Invalid token structure"
            )
        
        try:
            user_id = UUID(user_id_str)
        except ValueError:
            raise UnauthorizedException(
                message="Invalid user ID in token"
            )
        
        return user_id
        
    except JWTError:
        raise UnauthorizedException(
            message="Invalid token"
        )


async def get_current_user(
    user_id: UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db)
) -> User:
    auth_service = AuthService(db)
    user = auth_service.get_user_by_id(user_id)
    
    if user is None:
        raise UnauthorizedException(
            message="User not found"
        )
    
    if not user.is_active:
        raise ForbiddenException(
            message="Account is disabled"
        )
    
    return user


def require_role(allowed_roles: list):
    def role_checker(
        user: User = Depends(get_current_user)
    ) -> User:
        if user.role not in allowed_roles:
            raise ForbiddenException(
                message=f"Insufficient permissions. Required: {allowed_roles}"
            )
        return user
    return role_checker


def get_optional_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Optional[UUID]:
    if credentials is None:
        return None
    
    try:
        payload = decode_access_token(credentials.credentials)
        if payload and payload.get("sub"):
            return UUID(payload.get("sub"))
    except (JWTError, ValueError):
        pass
    
    return None
