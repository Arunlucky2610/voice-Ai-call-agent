from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict

import httpx
from jose import jwt

from app.core.config import settings
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.schemas import (
    CancelCallResult,
    OutboundCallRequest,
    OutboundCallResult,
)
from app.models.call import CallStatus

logger = logging.getLogger(__name__)


class LiveKitSIPTelephonyProvider(TelephonyProvider):
    """
    Direct Exotel vSIP <-> LiveKit SIP Outbound Provider.

    Uses LiveKit's official Twirp SIP API:
      POST {LIVEKIT_URL}/twirp/livekit.SIP/CreateSIPParticipant
    and RoomService DeleteRoom for call termination:
      POST {LIVEKIT_URL}/twirp/livekit.RoomService/DeleteRoom

    When configured with an Exotel vSIP Outbound Trunk (SIP Digest Auth on
    `<account_sid>.pstn.exotel.com`), LiveKit handles bidirectional G.711/Opus
    audio directly with the Lyzr LiveKit Voice Agent room.
    """

    provider_name = "livekit_sip"
    is_mock = False
    supports_cancel = True

    def __init__(self) -> None:
        self.livekit_url = (settings.LIVEKIT_URL or "").strip()
        self.api_key = (settings.LIVEKIT_API_KEY or "").strip()
        self.api_secret = (settings.LIVEKIT_API_SECRET or "").strip()
        self.sip_trunk_id = (settings.LIVEKIT_SIP_TRUNK_ID or "").strip()
        self.agent_name = (settings.LIVEKIT_AGENT_NAME or "").strip()

    @property
    def http_base_url(self) -> str:
        url = self.livekit_url.rstrip("/")
        if url.startswith("wss://"):
            return "https://" + url[len("wss://"):]
        if url.startswith("ws://"):
            return "http://" + url[len("ws://"):]
        return url

    def _create_livekit_jwt(self, room_name: str | None = None) -> str:
        now = datetime.now(timezone.utc)
        claims: Dict[str, Any] = {
            "iss": self.api_key,
            "nbf": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "video": {
                "roomCreate": True,
                "roomAdmin": True,
                **({"room": room_name} if room_name else {}),
            },
            "sip": {
                "admin": True,
                "call": True,
            },
        }
        return jwt.encode(claims, self.api_secret, algorithm="HS256")

    async def initiate_outbound_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        if not settings.is_livekit_sip_configured:
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id="",
                is_mock=False,
                status=CallStatus.FAILED.value,
                error_message=(
                    "LiveKit SIP is incomplete. Configure LIVEKIT_URL, LIVEKIT_API_KEY, "
                    "LIVEKIT_API_SECRET, and LIVEKIT_SIP_TRUNK_ID."
                ),
            )

        room_name = f"voicepulse-{request.call_id}"
        token = self._create_livekit_jwt(room_name=room_name)
        endpoint = f"{self.http_base_url}/twirp/livekit.SIP/CreateSIPParticipant"

        payload = {
            "sip_trunk_id": self.sip_trunk_id,
            "sip_call_to": request.destination_number,
            "room_name": room_name,
            "participant_identity": f"customer_{request.customer_id}",
            "participant_name": request.customer_name,
            "play_ringtone": True,
            "participant_metadata": (
                f'{{"call_id":"{request.call_id}","business_name":"{request.business_name}"}}'
            ),
        }

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
            data = (
                resp.json()
                if resp.headers.get("content-type", "").startswith("application/json")
                else {"raw": resp.text}
            )
            if resp.status_code >= 400:
                logger.error("LiveKit CreateSIPParticipant failed (%s): %s", resp.status_code, data)
                return OutboundCallResult(
                    provider_name=self.provider_name,
                    provider_call_id="",
                    is_mock=False,
                    status=CallStatus.FAILED.value,
                    raw_response=data if isinstance(data, dict) else {"raw": str(data)},
                    error_message=f"LiveKit SIP API error ({resp.status_code}): {data}",
                )

            sip_call_id = str(
                data.get("sip_call_id")
                or data.get("participant_id")
                or room_name
            )

            # Optional explicit LiveKit AgentDispatch if LIVEKIT_AGENT_NAME is configured
            if self.agent_name:
                dispatch_url = f"{self.http_base_url}/twirp/livekit.AgentDispatchService/CreateDispatch"
                dispatch_payload = {
                    "agent_name": self.agent_name,
                    "room": room_name,
                    "metadata": payload["participant_metadata"],
                }
                async with httpx.AsyncClient(timeout=10.0) as client:
                    await client.post(
                        dispatch_url,
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json",
                        },
                        json=dispatch_payload,
                    )

            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id=sip_call_id,
                is_mock=False,
                status=CallStatus.INITIATING.value,
                raw_response={**(data if isinstance(data, dict) else {}), "room_name": room_name},
            )
        except Exception as exc:
            logger.exception("LiveKit SIP call initiation exception")
            return OutboundCallResult(
                provider_name=self.provider_name,
                provider_call_id="",
                is_mock=False,
                status=CallStatus.FAILED.value,
                error_message=f"Failed to contact LiveKit SIP API: {exc}",
            )

    async def cancel_call(self, provider_call_id: str) -> CancelCallResult:
        if not settings.is_livekit_sip_configured:
            return CancelCallResult(
                supported=True,
                cancelled=False,
                message="LiveKit SIP credentials are not configured.",
            )
        room_name = provider_call_id if provider_call_id.startswith("voicepulse-") else f"voicepulse-{provider_call_id}"
        token = self._create_livekit_jwt(room_name=room_name)
        endpoint = f"{self.http_base_url}/twirp/livekit.RoomService/DeleteRoom"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                    json={"room": room_name},
                )
            if resp.status_code < 400:
                return CancelCallResult(
                    supported=True,
                    cancelled=True,
                    message=f"LiveKit room {room_name} terminated.",
                )
            return CancelCallResult(
                supported=True,
                cancelled=False,
                message=f"LiveKit DeleteRoom returned HTTP {resp.status_code}: {resp.text[:200]}",
            )
        except Exception as exc:
            return CancelCallResult(
                supported=True,
                cancelled=False,
                message=f"Failed to terminate LiveKit room: {exc}",
            )

    async def check_connectivity(self) -> dict:
        """
        Safe read-only LiveKit + SIP Outbound Trunk verification.
        Never places a phone call.
        """
        if not self.livekit_url or not self.api_key or not self.api_secret:
            return {
                "livekit_connected": False,
                "sip_trunk_verified": False,
                "status": "Missing Credentials",
                "error_message": "LIVEKIT_URL, LIVEKIT_API_KEY, or LIVEKIT_API_SECRET is missing.",
            }
        token = self._create_livekit_jwt()
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                room_resp = await client.post(
                    f"{self.http_base_url}/twirp/livekit.RoomService/ListRooms",
                    headers=headers,
                    json={},
                )
                if room_resp.status_code >= 400:
                    return {
                        "livekit_connected": False,
                        "sip_trunk_verified": False,
                        "status": "Failed",
                        "error_message": f"LiveKit ListRooms returned HTTP {room_resp.status_code}",
                    }
                trunk_verified = False
                if self.sip_trunk_id:
                    trunk_resp = await client.post(
                        f"{self.http_base_url}/twirp/livekit.SIP/ListSIPOutboundTrunk",
                        headers=headers,
                        json={},
                    )
                    if trunk_resp.status_code == 200:
                        items = (trunk_resp.json() or {}).get("items") or []
                        trunk_verified = any(
                            t.get("sip_trunk_id") == self.sip_trunk_id for t in items
                        )
            return {
                "livekit_connected": True,
                "sip_trunk_verified": trunk_verified,
                "status": "Connected",
                "error_message": None,
            }
        except Exception as exc:
            return {
                "livekit_connected": False,
                "sip_trunk_verified": False,
                "status": "Failed",
                "error_message": f"Unable to reach LiveKit API: {exc}",
            }
