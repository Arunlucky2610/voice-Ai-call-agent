from fastapi import HTTPException, status

from app.core.config import settings
from app.integrations.telephony.asterisk import AsteriskTelephonyProvider
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.exotel import ExotelTelephonyProvider
from app.integrations.telephony.livekit_sip import LiveKitSIPTelephonyProvider
from app.integrations.telephony.mock import MockTelephonyProvider


def get_telephony_provider(requested_mode: str | None = None) -> TelephonyProvider:
    """
    Resolve the active telephony provider safely.
    - Never places real calls unless ALLOW_LIVE_CALLS=true AND provider is configured.
    - Allows explicitly requesting 'mock' mode even when live calling is enabled.
    """
    mode = (requested_mode or settings.TELEPHONY_PROVIDER or "mock").lower().strip()

    if mode == "mock":
        return MockTelephonyProvider()

    if mode in ("asterisk", "exotel", "livekit_sip"):
        if not settings.ALLOW_LIVE_CALLS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Live calling is disabled (ALLOW_LIVE_CALLS=false). "
                    "Use Mock Call mode for testing or enable ALLOW_LIVE_CALLS=true with provider credentials."
                ),
            )
        if mode == "asterisk":
            if not settings.is_asterisk_configured:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Asterisk is selected, but ASTERISK_ARI_URL, ASTERISK_ARI_USERNAME, "
                        "ASTERISK_ARI_PASSWORD, or ASTERISK_SIP_ENDPOINT is missing."
                    ),
                )
            return AsteriskTelephonyProvider()

        if mode == "exotel":
            if not settings.is_exotel_configured:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Exotel is selected, but EXOTEL_ACCOUNT_SID, EXOTEL_API_KEY, "
                        "EXOTEL_API_TOKEN, or EXOTEL_CALLER_ID is missing."
                    ),
                )
            return ExotelTelephonyProvider()

        if not settings.is_livekit_sip_configured:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "LiveKit SIP is selected, but LIVEKIT_URL, LIVEKIT_API_KEY, "
                    "LIVEKIT_API_SECRET, or LIVEKIT_SIP_TRUNK_ID is missing."
                ),
            )
        return LiveKitSIPTelephonyProvider()

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Unsupported telephony provider '{mode}'. "
            "Supported providers: mock, asterisk, exotel, livekit_sip."
        ),
    )
