import uuid

from pydantic import BaseModel, Field


class PermissionOut(BaseModel):
    code: str
    description: str


class RoleOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    user_type: str
    permission_codes: list[str]
    editable: bool


class RolePermissionsIn(BaseModel):
    permission_codes: list[str] = Field(max_length=100)


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    role_codes: list[str]


class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int


class UserRolesIn(BaseModel):
    role_codes: list[str] = Field(min_length=1, max_length=20)
