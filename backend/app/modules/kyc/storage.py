import logging
import os
import tempfile
from pathlib import Path
from typing import Any

import boto3

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def put_object(key: str, content: bytes, content_type: str) -> None:
    settings = get_settings()
    if settings.evidence_storage_backend == "s3":
        _s3().put_object(
            Bucket=settings.evidence_s3_bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
        return

    root = Path(settings.evidence_storage_dir).resolve()
    target = (root / key).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Invalid evidence storage key")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
        os.replace(temporary, target)
    except OSError:
        Path(temporary).unlink(missing_ok=True)
        raise


def get_object(key: str) -> bytes:
    settings = get_settings()
    if settings.evidence_storage_backend == "s3":
        response = _s3().get_object(Bucket=settings.evidence_s3_bucket, Key=key)
        return bytes(response["Body"].read())

    root = Path(settings.evidence_storage_dir).resolve()
    target = (root / key).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Invalid evidence storage key")
    return target.read_bytes()


def delete_object(key: str) -> None:
    settings = get_settings()
    if settings.evidence_storage_backend == "s3":
        _s3().delete_object(Bucket=settings.evidence_s3_bucket, Key=key)
        return

    root = Path(settings.evidence_storage_dir).resolve()
    target = (root / key).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Invalid evidence storage key")
    target.unlink(missing_ok=True)


def _s3() -> Any:
    settings = get_settings()
    if not settings.evidence_s3_bucket:
        raise ValueError("EVIDENCE_S3_BUCKET must be configured for S3 evidence storage")
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=settings.evidence_s3_endpoint_url or None,
    )
