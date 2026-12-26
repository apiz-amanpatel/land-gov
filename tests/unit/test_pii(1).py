from app.services.pii import mask_pii


def test_mask_pii_redacts_identifiers() -> None:
    sample = (
        "Applicant Shri Ramesh Kumar (mobile +91 9876543210, "
        "email ramesh.kumar@example.in, ID 1234 5678 9012) "
        "and Smt. Anita Devi filed a claim."
    )
    masked = mask_pii(sample)
    assert "9876543210" not in masked
    assert "ramesh.kumar@example.in" not in masked
    assert "1234 5678 9012" not in masked
    assert "Ramesh Kumar" not in masked
    assert "Anita Devi" not in masked
    assert "[PHONE_REDACTED]" in masked
    assert "[EMAIL_REDACTED]" in masked
    assert "[ID_REDACTED]" in masked
    assert "[NAME_REDACTED]" in masked
