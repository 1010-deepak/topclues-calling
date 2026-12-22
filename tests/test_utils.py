from datetime import datetime

import pytest

from app.utils import (
    IST,
    is_within_calling_hours,
    normalize_indian_phone,
    verify_twilio_signature,
)


def test_normalize_indian_phone_variants():
    assert normalize_indian_phone("9876543210") == "+919876543210"
    assert normalize_indian_phone("+91 98765 43210") == "+919876543210"
    assert normalize_indian_phone("09876543210") == "+919876543210"
    assert normalize_indian_phone("91-9876543210") == "+919876543210"


def test_normalize_indian_phone_invalid():
    with pytest.raises(ValueError):
        normalize_indian_phone("12345")
    with pytest.raises(ValueError):
        normalize_indian_phone("5123456789")


def test_ist_calling_hours_guard():
    # 09:29 IST -> False
    assert is_within_calling_hours(datetime(2026, 12, 19, 9, 29, tzinfo=IST)) is False
    # 09:30 IST -> True
    assert is_within_calling_hours(datetime(2026, 12, 19, 9, 30, tzinfo=IST)) is True
    # 14:15 IST -> True
    assert is_within_calling_hours(datetime(2026, 12, 19, 14, 15, tzinfo=IST)) is True
    # 20:00 IST -> False
    assert is_within_calling_hours(datetime(2026, 12, 19, 20, 0, tzinfo=IST)) is False


def test_verify_twilio_signature_empty_token_passes_through():
    assert verify_twilio_signature("https://example.com/api/call-status", {}, None, "") is True
    assert verify_twilio_signature("https://example.com/api/call-status", {}, None, "token") is False
