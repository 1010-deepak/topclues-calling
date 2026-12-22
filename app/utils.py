import base64
import hashlib
import hmac
import re
from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    IST = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def now_ist() -> datetime:
    """Return the current timezone-aware datetime in IST."""
    return datetime.now(IST)


def is_within_calling_hours(
    current_dt: datetime | None = None,
    start_hour: int = 9,
    start_minute: int = 30,
    end_hour: int = 20,
    end_minute: int = 0,
) -> bool:
    """Check whether the given (or current) IST time is within allowed calling hours."""
    dt = current_dt.astimezone(IST) if current_dt else now_ist()
    current_t = dt.time()
    start_t = time(start_hour, start_minute)
    end_t = time(end_hour, end_minute)
    return start_t <= current_t < end_t


def normalize_indian_phone(raw_phone: str) -> str:
    """Normalize an Indian phone number to E.164 format (+91XXXXXXXXXX).

    Raises ValueError if the input cannot be normalized to a 10-digit Indian mobile number.
    """
    if not raw_phone:
        raise ValueError("Phone number is empty")

    digits = re.sub(r"\D", "", raw_phone)

    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    elif len(digits) == 13 and digits.startswith("091"):
        digits = digits[3:]

    if len(digits) != 10 or digits[0] not in {"6", "7", "8", "9"}:
        raise ValueError(f"Invalid Indian mobile number: {raw_phone!r}")

    return f"+91{digits}"


def verify_twilio_signature(
    url: str,
    params: dict[str, Any],
    signature_header: str | None,
    auth_token: str,
) -> bool:
    """Verify Twilio X-Twilio-Signature (HMAC-SHA1 over URL + sorted form params)."""
    if not auth_token:
        return True
    if not signature_header:
        return False
    data = url
    for key in sorted(params):
        value = params[key]
        if isinstance(value, list):
            for item in value:
                data += f"{key}{item}"
        else:
            data += f"{key}{value}"
    digest = hmac.new(auth_token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(expected, signature_header)
