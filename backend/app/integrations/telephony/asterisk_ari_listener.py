import asyncio
import json
import logging
from typing import Any, Dict, Optional
from urllib.parse import quote

import httpx
import websockets

from app.core.config import settings

logger = logging.getLogger(__name__)


class AsteriskAriEventManager:
    """
    Connects to Asterisk ARI WebSocket (`/ari/events?app=voicepulse`) and manages
    Stasis mixing bridges + `externalMedia` RTP channels for local audio bridging.
    """

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_event = asyncio.Event()
        # Maps primary PJSIP channel_id -> {"bridge_id": str, "ext_channel_id": str}
        self.active_bridges: Dict[str, Dict[str, str]] = {}
        self.connected = False

    def _ws_url(self) -> Optional[str]:
        ari_url = (settings.ASTERISK_ARI_URL or "").strip().rstrip("/")
        user = (settings.ASTERISK_ARI_USERNAME or "").strip()
        pw = (settings.ASTERISK_ARI_PASSWORD or "").strip()
        app = (settings.ASTERISK_APP_NAME or "voicepulse").strip()
        if not ari_url or not user or not pw:
            return None
        ws_base = ari_url.replace("https://", "wss://").replace("http://", "ws://")
        return f"{ws_base}/events?app={quote(app)}&api_key={quote(user)}:{quote(pw)}"

    def _auth(self) -> tuple[str, str]:
        return (
            (settings.ASTERISK_ARI_USERNAME or "").strip(),
            (settings.ASTERISK_ARI_PASSWORD or "").strip(),
        )

    async def start(self) -> None:
        if self._task is not None or not self._ws_url():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="asterisk-ari-ws")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self.connected = False

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            ws_url = self._ws_url()
            if not ws_url:
                await asyncio.sleep(5.0)
                continue
            try:
                async with websockets.connect(ws_url, ping_interval=20, ping_timeout=10) as ws:
                    self.connected = True
                    logger.info("Connected to Asterisk ARI WebSocket for app='%s'", settings.ASTERISK_APP_NAME)
                    async for raw in ws:
                        if self._stop_event.is_set():
                            break
                        try:
                            event = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        await self.handle_event(event)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.connected = False
                logger.warning("Asterisk ARI WebSocket disconnected (%s); retrying in 5s", type(exc).__name__)
                await asyncio.sleep(5.0)

    async def handle_event(self, event: Dict[str, Any]) -> None:
        ev_type = event.get("type")
        channel = event.get("channel") or {}
        channel_id = str(channel.get("id") or "")
        channel_name = str(channel.get("name") or "")

        if ev_type == "StasisStart":
            # Ignore externalMedia UnicastRTP channels entering Stasis
            if channel_name.startswith("UnicastRTP/"):
                return
            if not channel_id or channel_id in self.active_bridges:
                return
            args = event.get("args") or []
            mode = "ai_voice" if "ai_voice" in args else "echo"
            from app.integrations.telephony.rtp_bridge import rtp_echo_server

            rtp_echo_server.configure_session(mode=mode, call_id=channel_id)
            await self._attach_external_media_bridge(channel_id, channel_name)

        elif ev_type in ("StasisEnd", "ChannelDestroyed"):
            if channel_id in self.active_bridges:
                await self._cleanup_bridge(channel_id)
                if not self.active_bridges:
                    from app.integrations.telephony.rtp_bridge import rtp_echo_server

                    rtp_echo_server.end_session()

    async def _attach_external_media_bridge(self, channel_id: str, channel_name: str) -> None:
        ari_url = settings.ASTERISK_ARI_URL.strip().rstrip("/")
        app_name = settings.ASTERISK_APP_NAME.strip()
        ext_host = settings.ASTERISK_EXTERNAL_MEDIA_HOST.strip()

        async with httpx.AsyncClient(timeout=10.0) as client:
            # 1. Create mixing bridge
            br_resp = await client.post(
                f"{ari_url}/bridges",
                params={"type": "mixing"},
                auth=self._auth(),
            )
            br_resp.raise_for_status()
            bridge_id = br_resp.json()["id"]

            # 2. Add PJSIP caller channel to bridge
            add1 = await client.post(
                f"{ari_url}/bridges/{bridge_id}/addChannel",
                params={"channel": channel_id},
                auth=self._auth(),
            )
            add1.raise_for_status()

            # 3. Create externalMedia RTP channel (ulaw, static PT 0)
            em_resp = await client.post(
                f"{ari_url}/channels/externalMedia",
                params={
                    "app": app_name,
                    "external_host": ext_host,
                    "format": "ulaw",
                    "encapsulation": "rtp",
                    "transport": "udp",
                    "connection_type": "client",
                    "direction": "both",
                },
                auth=self._auth(),
            )
            em_resp.raise_for_status()
            ext_channel_id = em_resp.json()["id"]

            # 4. Add externalMedia channel to the same mixing bridge
            add2 = await client.post(
                f"{ari_url}/bridges/{bridge_id}/addChannel",
                params={"channel": ext_channel_id},
                auth=self._auth(),
            )
            add2.raise_for_status()

        self.active_bridges[channel_id] = {
            "bridge_id": bridge_id,
            "ext_channel_id": ext_channel_id,
        }
        logger.info(
            "ARI Stasis bridge %s attached: %s <-> externalMedia %s (%s)",
            bridge_id,
            channel_name or channel_id,
            ext_channel_id,
            ext_host,
        )

    async def _cleanup_bridge(self, channel_id: str) -> None:
        info = self.active_bridges.pop(channel_id, None)
        if not info:
            return
        ari_url = settings.ASTERISK_ARI_URL.strip().rstrip("/")
        bridge_id = info["bridge_id"]
        ext_channel_id = info["ext_channel_id"]

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                await client.delete(f"{ari_url}/channels/{ext_channel_id}", auth=self._auth())
            except Exception:
                pass
            try:
                await client.delete(f"{ari_url}/bridges/{bridge_id}", auth=self._auth())
            except Exception:
                pass
        logger.info("Cleaned up ARI bridge %s and externalMedia %s", bridge_id, ext_channel_id)


ari_event_manager = AsteriskAriEventManager()
