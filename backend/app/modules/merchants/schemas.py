import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

Mobile = Annotated[str, StringConstraints(pattern=r"^[6-9]\d{9}$")]
Pincode = Annotated[str, StringConstraints(pattern=r"^\d{6}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
MerchantStatus = Literal["PENDING", "ACTIVE", "SUSPENDED", "CLOSED"]


class ProfileIn(BaseModel):
    contact_person: Name | None = None
    address_line1: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    state: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    pincode: Pincode | None = None


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)


class OwnerIn(BaseModel):
    full_name: Name
    email: EmailStr
    mobile: Mobile
    # Optional for legacy payloads; merchant owners authenticate through mobile OTP.
    password: str | None = Field(default=None, min_length=12, max_length=128)


class MerchantCreate(BaseModel):
    legal_name: Name
    trade_name: Name | None = None
    email: EmailStr
    mobile: Mobile
    profile: ProfileIn | None = None
    owner: OwnerIn


class MerchantUpdate(BaseModel):
    legal_name: Name | None = None
    trade_name: Name | None = None
    email: EmailStr | None = None
    mobile: Mobile | None = None
    profile: ProfileIn | None = None


class StatusChange(BaseModel):
    status: MerchantStatus
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class MerchantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    legal_name: str
    trade_name: str | None
    email: str
    mobile: str
    status: MerchantStatus
    status_reason: str | None
    created_at: datetime
    updated_at: datetime
    profile: ProfileOut | None


class MerchantPage(BaseModel):
    items: list[MerchantOut]
    total: int
    page: int
    page_size: int


class MerchantStats(BaseModel):
    total: int
    by_status: dict[str, int]
