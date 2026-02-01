from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import field_validator
from sqlalchemy import Column
from sqlalchemy import DateTime as SQLDateTime
from sqlalchemy import text
from sqlmodel import Field, SQLModel

from api.common.util.timezone import convert_to_timezone, get_available_timezones, get_utc_now


class UserStatus(str, Enum):
    """User status enum"""

    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING = "pending"


class RegisterMethod(str, Enum):
    """Register method enum"""

    EMAIL = "email"
    GOOGLE = "google"


class UserBase(SQLModel):
    """Base user model with common fields"""

    email: str = Field(unique=True, index=True)
    status: UserStatus = Field(default=UserStatus.ACTIVE)
    register_method: RegisterMethod = Field(default=RegisterMethod.EMAIL)
    created_at: datetime = Field(default_factory=get_utc_now, sa_column=Column(SQLDateTime(timezone=True)))
    updated_at: datetime = Field(default_factory=get_utc_now, sa_column=Column(SQLDateTime(timezone=True)))

    # Validators
    @field_validator("created_at", "updated_at")
    def validate_timestamps(cls, v: datetime) -> datetime:
        """Validate that timestamps are timezone-aware"""
        if v.tzinfo is None:
            raise ValueError("Timestamps must be timezone-aware")
        return v

    # Utility methods
    def to_timezone(self, tz_name: str = "UTC") -> "UserBase":
        """Convert all datetime fields to the specified timezone"""
        data = self.dict()
        for field_name, field_value in data.items():
            if isinstance(field_value, datetime):
                data[field_name] = convert_to_timezone(field_value, tz_name)
        return self.__class__(**data)

    def local_created_at(self, tz_name: Optional[str] = None) -> datetime:
        """Get created_at in local timezone or specified timezone"""
        if tz_name:
            return convert_to_timezone(self.created_at, tz_name)
        return self.created_at.astimezone()

    def local_updated_at(self, tz_name: Optional[str] = None) -> datetime:
        """Get updated_at in local timezone or specified timezone"""
        if tz_name:
            return convert_to_timezone(self.updated_at, tz_name)
        return self.updated_at.astimezone()


class User(UserBase, table=True):
    """Database user model"""

    __tablename__ = "users"  # type: ignore

    id: Optional[int] = Field(default=None, primary_key=True)
    last_login: Optional[datetime] = Field(default=None, sa_column=Column(SQLDateTime(timezone=True)))
    created_at: datetime = Field(
        default_factory=get_utc_now,
        sa_column=Column(SQLDateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=get_utc_now,
        sa_column=Column(
            SQLDateTime(timezone=True),
            server_default=text("CURRENT_TIMESTAMP"),
            server_onupdate=text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    )

    @classmethod
    def get_available_timezones(cls) -> list[str]:
        """Get a list of all available timezones"""
        return get_available_timezones()


class CreateUserModel(SQLModel):
    """Model for user creation/signup"""

    email: str


class UpdateUserModel(SQLModel):
    """Model for updating user data"""

    email: Optional[str] = None
    status: Optional[UserStatus] = None
    updated_at: datetime = Field(default_factory=get_utc_now, sa_column=Column(SQLDateTime(timezone=True)))


class UserReadModel(UserBase):
    """Model for reading user data (API response)"""

    id: int
    last_login: Optional[datetime] = None


class UserInDBModel(UserBase):
    """User model with hashed password for internal use"""

    id: int
    hashed_password: str
    last_login: Optional[datetime] = None


# Authentication Request/Response Models
class LoginRequestModel(SQLModel):
    """Model for login request"""

    email: str
    password: str


class LoginResponseModel(SQLModel):
    """Model for login response"""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    email: str
    expires_in: int  # seconds until expiration


class SignupRequestModel(SQLModel):
    """Model for user signup request"""

    email: str
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=100)
    full_name: Optional[str] = Field(None, max_length=100)


class SignupResponseModel(SQLModel):
    """Model for signup response"""

    message: str
    user_id: int
    username: str
    email: str
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: str = "bearer"


class LogoutResponseModel(SQLModel):
    """Model for logout response"""

    message: str


# Token Models
class TokenModel(SQLModel):
    """Model for JWT token response"""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until expiration


class TokenDataModel(SQLModel):
    """Model for JWT token payload data"""

    user_id: int
    username: str
    email: str
    expires_at: datetime
    token_type: str = "access"  # access or refresh

    @field_validator("expires_at")
    def validate_expires_at(cls, v: datetime) -> datetime:
        """Validate that expires_at is timezone-aware"""
        if v.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")
        return v


class RefreshTokenModel(SQLModel):
    """Model for refresh token request"""

    refresh_token: str


class RefreshTokenResponseModel(SQLModel):
    """Model for refresh token response"""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenValidationModel(SQLModel):
    """Model for token validation response"""

    valid: bool
    user_id: Optional[int] = None
    username: Optional[str] = None
    email: Optional[str] = None
    expires_at: Optional[datetime] = None
    error_message: Optional[str] = None

    @field_validator("expires_at")
    def validate_expires_at(cls, v: Optional[datetime]) -> Optional[datetime]:
        """Validate that expires_at is timezone-aware if provided"""
        if v is not None and v.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")
        return v


# Password Reset Models
class PasswordResetRequestModel(SQLModel):
    """Model for password reset request"""

    email: str


class PasswordResetConfirmModel(SQLModel):
    """Model for password reset confirmation"""

    token: str
    new_password: str = Field(min_length=8, max_length=100)


class ChangePasswordRequestModel(SQLModel):
    """Model for password change request"""

    current_password: str
    new_password: str = Field(min_length=8, max_length=100)
