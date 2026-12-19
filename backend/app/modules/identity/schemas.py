import uuid

from pydantic import BaseModel, EmailStr, Field


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    user_type: str
    roles: list[str]
    permissions: list[str]
    merchant_id: uuid.UUID | None
