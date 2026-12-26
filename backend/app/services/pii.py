"""Regex-based PII masking for uploaded text before chunking and indexing.

IMPORTANT LIMITATION:
Regex patterns cannot catch every personal name, address, or contextual
identifier in free-form legal and administrative documents. All user uploads
still require human review before being marked public.
"""

import re

# 12-digit Aadhaar-like numbers (with optional spaces or hyphens in 4-4-4 format)
_AADHAAR_RE = re.compile(r"(?<!\d)(?:\d{4}[\s-]?\d{4}[\s-]?\d{4})(?!\d)")

# Indian mobile numbers: optional +91 / 91 / 0 prefix followed by 10 digits starting with 6-9
_MOBILE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{9}(?!\d)")

# Standard email addresses
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Personal names following Indian honorifics Shri / Smt / Kumari
_HONORIFIC_NAME_RE = re.compile(
    r"\b(Shri|Smt\.?|Kumari)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})"
)


def mask_pii(text: str) -> str:
    """Mask Aadhaar-like numbers, Indian mobile numbers, emails, and honorific names."""
    masked = _EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    masked = _AADHAAR_RE.sub("[ID_REDACTED]", masked)
    masked = _MOBILE_RE.sub("[PHONE_REDACTED]", masked)
    masked = _HONORIFIC_NAME_RE.sub(r"\1 [NAME_REDACTED]", masked)
    return masked
