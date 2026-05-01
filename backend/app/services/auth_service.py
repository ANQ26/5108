import logging
from datetime import datetime, timedelta
from typing import Optional, Optional, Dict, Any
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.core.security import (
    get_password_hash,
    verify_password,
    create_access_token,
    ACCESS_TOKEN_EXPIRE_MINUTES
)
from backend.app.core.exceptions import (
    ConflictException,
    UnauthorizedException,
    NotFoundException,
    ValidationException
)
from backend.app.models.user import User, UserRole
from backend.app.schemas.auth import (
    UserCreate, UserLogin, UserUpdate, UserResponse,
    LoginResponse, RegisterResponse, Token
)

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, db: Session):
        self.db = db
    
    def register(self, user_data: UserCreate) -> RegisterResponse:
        existing_email = self.db.query(User).filter(
            User.email == user_data.email
        ).first()
        
        if existing_email:
            raise ConflictException(
                message="Email already registered",
                conflict_type="duplicate_email"
            )
        
        existing_username = self.db.query(User).filter(
            User.username == user_data.username
        ).first()
        
        if existing_username:
            raise ConflictException(
                message="Username already taken",
                conflict_type="duplicate_username"
            )
        
        hashed_password = get_password_hash(user_data.password)
        
        user = User(
            email=user_data.email,
            username=user_data.username,
            hashed_password=hashed_password,
            first_name=user_data.first_name,
            last_name=user_data.last_name,
            role=UserRole.USER.value,
            is_active=True,
            is_verified=False
        )
        
        try:
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
        except IntegrityError as e:
            self.db.rollback()
            logger.error(f"Registration error: {e}")
            raise ConflictException(message="Registration failed")
        
        return RegisterResponse(
            message="User registered successfully",
            user=UserResponse.model_validate(user),
            requires_verification=True
        )
    
    def login(self, login_data: UserLogin) -> LoginResponse:
        user = self.db.query(User).filter(
            User.email == login_data.email
        ).first()
        
        if not user:
            raise UnauthorizedException(
                message="Invalid email or password"
            )
        
        if not verify_password(login_data.password, user.hashed_password):
            raise UnauthorizedException(
                message="Invalid email or password"
            )
        
        if not user.is_active:
            raise ForbiddenException(
                message="Account is disabled. Please contact support."
            )
        
        user.last_login_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(user)
        
        access_token = create_access_token(
            subject=str(user.id),
            expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
            additional_claims={
                "email": user.email,
                "role": user.role
            }
        )
        
        return LoginResponse(
            access_token=access_token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=UserResponse.model_validate(user)
        )
    
    def get_user_by_id(self, user_id: UUID) -> Optional[User]:
        return self.db.query(User).filter(User.id == user_id).first()
    
    def get_user_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()
    
    def update_user(self, user_id: UUID, update_data: UserUpdate) -> UserResponse:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            raise NotFoundException(
                message="User not found",
                resource_type="user",
                resource_id=str(user_id)
            )
        
        update_dict = update_data.model_dump(exclude_unset=True)
        
        if "username" in update_dict:
            existing_user = self.db.query(User).filter(
                User.username == update_dict["username"],
                User.id != user_id
            ).first()
            if existing_user:
                raise ConflictException(
                    message="Username already taken",
                    conflict_type="duplicate_username"
                )
        
        for key, value in update_dict.items():
            setattr(user, key, value)
        
        self.db.commit()
        self.db.refresh(user)
        
        return UserResponse.model_validate(user)
    
    def change_password(
        self,
        user_id: UUID,
        current_password: str,
        new_password: str
    ) -> bool:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            raise NotFoundException(
                message="User not found",
                resource_type="user",
                resource_id=str(user_id)
            )
        
        if not verify_password(current_password, user.hashed_password):
            raise ValidationException(
                message="Current password is incorrect"
            )
        
        user.hashed_password = get_password_hash(new_password)
        self.db.commit()
        
        return True
    
    def verify_user(self, user_id: UUID) -> bool:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            return False
        
        user.is_verified = True
        self.db.commit()
        
        return True
    
    def deactivate_user(self, user_id: UUID) -> bool:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            return False
        
        user.is_active = False
        self.db.commit()
        
        return True
    
    def check_quota(self, user_id: UUID) -> Dict[str, Any]:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            raise NotFoundException(
                message="User not found",
                resource_type="user",
                resource_id=str(user_id)
            )
        
        return {
            "quota_used": user.quota_used,
            "quota_limit": user.quota_limit,
            "quota_remaining": user.quota_limit - user.quota_used,
            "has_quota": user.quota_used < user.quota_limit,
            "tasks_count": user.tasks_count,
            "total_duration_seconds": user.total_duration_seconds
        }
    
    def consume_quota(self, user_id: UUID, duration_seconds: int = 1) -> bool:
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            return False
        
        if user.quota_used >= user.quota_limit:
            return False
        
        user.quota_used += 1
        user.tasks_count += 1
        user.total_duration_seconds += duration_seconds
        
        self.db.commit()
        
        return True


from backend.app.core.exceptions import ForbiddenException
