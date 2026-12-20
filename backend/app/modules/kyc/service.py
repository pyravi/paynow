import base64
import hashlib
import logging
import uuid

from botocore.exceptions import BotoCoreError, ClientError
from cryptography.fernet import Fernet
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.time import utcnow
from app.modules.audit import service as audit
from app.modules.identity.models import User
from app.modules.kyc import storage
from app.modules.kyc.models import KycCase, KycEvidence
from app.modules.kyc.schemas import KycCaseOut, KycDraftIn
from app.modules.merchants.models import Merchant

CONSENT_VERSION = "kyc-consent-v1"
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
MAX_EVIDENCE_PER_CASE = 10
ALLOWED_DOCUMENT_TYPES = {"PAN_CARD", "BUSINESS_PROOF", "ADDRESS_PROOF"}
ALLOWED_CONTENT = {
    "application/pdf": (b"%PDF-", ".pdf"),
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
}
logger = logging.getLogger(__name__)


def _pan_cipher() -> Fernet:
    key = hashlib.sha256(f"kyc-pan:{get_settings().app_secret_key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def _merchant(db: Session, merchant_id: uuid.UUID) -> Merchant:
    merchant = db.get(Merchant, merchant_id)
    if merchant is None:
        raise NotFound("Merchant not found")
    return merchant


def _out(db: Session, case: KycCase) -> KycCaseOut:
    merchant = _merchant(db, case.merchant_id)
    evidence = db.scalars(
        select(KycEvidence).where(KycEvidence.case_id == case.id).order_by(KycEvidence.created_at)
    ).all()
    return KycCaseOut(
        id=case.id,
        merchant_id=merchant.id,
        merchant_code=merchant.code,
        merchant_name=merchant.legal_name,
        version=case.version,
        status=case.status,
        pan_last4=case.pan_last4,
        gstin=case.gstin,
        consent_version=case.consent_version,
        consented_at=case.consented_at,
        submitted_at=case.submitted_at,
        reviewed_at=case.reviewed_at,
        review_reason=case.review_reason,
        evidence=evidence,
    )


def get_latest(db: Session, *, merchant_id: uuid.UUID) -> KycCaseOut | None:
    _merchant(db, merchant_id)
    case = db.scalar(
        select(KycCase).where(KycCase.merchant_id == merchant_id).order_by(KycCase.version.desc()).limit(1)
    )
    return _out(db, case) if case else None


def save_draft(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    data: KycDraftIn,
    ctx: RequestContext,
) -> KycCaseOut:
    merchant = _merchant(db, merchant_id)
    if merchant.status == "CLOSED":
        raise Forbidden("This merchant account is closed")
    try:
        latest = db.scalar(
            select(KycCase)
            .where(KycCase.merchant_id == merchant_id)
            .order_by(KycCase.version.desc())
            .limit(1)
            .with_for_update()
        )
        if latest is not None and latest.status == "PENDING":
            raise Conflict("A KYC case is already pending review")
        current = latest if latest is not None and latest.status == "DRAFT" else None
        encrypted_pan = _pan_cipher().encrypt(data.pan.encode()).decode()
        if current:
            current.pan_encrypted = encrypted_pan
            current.pan_last4 = data.pan[-4:]
            current.gstin = data.gstin
            case = current
        else:
            version = latest.version + 1 if latest else 1
            case = KycCase(
                merchant_id=merchant_id,
                version=version,
                status="DRAFT",
                pan_encrypted=encrypted_pan,
                pan_last4=data.pan[-4:],
                gstin=data.gstin,
                created_by=actor.id,
            )
            db.add(case)
        db.flush()
        audit.record(
            db,
            action="kyc.draft_saved",
            entity_type="kyc_case",
            entity_id=case.id,
            actor_user_id=actor.id,
            merchant_id=merchant_id,
            after={"version": case.version, "status": case.status, "pan_last4": case.pan_last4},
            ctx=ctx,
        )
        db.commit()
        return _out(db, case)
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("A KYC draft was changed concurrently; reload and try again") from exc


def submit_case(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    case_id: uuid.UUID,
    consent_ip: str | None,
    ctx: RequestContext,
) -> KycCaseOut:
    case = db.scalar(select(KycCase).where(KycCase.id == case_id, KycCase.merchant_id == merchant_id).with_for_update())
    if case is None:
        raise NotFound("KYC case not found")
    if _merchant(db, merchant_id).status == "CLOSED":
        raise Forbidden("This merchant account is closed")
    if case.status != "DRAFT":
        raise Conflict("Only a draft KYC case can be submitted")
    types = set(db.scalars(select(KycEvidence.document_type).where(KycEvidence.case_id == case.id)).all())
    missing = {"PAN_CARD", "BUSINESS_PROOF"} - types
    if missing:
        raise Conflict("Upload a PAN card and business proof before submitting")
    case.status = "PENDING"
    case.consent_version = CONSENT_VERSION
    case.consented_at = utcnow()
    case.consent_ip = consent_ip
    case.submitted_at = utcnow()
    db.flush()
    audit.record(
        db,
        action="kyc.submitted",
        entity_type="kyc_case",
        entity_id=case.id,
        actor_user_id=actor.id,
        merchant_id=merchant_id,
        after={"version": case.version, "status": case.status, "consent_version": CONSENT_VERSION},
        ctx=ctx,
    )
    db.commit()
    return _out(db, case)


def upload_evidence(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    case_id: uuid.UUID,
    document_type: str,
    content_type: str,
    content: bytes,
    ctx: RequestContext,
) -> KycEvidence:
    case = db.scalar(select(KycCase).where(KycCase.id == case_id, KycCase.merchant_id == merchant_id).with_for_update())
    if case is None:
        raise NotFound("KYC case not found")
    if case.status != "DRAFT":
        raise Conflict("Evidence can only be uploaded to a draft KYC case")
    if document_type not in ALLOWED_DOCUMENT_TYPES:
        raise Conflict("Unsupported evidence document type")
    if not content or len(content) > MAX_EVIDENCE_BYTES:
        raise Conflict("Evidence files must be between 1 byte and 10 MB")
    evidence_count = db.scalar(select(func.count()).where(KycEvidence.case_id == case.id)) or 0
    if evidence_count >= MAX_EVIDENCE_PER_CASE:
        raise Conflict("A KYC case cannot contain more than 10 evidence files")
    signature = ALLOWED_CONTENT.get(content_type)
    if signature is None or not content.startswith(signature[0]):
        raise Conflict("Evidence must be a valid PDF, JPEG, or PNG file")

    evidence_id = uuid.uuid4()
    extension = signature[1]
    key = f"kyc/{merchant_id}/{case_id}/{evidence_id}"
    safe_filename = f"{document_type.lower()}-{evidence_id}{extension}"
    sha256 = hashlib.sha256(content).hexdigest()
    storage.put_object(key, content, content_type)
    evidence = KycEvidence(
        id=evidence_id,
        case_id=case.id,
        document_type=document_type,
        storage_key=key,
        filename=safe_filename,
        content_type=content_type,
        size_bytes=len(content),
        sha256=sha256,
        uploaded_by=actor.id,
    )
    try:
        db.add(evidence)
        db.flush()
        audit.record(
            db,
            action="kyc.evidence_uploaded",
            entity_type="kyc_case",
            entity_id=case.id,
            actor_user_id=actor.id,
            merchant_id=merchant_id,
            after={"evidence_id": str(evidence.id), "document_type": document_type, "sha256": sha256},
            ctx=ctx,
        )
        db.commit()
        return evidence
    except SQLAlchemyError:
        db.rollback()
        try:
            storage.delete_object(key)
        except (OSError, BotoCoreError, ClientError):
            logger.exception(
                "Could not remove evidence object after database failure", extra={"evidence_id": str(evidence_id)}
            )
        raise


def list_cases(db: Session, *, status: str | None, page: int, page_size: int) -> tuple[list[KycCaseOut], int]:
    stmt = select(KycCase)
    if status:
        stmt = stmt.where(KycCase.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    cases = db.scalars(
        stmt.order_by(KycCase.submitted_at.desc().nullslast(), KycCase.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [_out(db, case) for case in cases], total


def review_case(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    decision: str,
    reason: str | None,
    ctx: RequestContext,
) -> KycCaseOut:
    case = db.scalar(select(KycCase).where(KycCase.id == case_id).with_for_update())
    if case is None:
        raise NotFound("KYC case not found")
    if case.status != "PENDING":
        raise Conflict("Only pending KYC cases can be reviewed")
    before = {"status": case.status}
    case.status = decision
    case.reviewed_by = actor.id
    case.reviewed_at = utcnow()
    if reason is not None:
        case.review_reason = reason
    db.flush()
    audit.record(
        db,
        action=f"kyc.{decision.lower()}",
        entity_type="kyc_case",
        entity_id=case.id,
        actor_user_id=actor.id,
        merchant_id=case.merchant_id,
        before=before,
        after={"status": case.status},
        meta={"reason": reason},
        ctx=ctx,
    )
    db.commit()
    return _out(db, case)


def comment_case(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    comment: str,
    ctx: RequestContext,
) -> KycCaseOut:
    case = db.scalar(select(KycCase).where(KycCase.id == case_id).with_for_update())
    if case is None:
        raise NotFound("KYC case not found")
    if case.status != "PENDING":
        raise Conflict("Only pending KYC cases can receive a review comment")
    before = {"review_reason": case.review_reason}
    case.review_reason = comment
    db.flush()
    audit.record(
        db,
        action="kyc.comment_sent",
        entity_type="kyc_case",
        entity_id=case.id,
        actor_user_id=actor.id,
        merchant_id=case.merchant_id,
        before=before,
        after={"review_reason": comment},
        ctx=ctx,
    )
    db.commit()
    return _out(db, case)


def get_evidence(db: Session, *, actor: User, evidence_id: uuid.UUID, ctx: RequestContext) -> tuple[KycEvidence, bytes]:
    evidence = db.get(KycEvidence, evidence_id)
    if evidence is None:
        raise NotFound("KYC evidence not found")
    case = db.get(KycCase, evidence.case_id)
    if case is None:
        raise NotFound("KYC case not found")
    content = storage.get_object(evidence.storage_key)
    audit.record(
        db,
        action="kyc.evidence_downloaded",
        entity_type="kyc_case",
        entity_id=case.id,
        actor_user_id=actor.id,
        merchant_id=case.merchant_id,
        meta={"evidence_id": str(evidence.id), "document_type": evidence.document_type},
        ctx=ctx,
    )
    db.commit()
    return evidence, content
