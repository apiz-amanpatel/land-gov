import re
from dataclasses import dataclass

_SECTION_RE = re.compile(
    r"(?m)^\s*(?:Section\s+\d+[A-Z]?|SECTION\s+\d+[A-Z]?|Chapter\s+[IVXLC\d]+|CHAPTER\s+[IVXLC\d]+|\d+[A-Z]?\.\s+[A-Z][^\n]{2,80})"
)


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    section_ref: str | None
    content: str


def _extract_section_ref(text: str, fallback: str | None) -> str | None:
    match = _SECTION_RE.search(text)
    if not match:
        return fallback
    header = match.group(0).strip()
    sec_num = re.match(r"^(?:Section|SECTION)\s+(\d+[A-Z]?)", header)
    if sec_num:
        return f"Section {sec_num.group(1)}"
    num_dot = re.match(r"^(\d+[A-Z]?)\.\s+", header)
    if num_dot:
        return f"Section {num_dot.group(1)}"
    return header[:100]


def chunk_text(
    text: str,
    target_words: int = 800,
    overlap_words: int = 100,
) -> list[TextChunk]:
    """Split text into ~800-word overlapping chunks while tracking statute section_ref."""
    cleaned = re.sub(r"\r\n?", "\n", text).strip()
    if not cleaned:
        return []

    words = cleaned.split()
    if not words:
        return []

    step = max(target_words - overlap_words, 1)
    chunks: list[TextChunk] = []
    current_section: str | None = None

    idx = 0
    chunk_index = 0
    while idx < len(words):
        window = " ".join(words[idx : idx + target_words])
        section_ref = _extract_section_ref(window, current_section)
        if section_ref:
            current_section = section_ref
        chunks.append(
            TextChunk(
                chunk_index=chunk_index,
                section_ref=current_section,
                content=window,
            )
        )
        chunk_index += 1
        if idx + target_words >= len(words):
            break
        idx += step

    return chunks
