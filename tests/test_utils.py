import hashlib
import hmac
from datetime import datetime

import pytest

from app.utils import (
    IST,
    is_within_calling_hours,
    normalize_indian_phone,
    verify_elevenlabs_signature,
    verify_meta_signature,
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


def test_verify_meta_signature():
    secret = "test_secret"
    body = b'{"hello":"world"}'
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_meta_signature(body, sig, secret) is True
    assert verify_meta_signature(body, "sha256=bad", secret) is False
    assert verify_meta_signature(body, None, "") is True


def test_verify_elevenlabs_signature():
    secret = "el_secret"
    body = b'{"type":"post_call_transcription"}'
    ts = "1700000000"
    digest = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    header = f"t={ts},v0={digest}"
    assert verify_elevenlabs_signature(body, header, secret) is True
    assert verify_elevenlabs_signature(body, "t=1700000000,v0=bad", secret) is False
