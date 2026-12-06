import asyncio
import audioop
from dataclasses import dataclass
import logging
import struct
from typing import Dict, Optional, Tuple

from app.core.config import settings
from app.services.speech.lyzr_voice_pipeline import CreditSafeLyzrBrain, lyzr_voice_pipeline

logger = logging.getLogger(__name__)

RTP_HEADER_SIZE = 12
SERVER_RTP_SSRC = 0x56504149  # "VPAI" distinct from Asterisk's SSRC
ULAW_FRAME_BYTES = 160  # 20ms @ 8kHz G.711 u-law
ULAW_SILENCE_BYTE = b"\xff"

VAD_RMS_THRESHOLD = 900
VAD_MIN_SPEECH_FRAMES = 15  # ~300ms
VAD_SILENCE_END_FRAMES = 35  # ~700ms
VAD_BARGE_IN_FRAMES = 10  # ~200ms continuous speech to cancel active TTS


@dataclass
class RtpPacketInfo:
    version: int
    payload_type: int
    sequence_number: int
    timestamp: int
    ssrc: int
    payload: bytes


def parse_rtp_packet(data: bytes) -> Optional[RtpPacketInfo]:
    """Parse a standard 12-byte RTP header + PCM payload."""
    if len(data) < RTP_HEADER_SIZE:
        return None
    b0, b1, seq, ts, ssrc = struct.unpack("!BBHII", data[:RTP_HEADER_SIZE])
    version = (b0 >> 6) & 0x03
    csrc_count = b0 & 0x0F
    has_extension = bool((b0 >> 4) & 0x01)
    payload_type = b1 & 0x7F

    offset = RTP_HEADER_SIZE + (csrc_count * 4)
    if has_extension and len(data) >= offset + 4:
        _, ext_len_words = struct.unpack("!HH", data[offset : offset + 4])
        offset += 4 + (ext_len_words * 4)

    if offset > len(data):
        return None

    return RtpPacketInfo(
        version=version,
        payload_type=payload_type,
        sequence_number=seq,
        timestamp=ts,
        ssrc=ssrc,
        payload=data[offset:],
    )


def build_rtp_packet(
    payload_type: int,
    sequence_number: int,
    timestamp: int,
    ssrc: int,
    payload: bytes,
) -> bytes:
    """Build a standard 12-byte RTP v2 header + PCM payload."""
    header = struct.pack(
        "!BBHII",
        0x80,
        payload_type & 0x7F,
        sequence_number & 0xFFFF,
        timestamp & 0xFFFFFFFF,
        ssrc & 0xFFFFFFFF,
    )
    return header + payload


class _RtpEchoProtocol(asyncio.DatagramProtocol):
    def __init__(self, server: "RtpEchoBridgeServer") -> None:
        self.server = server
        self.transport: Optional[asyncio.DatagramTransport] = None
        # Per-peer monotonic RTP sequence & timestamp state
        self._peer_state: Dict[Tuple[str, int], Tuple[int, int]] = {}

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]
        self.server._protocol = self

    def next_seq_ts(self, addr: Tuple[str, int], payload_type: int) -> Tuple[int, int]:
        seq, ts = self._peer_state.get(addr, (1, 0))
        ts_step = 160 if payload_type in (0, 8) else 320
        self._peer_state[addr] = ((seq + 1) & 0xFFFF, (ts + ts_step) & 0xFFFFFFFF)
        return seq, ts

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        parsed = parse_rtp_packet(data)
        if not parsed:
            return

        self.server.packets_received += 1
        self.server.bytes_received += len(parsed.payload)
        self.server.last_peer = f"{addr[0]}:{addr[1]}"
        self.server.last_payload_type = parsed.payload_type

        if self.server.mode == "ai_voice":
            self.server.handle_ai_voice_packet(parsed.payload, parsed.payload_type, addr)
        elif self.server.echo_enabled and self.transport is not None:
            seq, ts = self.next_seq_ts(addr, parsed.payload_type)
            out_ssrc = SERVER_RTP_SSRC if parsed.ssrc != SERVER_RTP_SSRC else (SERVER_RTP_SSRC ^ 1)
            outbound = build_rtp_packet(
                payload_type=parsed.payload_type,
                sequence_number=seq,
                timestamp=ts,
                ssrc=out_ssrc,
                payload=parsed.payload,
            )
            self.transport.sendto(outbound, addr)
            self.server.packets_sent += 1

        if self.server.packets_received % 100 == 1:
            logger.info(
                "RTP %s stats | rx=%d tx=%d bytes=%d pt=%d peer=%s",
                self.server.mode,
                self.server.packets_received,
                self.server.packets_sent,
                self.server.bytes_received,
                parsed.payload_type,
                self.server.last_peer,
            )


class RtpEchoBridgeServer:
    """Local UDP RTP server for Asterisk externalMedia (echo & Phase 13.2 AI voice)."""

    def __init__(self, listen_host: str = "0.0.0.0", listen_port: int = 40000) -> None:
        self.listen_host = listen_host
        self.listen_port = listen_port
        self.echo_enabled = True
        self.mode: str = "echo"
        self.call_id: str = "local-call"
        self.turns_completed: int = 0
        self.last_transcript: Optional[str] = None
        self.last_ai_reply: Optional[str] = None

        self.packets_received = 0
        self.packets_sent = 0
        self.bytes_received = 0
        self.last_peer: Optional[str] = None
        self.last_payload_type: Optional[int] = None
        self._transport: Optional[asyncio.DatagramTransport] = None
        self._protocol: Optional[_RtpEchoProtocol] = None

        # Per-call AI voice session state
        self._active_peer: Optional[Tuple[str, int]] = None
        self._active_pt: int = 0
        self._greeted: bool = False
        self._speech_buffer = bytearray()
        self._speech_frames: int = 0
        self._silence_frames: int = 0
        self._in_speech: bool = False
        self._allow_barge_in: bool = False
        self._playback_task: Optional[asyncio.Task] = None
        self._turn_task: Optional[asyncio.Task] = None

    def configure_session(self, mode: str = "echo", call_id: Optional[str] = None) -> None:
        self.end_session()
        self.mode = mode if mode in ("echo", "ai_voice") else "echo"
        self.call_id = call_id or "local-call"
        if self.mode == "ai_voice":
            self.turns_completed = 0
            self.last_transcript = None
            self.last_ai_reply = None
            self._greeted = False
        logger.info(
            "Configured RTP bridge session | mode=%s lyzr_configured=%s call_id=%s",
            self.mode,
            settings.is_lyzr_configured,
            self.call_id,
        )

    def end_session(self) -> None:
        self.cancel_playback()
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
        self._turn_task = None
        self._active_peer = None
        self._greeted = False
        self._speech_buffer.clear()
        self._speech_frames = 0
        self._silence_frames = 0
        self._in_speech = False

    def cancel_playback(self) -> bool:
        if self._playback_task and not self._playback_task.done():
            self._playback_task.cancel()
            self._playback_task = None
            return True
        return False

    def handle_ai_voice_packet(self, payload: bytes, payload_type: int, addr: Tuple[str, int]) -> None:
        self._active_peer = addr
        self._active_pt = payload_type

        if not self._greeted:
            self._greeted = True
            self._schedule_greeting()

        if not payload:
            return

        pcm = audioop.ulaw2lin(payload, 2)
        rms = audioop.rms(pcm, 2)

        if rms >= VAD_RMS_THRESHOLD:
            self._speech_buffer.extend(payload)
            self._speech_frames += 1
            self._silence_frames = 0
            self._in_speech = True
            if self._allow_barge_in and self._speech_frames == VAD_BARGE_IN_FRAMES:
                self.cancel_playback()
        elif self._in_speech:
            self._speech_buffer.extend(payload)
            self._silence_frames += 1
            if self._silence_frames >= VAD_SILENCE_END_FRAMES:
                utterance = bytes(self._speech_buffer)
                speech_frames = self._speech_frames
                self._speech_buffer.clear()
                self._speech_frames = 0
                self._silence_frames = 0
                self._in_speech = False
                if speech_frames >= VAD_MIN_SPEECH_FRAMES:
                    self._schedule_turn(utterance)

    def _schedule_greeting(self) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self.cancel_playback()
        self._allow_barge_in = False
        greeting = CreditSafeLyzrBrain.STATIC_GREETING
        self.last_ai_reply = greeting
        self._playback_task = loop.create_task(self._speak_text(greeting, allow_barge_in=False))

    def _schedule_turn(self, ulaw_utterance: bytes) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
        self._turn_task = loop.create_task(self._process_turn(ulaw_utterance))

    async def _process_turn(self, ulaw_utterance: bytes) -> None:
        try:
            transcript, detected_lang = await lyzr_voice_pipeline.stt.transcribe_ulaw_async(
                ulaw_utterance
            )
            if not transcript:
                return
            self.last_transcript = transcript
            reply = await lyzr_voice_pipeline.brain.generate_reply(
                call_id=self.call_id,
                user_text=transcript,
                detected_language=detected_lang,
            )
            if not reply:
                return
            self.last_ai_reply = reply
            self.turns_completed += 1

            self.cancel_playback()
            loop = asyncio.get_running_loop()
            self._playback_task = loop.create_task(self._speak_text(reply, allow_barge_in=True))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("AI voice turn failed: %s", exc)

    async def _speak_text(self, text: str, allow_barge_in: bool = True) -> None:
        try:
            self._allow_barge_in = False
            ulaw_audio = await lyzr_voice_pipeline.tts.synthesize_ulaw_async(text)
            if ulaw_audio:
                rms = audioop.rms(audioop.ulaw2lin(ulaw_audio, 2), 2)
                logger.info(
                    "Queuing AI voice TTS | bytes=%d rms=%d peer=%s text=%r",
                    len(ulaw_audio),
                    rms,
                    self._active_peer,
                    text[:60],
                )
                self._allow_barge_in = allow_barge_in
                await self._stream_ulaw_audio(ulaw_audio)
            else:
                logger.warning("AI voice TTS produced 0 bytes for text=%r", text[:60])
        except asyncio.CancelledError:
            logger.info("AI voice playback cancelled (barge-in or hangup)")
            raise
        except Exception as exc:
            logger.exception("AI voice TTS playback failed: %s", exc)
        finally:
            self._allow_barge_in = False

    async def _stream_ulaw_audio(self, ulaw_bytes: bytes) -> None:
        if not ulaw_bytes or self._transport is None or self._protocol is None or self._active_peer is None:
            return
        loop = asyncio.get_running_loop()
        next_tick = loop.time()
        for offset in range(0, len(ulaw_bytes), ULAW_FRAME_BYTES):
            if self._active_peer is None or self._transport is None:
                break
            chunk = ulaw_bytes[offset : offset + ULAW_FRAME_BYTES]
            if len(chunk) < ULAW_FRAME_BYTES:
                chunk = chunk + (ULAW_SILENCE_BYTE * (ULAW_FRAME_BYTES - len(chunk)))
            seq, ts = self._protocol.next_seq_ts(self._active_peer, self._active_pt)
            packet = build_rtp_packet(
                payload_type=self._active_pt,
                sequence_number=seq,
                timestamp=ts,
                ssrc=SERVER_RTP_SSRC,
                payload=chunk,
            )
            self._transport.sendto(packet, self._active_peer)
            self.packets_sent += 1
            next_tick += 0.020
            delay = next_tick - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)

    async def start(self) -> None:
        if self._transport is not None:
            return
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _RtpEchoProtocol(self),
            local_addr=(self.listen_host, self.listen_port),
        )
        self._transport = transport

    def stop(self) -> None:
        self.end_session()
        if self._transport is not None:
            self._transport.close()
            self._transport = None

    def stats(self) -> dict:
        return {
            "listening": self._transport is not None,
            "listen_host": self.listen_host,
            "listen_port": self.listen_port,
            "echo_enabled": self.echo_enabled,
            "mode": self.mode,
            "lyzr_configured": settings.is_lyzr_configured,
            "turns_completed": self.turns_completed,
            "lyzr_calls_made": lyzr_voice_pipeline.brain.lyzr_calls_made,
            "last_transcript": self.last_transcript,
            "last_ai_reply": self.last_ai_reply,
            "packets_received": self.packets_received,
            "packets_sent": self.packets_sent,
            "bytes_received": self.bytes_received,
            "last_peer": self.last_peer,
            "last_payload_type": self.last_payload_type,
        }


rtp_echo_server = RtpEchoBridgeServer()
