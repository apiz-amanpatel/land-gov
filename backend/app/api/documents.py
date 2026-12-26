from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.document import Document, DocumentChunk
from app.models.user import User
from app.schemas.document import DocType, DocumentOut
from app.services.chunking import chunk_text
from app.services.embeddings import embed_texts
from app.services.pii import mask_pii
from app.services.storage import save_bytes

router = APIRouter(prefix="/documents", tags=["documents"])

UPLOAD_ROLES = ("RESEARCHER", "GOVT_OFFICIAL", "INSTITUTE")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _is_allowed_document_content(raw: bytes) -> tuple[bool, bool]:
    """Return (is_valid, is_pdf) by inspecting file bytes rather than extension alone."""
    if raw.startswith(b"%PDF-"):
        return True, True
    if b"\x00" in raw[:4096]:
        return False, False
    try:
        raw[:4096].decode("utf-8")
        return True, False
    except UnicodeDecodeError:
        return False, False


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Document]:
    stmt = select(Document).order_by(Document.created_at.desc())
    if current_user.role == "PUBLIC":
        stmt = stmt.where(Document.is_public.is_(True))
    res = await db.execute(stmt)
    return list(res.scalars().all())


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    title: str = Form(..., min_length=1, max_length=500),
    doc_type: DocType = Form(...),
    is_public: bool = Form(default=False),
    source_url: str | None = Form(default=None),
    publication_date: date | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(*UPLOAD_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> Document:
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

    is_valid, is_pdf = _is_allowed_document_content(raw)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF or UTF-8 text documents are permitted",
        )

    object_key = save_bytes(raw, original_filename=file.filename, prefix="documents")

    extracted_text = ""
    if is_pdf:
        import io
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
        extracted_text = "\n".join((p.extract_text() or "") for p in reader.pages)
    else:
        extracted_text = raw.decode("utf-8", errors="ignore")

    masked_text = mask_pii(extracted_text) if extracted_text.strip() else ""
    chunks = chunk_text(masked_text) if masked_text else []

    doc = Document(
        title=title.strip(),
        doc_type=doc_type,
        source_url=source_url,
        object_key=object_key,
        publication_date=publication_date,
        is_public=is_public,
        doc_metadata={"filename": file.filename or "upload", "pii_masked": True},
        uploaded_by=current_user.user_id,
    )
    db.add(doc)
    await db.flush()

    if chunks:
        vectors, model_name = embed_texts([c.content for c in chunks])
        for c, vec in zip(chunks, vectors):
            db.add(
                DocumentChunk(
                    doc_id=doc.doc_id,
                    chunk_index=c.chunk_index,
                    section_ref=c.section_ref,
                    content=c.content,
                    embedding=vec,
                    embedding_model=model_name,
                )
            )

    await log_audit(
        db,
        action="DOCUMENT_UPLOAD",
        user_id=current_user.user_id,
        entity="documents",
        entity_id=str(doc.doc_id),
        details={"title": doc.title, "chunks": len(chunks)},
    )
    await db.commit()
    await db.refresh(doc)
    return doc
