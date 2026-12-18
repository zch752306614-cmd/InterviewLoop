"""User request/response DTOs, analogous to Java DTO + Bean Validation."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Role = Literal["candidate", "interviewer", "admin"]


class UserCreate(BaseModel):
    """Registration payload; admin is intentionally not self-assignable."""

    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(default="", max_length=64)
    role: Literal["candidate", "interviewer"] = Field(default="candidate")


class UserUpdate(BaseModel):
    """Editable profile fields."""

    full_name: str = Field(default="", max_length=64)


class UserRead(BaseModel):
    """User view returned by the API, never exposing password_hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str
    role: Role
    status: Literal["active", "disabled"]
    created_at: datetime
