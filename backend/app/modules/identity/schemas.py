import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

Mobile = Annotated[str, StringConstraints(pattern=r"^[6-9]\d{9}$")]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=32)]


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    captcha_token: str | None = Field(default=None, max_length=4096)


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    user_type: str
    roles: list[str]
    permissions: list[str]
    merchant_id: uuid.UUID | None


class LoginResult(BaseModel):
    status: Literal["ok"] = "ok"
    user: MeOut


class OtpRequestIn(BaseModel):
    mobile: Mobile
    captcha_token: str | None = Field(default=None, max_length=4096)


class OtpIssuedOut(BaseModel):
    challenge_id: uuid.UUID
    expires_in: int
    resend_after: int
    dev_otp: str | None = None  # only when OTP_DEV_ECHO is on (never in production)


class OtpVerifyIn(BaseModel):
    challenge_id: uuid.UUID
    code: Code


class CaptchaConfig(BaseModel):
    provider: str
    site_key: str


class PublicConfig(BaseModel):
    otp_login_enabled: bool
    otp_dev_echo: bool
    captcha: CaptchaConfig
