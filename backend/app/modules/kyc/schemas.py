import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator

Pan = Annotated[str, StringConstraints(pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$")]
Gstin = Annotated[str, StringConstraints(pattern=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")]
KycStatus = Literal["DRAFT", "PENDING", "APPROVED", "REJECTED"]
DocumentType = Literal["PAN_CARD", "BUSINESS_PROOF", "ADDRESS_PROOF"]


class KycDraftIn(BaseModel):
    pan: Pan
    gstin: Gstin | None = None

    @field_validator("pan", "gstin", mode="before")
    @classmethod
    def normalize_identifiers(cls, value: str | None) -> str | None:
        return value.strip().upper() if isinstance(value, str) else value


class KycSubmitIn(BaseModel):
    consent: Literal[True]


class KycReviewIn(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)] | None = None

    @field_validator("reason")
    @classmethod
    def require_rejection_reason(cls, value: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("decision") == "REJECTED" and not value:
            raise ValueError("A reason is required when rejecting a KYC case")
        return value


class KycCommentIn(BaseModel):
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class KycEvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_type: DocumentType
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    created_at: datetime


class KycCaseOut(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_code: str
    merchant_name: str
    version: int
    status: KycStatus
    pan_last4: str
    gstin: str | None
    consent_version: str | None
    consented_at: datetime | None
    submitted_at: datetime | None
    reviewed_at: datetime | None
    review_reason: str | None
    evidence: list[KycEvidenceOut] = Field(default_factory=list)


class KycCasePage(BaseModel):
    items: list[KycCaseOut]
    total: int
    page: int
    page_size: int
