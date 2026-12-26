"""Ingest an official legal statute PDF into documents and document_chunks.

Usage inside container:
    python -m app.scripts.ingest_corpus corpus/rfctlarr.pdf
"""

import argparse
from pathlib import Path

from pypdf import PdfReader

from app.core.database import SyncSessionLocal
from app.models.document import Document, DocumentChunk
from app.services.chunking import chunk_text
from app.services.embeddings import embed_texts
from app.services.pii import mask_pii


def ingest_pdf(
    pdf_path: Path,
    title: str = "RFCTLARR Act, 2013",
    doc_type: str = "LEGAL_ACT",
    is_public: bool = True,
) -> int:
    if not pdf_path.exists():
        raise FileNotFoundError(f"Corpus PDF not found: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    full_text = "\n".join((page.extract_text() or "") for page in reader.pages)
    if not full_text.strip():
        raise ValueError(f"No extractable text found in {pdf_path}")

    masked = mask_pii(full_text)
    chunks = chunk_text(masked, target_words=800, overlap_words=100)
    vectors, model_name = embed_texts([c.content for c in chunks])

    with SyncSessionLocal() as db:
        doc = Document(
            title=title,
            doc_type=doc_type,
            object_key=str(pdf_path),
            is_public=is_public,
            doc_metadata={"source_file": pdf_path.name, "embedding_model": model_name},
        )
        db.add(doc)
        db.flush()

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
        db.commit()

    return len(chunks)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a legal PDF into the RAG corpus.")
    parser.add_argument("pdf_path", type=Path, help="Path to official PDF file")
    parser.add_argument("--title", default="RFCTLARR Act, 2013", help="Document title")
    parser.add_argument("--doc-type", default="LEGAL_ACT", help="Document type")
    parser.add_argument("--private", action="store_true", help="Mark document non-public")
    args = parser.parse_args()

    count = ingest_pdf(
        pdf_path=args.pdf_path,
        title=args.title,
        doc_type=args.doc_type,
        is_public=not args.private,
    )
    print(f"Ingested {count} chunks from {args.pdf_path}")


if __name__ == "__main__":
    main()
