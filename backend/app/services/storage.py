import hashlib
import io
import os
from pathlib import Path
from uuid import uuid4

from app.core.config import settings


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_ext(filename: str | None) -> str:
    if not filename:
        return ".bin"
    ext = Path(filename).suffix.lower()
    if ext and len(ext) <= 10 and ext[1:].isalnum():
        return ext
    return ".bin"


def save_bytes(data: bytes, original_filename: str | None = None, prefix: str = "uploads") -> str:
    """Store bytes on local volume (default) or S3-compatible backend.

    Always uses a server-generated object key to prevent path traversal.
    """
    ext = _safe_ext(original_filename)
    object_key = f"{prefix}/{uuid4().hex}{ext}"

    if settings.storage_backend.lower() == "s3":
        from minio import Minio

        endpoint = settings.s3_endpoint.replace("https://", "").replace("http://", "")
        secure = settings.s3_endpoint.startswith("https://")
        client = Minio(
            endpoint,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            secure=secure,
        )
        if not client.bucket_exists(settings.s3_bucket):
            client.make_bucket(settings.s3_bucket)
        client.put_object(
            settings.s3_bucket,
            object_key,
            io.BytesIO(data),
            length=len(data),
        )
        return object_key

    root = Path(settings.upload_dir).resolve()
    target = (root / object_key).resolve()
    if root not in target.parents:
        raise ValueError("Invalid storage path")
    os.makedirs(target.parent, exist_ok=True)
    target.write_bytes(data)
    return object_key
