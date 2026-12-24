"""Pydantic schemas for user profile endpoints."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class UserUpdateRequest(BaseModel):
    """Fields an authenticated user may update on their profile."""

    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 non-space characters.")
        return cleaned
