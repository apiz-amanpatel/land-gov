from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.document import Dataset
from app.models.user import User
from app.schemas.document import DatasetOut
from app.services.storage import compute_sha256, save_bytes

router = APIRouter(prefix="/datasets", tags=["datasets"])

UPLOAD_ROLES = ("RESEARCHER", "GOVT_OFFICIAL", "INSTITUTE")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

_ALLOWED_BINARY_MAGICS = (
    b"PK\x03\x04",
    b"II*\x00",
    b"MM\x00*",
    b"PAR1",
)


def _is_allowed_dataset_content(raw: bytes) -> bool:
    if any(raw.startswith(magic) for magic in _ALLOWED_BINARY_MAGICS):
        return True
    if b"\x00" in raw[:4096]:
        return False
    try:
        raw[:4096].decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


@router.get("", response_model=list[DatasetOut])
async def list_datasets(
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Dataset]:
    res = await db.execute(select(Dataset).order_by(Dataset.created_at.desc()))
    return list(res.scalars().all())


@router.post("", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    name: str = Form(..., min_length=1, max_length=300),
    source: str = Form(..., min_length=1, max_length=255),
    format: str = Form(..., min_length=1, max_length=30),
    parent_dataset_id: UUID | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(*UPLOAD_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> Dataset:
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded file is empty",
        )
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds 10 MB upload limit",
        )
    if not _is_allowed_dataset_content(raw):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported dataset file content",
        )

    digest = compute_sha256(raw)
    existing = await db.execute(select(Dataset).where(Dataset.sha256 == digest))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Dataset with SHA-256 {digest} already exists",
        )

    object_key = save_bytes(raw, original_filename=file.filename, prefix="datasets")

    ds = Dataset(
        name=name.strip(),
        source=source.strip(),
        format=format.strip(),
        object_key=object_key,
        sha256=digest,
        parent_dataset_id=parent_dataset_id,
        uploaded_by=current_user.user_id,
    )
    db.add(ds)
    await db.flush()

    await log_audit(
        db,
        action="DATASET_UPLOAD",
        user_id=current_user.user_id,
        entity="datasets",
        entity_id=str(ds.dataset_id),
        details={"name": ds.name, "sha256": digest},
    )
    await db.commit()
    await db.refresh(ds)
    return ds
