import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberType

from app.core.config import settings


def normalize_phone_number(raw_number: str, default_region: str | None = None) -> str:
    """
    Parse, validate, and normalize a phone number to E.164 format (e.g., +919876543210).
    Raises ValueError if invalid.
    """
    cleaned = (raw_number or "").strip()
    if not cleaned:
        raise ValueError("Mobile number is required.")

    region = default_region or settings.DEFAULT_COUNTRY_CODE or "IN"

    try:
        parsed = phonenumbers.parse(cleaned, region)
    except NumberParseException as exc:
        raise ValueError(f"Invalid mobile number format: {exc}") from exc

    if not phonenumbers.is_possible_number(parsed) or not phonenumbers.is_valid_number(parsed):
        raise ValueError("Please enter a valid mobile number (e.g., +919876543210 or 10-digit Indian mobile).")

    # For Indian numbers, enforce mobile or fixed-line-or-mobile validation
    num_type = phonenumbers.number_type(parsed)
    if parsed.country_code == 91 and num_type not in (
        PhoneNumberType.MOBILE,
        PhoneNumberType.FIXED_LINE_OR_MOBILE,
    ):
        raise ValueError("Please enter a valid Indian mobile number.")

    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def mask_phone_number(phone: str) -> str:
    """Mask all but country code prefix and last 4 digits (e.g., +91 ••••••3210)."""
    if not phone:
        return ""
    if len(phone) <= 4:
        return "•" * len(phone)
    last4 = phone[-4:]
    if phone.startswith("+91") and len(phone) >= 7:
        return f"+91 {'•' * (len(phone) - 7)}{last4}"
    if phone.startswith("+") and len(phone) > 6:
        return f"{phone[:3]} {'•' * (len(phone) - 7)}{last4}"
    return f"{'•' * (len(phone) - 4)}{last4}"
