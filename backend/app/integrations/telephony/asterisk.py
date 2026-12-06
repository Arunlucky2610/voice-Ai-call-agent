import logging
from typing import Any, Dict, Optional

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


class AsteriskTelephonyProvider(TelephonyProvider):
    """
    Asterisk Open-Source Telephony Provider using ARI (Asterisk REST Interface).

    Official ARI Endpoints:
      - Health check (read-only): GET {ASTERISK_ARI_URL}/asterisk/info
      - Originate outbound call:  POST {ASTERISK_ARI_URL}/channels
      - Hang up / cancel call:    DELETE {ASTERISK_ARI_URL}/channels/{channelId}
      - External Media RTP audio: POST {ASTERISK_ARI_URL}/channels/externalMedia

    Audio Integration Architecture:
      Asterisk connects to LiveKit + Lyzr Voice Agent either via:
        1) PJSIP Outbound SIP Trunk directly to LiveKit SIP (recommended for low latency), or
        2) ARI `externalMedia` RTP (slin16) bridged to LiveKit WebRTC / media server.
      Lyzr's `/v3/inference/chat/` is text-only and is never used as a raw audio stream.
    """

    provider_name = "asterisk"
    is_mock = False
    supports_cancel = True

    def __init__(self) -> None:
        self.ari_url = (settings.ASTERISK_ARI_URL or "").strip().rstrip("/")
        self.username = (settings.ASTERISK_ARI_USERNAME or "").strip()
        self.password = (settings.ASTERISK_ARI_PASSWORD or "").strip()
        self.sip_endpoint = (settings.ASTERISK_SIP_ENDPOINT or "").strip()
        self.app_name = (settings.ASTERISK_APP_NAME or "voicepulse").strip()

    def _auth(self) -> tuple[str, str]:
        return (self.username, self.password)

    def resolve_dial_endpoint(self, destination_number: str) -> str:
        """
        Resolve the ARI `endpoint` string:
          - If ASTERISK_SIP_ENDPOINT contains '{number}', format it (e.g. 'PJSIP/{number}@trunk').
          - If ASTERISK_SIP_ENDPOINT already includes '/', dial directly (e.g. local softphone 'PJSIP/1001').
          - Otherwise treat it as a PJSIP trunk name: 'PJSIP/{destination_number}@{trunk}'.
        """
        if "{number}" in self.sip_endpoint:
            return self.sip_endpoint.replace("{number}", destination_number)
        if "/" in self.sip_endpoint:
            return self.sip_endpoint
        return f"PJSIP/{destination_number}@{self.sip_endpoint}"

    async def initiate_outbound_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        if not settings.is_asterisk_configured:
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id="",
                is_mock=False,
                status=CallStatus.FAILED.value,
                error_message=(
                    "Asterisk ARI is incomplete. Configure ASTERISK_ARI_URL, "
                    "ASTERISK_ARI_USERNAME, ASTERISK_ARI_PASSWORD, and ASTERISK_SIP_ENDPOINT."
                ),
            )

        endpoint = self.resolve_dial_endpoint(request.destination_number)
        channel_id = f"vp-{request.call_id}"
        url = f"{self.ari_url}/channels"

        params = {
            "endpoint": endpoint,
            "app": self.app_name,
            "appArgs": request.call_id,
            "callerId": request.business_name[:40],
            "timeout": 30,
            "channelId": channel_id,
        }

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, params=params, auth=self._auth())
            data = (
                resp.json()
                if resp.headers.get("content-type", "").startswith("application/json")
                else {"raw": resp.text}
            )
            if resp.status_code >= 400:
                logger.error("Asterisk ARI originate failed (%s): %s", resp.status_code, data)
                return OutboundCallResult(
                    provider_name=self.provider_name,
                    provider_call_id="",
                    is_mock=False,
                    status=CallStatus.FAILED.value,
                    raw_response=data if isinstance(data, dict) else {"raw": str(data)},
                    error_message=f"Asterisk ARI error ({resp.status_code}): {data}",
                )

            returned_id = str((data.get("id") if isinstance(data, dict) else None) or channel_id)
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id=returned_id,
                is_mock=False,
                status=CallStatus.INITIATING.value,
                raw_response=data if isinstance(data, dict) else {"raw": str(data)},
            )
        except Exception as exc:
            logger.exception("Asterisk ARI originate exception")
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id="",
                is_mock=False,
                status=CallStatus.FAILED.value,
                error_message=f"Failed to contact Asterisk ARI: {exc}",
            )

    async def cancel_call(self, provider_call_id: str) -> CancelCallResult:
        if not settings.is_asterisk_configured or not provider_call_id:
            return CancelCallResult(
                supported=True,
                cancelled=False,
                message="Asterisk ARI credentials or channel ID missing.",
            )
        url = f"{self.ari_url}/channels/{provider_call_id}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.delete(url, auth=self._auth())
            if resp.status_code in (200, 204):
                return CancelCallResult(
                    supported=True,
                    cancelled=True,
                    message=f"Asterisk channel {provider_call_id} hung up.",
                )
            return CancelCallResult(
                supported=True,
                cancelled=False,
                message=f"Asterisk ARI hangup returned HTTP {resp.status_code}: {resp.text[:200]}",
            )
        except Exception as exc:
            return CancelCallResult(
                supported=True,
                cancelled=False,
                message=f"Failed to hang up Asterisk channel: {exc}",
            )

    async def create_external_media_channel(
        self,
        external_host: str,
        audio_format: str = "slin16",
    ) -> Optional[Dict[str, Any]]:
        """
        Create an ARI ExternalMedia RTP channel for bridging Asterisk audio
        to a LiveKit / Lyzr media bridge server.
        """
        if not settings.is_asterisk_configured:
            return None
        url = f"{self.ari_url}/channels/externalMedia"
        params = {
            "app": self.app_name,
            "external_host": external_host,
            "format": audio_format,
            "encapsulation": "rtp",
            "transport": "udp",
            "connection_type": "client",
            "direction": "both",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, params=params, auth=self._auth())
            resp.raise_for_status()
            return resp.json()

    async def check_connectivity(self) -> Dict[str, Any]:
        """
        Safe read-only Asterisk ARI check (GET /asterisk/info).
        Never places any phone call.
        """
        if not settings.is_asterisk_configured:
            return {
                "connected": False,
                "status": "Missing Credentials",
                "version": None,
                "error_message": (
                    "ASTERISK_ARI_URL, ASTERISK_ARI_USERNAME, ASTERISK_ARI_PASSWORD, "
                    "or ASTERISK_SIP_ENDPOINT is missing."
                ),
            }
        url = f"{self.ari_url}/asterisk/info"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, auth=self._auth())
            if resp.status_code == 200:
                info = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                version = ((info.get("build") or {}).get("version")) if isinstance(info, dict) else None
                return {
                    "connected": True,
                    "status": "Connected",
                    "version": version,
                    "error_message": None,
                }
            return {
                "connected": False,
                "status": "Failed",
                "version": None,
                "error_message": f"Asterisk ARI returned HTTP {resp.status_code}",
            }
        except Exception as exc:
            return {
                "connected": False,
                "status": "Failed",
                "version": None,
                "error_message": f"Unable to reach Asterisk ARI: {exc}",
            }
