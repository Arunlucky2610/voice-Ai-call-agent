import logging
from typing import Optional

import httpx

from app.core.config import settings
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.schemas import (
    CancelCallResult,
    OutboundCallRequest,
    OutboundCallResult,
)
from app.models.call import CallStatus

logger = logging.getLogger(__name__)


class ExotelTelephonyProvider(TelephonyProvider):
    """
    Exotel India Outbound Telephony & Connect Voice AI API adapter.

    Official India Endpoint:
      POST https://api.in.exotel.com/v1/Accounts/{AccountSid}/Calls/connect
    Authentication:
      HTTP Basic Auth (EXOTEL_API_KEY : EXOTEL_API_TOKEN)
    Required Fields:
      From        -> Destination customer mobile in E.164 (+91...)
      CallerId    -> Exotel virtual ExoPhone number
      StreamUrl   -> wss://... bidirectional WebSocket endpoint
      StreamType  -> 'bidirectional'
    Optional Fields:
      Record, StatusCallback, CustomField, TimeLimit
    """

    provider_name = "exotel"
    is_mock = False
    supports_cancel = False  # Exotel REST API does not provide a direct live-call hangup endpoint on standard plans

    def __init__(self) -> None:
        self.account_sid = settings.EXOTEL_ACCOUNT_SID
        self.api_key = settings.EXOTEL_API_KEY
        self.api_token = settings.EXOTEL_API_TOKEN
        self.subdomain = settings.EXOTEL_SUBDOMAIN or "api.in.exotel.com"
        self.caller_id = settings.EXOTEL_CALLER_ID

    @property
    def base_url(self) -> str:
        return f"https://{self.subdomain}/v1/Accounts/{self.account_sid}"

    async def initiate_outbound_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        if not settings.is_exotel_configured:
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id="",
                is_mock=False,
                status=CallStatus.FAILED.value,
                error_message=(
                    "Exotel credentials are incomplete. Configure EXOTEL_ACCOUNT_SID, "
                    "EXOTEL_API_KEY, EXOTEL_API_TOKEN, and EXOTEL_CALLER_ID."
                ),
            )

        if not request.media_stream_url or not (
            request.media_stream_url.startswith("wss://")
            or request.media_stream_url.startswith("ws://")
        ):
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id="",
                is_mock=False,
                status=CallStatus.FAILED.value,
                error_message="Exotel Connect Voice AI API requires a public wss:// StreamUrl.",
            )

        url = f"{self.base_url}/Calls/connect.json"
        form_data = {
            "From": request.destination_number,
            "CallerId": self.caller_id,
            "StreamUrl": request.media_stream_url,
            "StreamType": "bidirectional",
            "Record": "true" if request.record_call else "false",
            "StatusCallback": request.status_callback_url,
            "CustomField": request.call_id[:128],
            "TimeLimit": "1800",
        }

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(
                    url,
                    data=form_data,
                    auth=(self.api_key, self.api_token),
                )
            data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {"raw": response.text}

            if response.status_code >= 400:
                logger.error("Exotel call initiation failed (%s): %s", response.status_code, data)
                return OutboundCallResult(
                    provider_name=self.provider_name,
                    provider_call_id="",
                    is_mock=False,
                    status=CallStatus.FAILED.value,
                    raw_response=data if isinstance(data, dict) else {"raw": str(data)},
                    error_message=f"Exotel API error ({response.status_code}): {data}",
                )

            call_obj = data.get("Call", {}) if isinstance(data, dict) else {}
            call_sid = call_obj.get("Sid") or data.get("Sid") or ""
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id=call_sid,
                is_mock=False,
                status=CallStatus.INITIATING.value,
                raw_response=data if isinstance(data, dict) else {"raw": str(data)},
            )
        except Exception as exc:
            logger.exception("Exotel request exception")
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id="",
                is_mock=False,
                status=CallStatus.FAILED.value,
                error_message=f"Failed to contact Exotel API: {exc}",
            )

    async def cancel_call(self, provider_call_id: str) -> CancelCallResult:
        return CancelCallResult(
            supported=False,
            cancelled=False,
            message="Exotel outbound calls cannot be cancelled via REST once connected; the AI agent ends the call politely when instructed.",
        )

    async def get_call_details(self, provider_call_id: str) -> Optional[dict]:
        if not settings.is_exotel_configured or not provider_call_id:
            return None
        url = f"{self.base_url}/Calls/{provider_call_id}.json"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(url, auth=(self.api_key, self.api_token))
            if resp.status_code == 200:
                return resp.json()
        except Exception:
            logger.warning("Failed to fetch Exotel call details for %s", provider_call_id)
        return None

    async def check_account_connectivity(self) -> dict:
        """
        Safe read-only Exotel account verification (GET /v1/Accounts/{AccountSid}.json).
        Never places any phone call.
        """
        if not settings.is_exotel_configured:
            return {
                "connected": False,
                "status": "Missing Credentials",
                "error_message": "EXOTEL_ACCOUNT_SID, EXOTEL_API_KEY, EXOTEL_API_TOKEN, or EXOTEL_CALLER_ID is missing.",
            }
        url = f"{self.base_url}.json"
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.get(url, auth=(self.api_key, self.api_token))
            if resp.status_code == 200:
                return {
                    "connected": True,
                    "status": "Connected",
                    "error_message": None,
                }
            return {
                "connected": False,
                "status": "Failed",
                "error_message": f"Exotel API returned HTTP {resp.status_code}",
            }
        except Exception as exc:
            return {
                "connected": False,
                "status": "Failed",
                "error_message": f"Unable to reach Exotel API: {exc}",
            }
