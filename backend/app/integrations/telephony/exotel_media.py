import base64
import struct
from typing import Any, Dict, List, Optional


EXOTEL_CHUNK_STEP_BYTES = 320
EXOTEL_MIN_CHUNK_BYTES = 3200
EXOTEL_MAX_CHUNK_BYTES = 100_000


def compute_pcm16_rms(pcm_bytes: bytes) -> float:
    """Compute root-mean-square amplitude for 16-bit signed little-endian PCM audio."""
    sample_count = len(pcm_bytes) // 2
    if sample_count == 0:
        return 0.0
    samples = struct.unpack(f"<{sample_count}h", pcm_bytes[: sample_count * 2])
    mean_sq = sum(s * s for s in samples) / sample_count
    return mean_sq ** 0.5


def encode_exotel_media_frames(
    stream_sid: str,
    pcm_bytes: bytes,
    chunk_bytes: int = 6400,
) -> List[Dict[str, Any]]:
    """
    Frame raw 16-bit LE mono PCM audio into Exotel AgentStream `media` JSON messages.
    Per Exotel spec:
      - payload must be base64-encoded PCM
      - chunk size should be >= 3200 bytes, <= 100KB, and a multiple of 320 bytes
    """
    if not pcm_bytes:
        return []

    step = max(EXOTEL_MIN_CHUNK_BYTES, min(EXOTEL_MAX_CHUNK_BYTES, chunk_bytes))
    step = (step // EXOTEL_CHUNK_STEP_BYTES) * EXOTEL_CHUNK_STEP_BYTES

    frames: List[Dict[str, Any]] = []
    for offset in range(0, len(pcm_bytes), step):
        chunk = pcm_bytes[offset : offset + step]
        remainder = len(chunk) % EXOTEL_CHUNK_STEP_BYTES
        if remainder != 0:
            chunk = chunk + b"\x00" * (EXOTEL_CHUNK_STEP_BYTES - remainder)
        frames.append(
            {
                "event": "media",
                "stream_sid": stream_sid,
                "media": {
                    "payload": base64.b64encode(chunk).decode("ascii"),
                },
            }
        )
    return frames


def build_exotel_clear_frame(stream_sid: str) -> Dict[str, Any]:
    """Flush Exotel outbound audio buffer on customer barge-in."""
    return {
        "event": "clear",
        "stream_sid": stream_sid,
    }


class ExotelStreamSession:
    """Tracks state for a single Exotel Connect Voice AI WebSocket session."""

    def __init__(self, call_id: str) -> None:
        self.call_id = call_id
        self.stream_sid: Optional[str] = None
        self.call_sid: Optional[str] = None
        self.sample_rate: int = 8000
        self.inbound_bytes: int = 0
        self.outbound_bytes: int = 0
        self.speech_frames_detected: int = 0

    def handle_start(self, data: Dict[str, Any]) -> None:
        start_obj = data.get("start") or {}
        self.stream_sid = data.get("stream_sid") or start_obj.get("stream_sid")
        self.call_sid = start_obj.get("call_sid")
        media_fmt = start_obj.get("media_format") or {}
        try:
            self.sample_rate = int(media_fmt.get("sample_rate") or 8000)
        except (TypeError, ValueError):
            self.sample_rate = 8000

    def handle_media(self, data: Dict[str, Any], energy_threshold: float = 350.0) -> bytes:
        media_obj = data.get("media") or {}
        b64_payload = media_obj.get("payload") or ""
        if not b64_payload:
            return b""
        pcm = base64.b64decode(b64_payload)
        self.inbound_bytes += len(pcm)
        if compute_pcm16_rms(pcm) >= energy_threshold:
            self.speech_frames_detected += 1
        return pcm
