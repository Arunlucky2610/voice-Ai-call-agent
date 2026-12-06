from __future__ import annotations

import asyncio
import audioop
import io
import logging
import os
import subprocess
import tempfile
import threading
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
import numpy as np

from app.core.config import settings
from app.integrations.lyzr.voice_agent import lyzr_voice_service

logger = logging.getLogger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[3]


def ulaw_to_pcm16_8k(ulaw_bytes: bytes) -> bytes:
    """Decode 8kHz G.711 u-law bytes into signed 16-bit linear PCM at 8kHz."""
    if not ulaw_bytes:
        return b""
    return audioop.ulaw2lin(ulaw_bytes, 2)


def ulaw_to_pcm16_16k(ulaw_bytes: bytes) -> bytes:
    """Decode 8kHz G.711 u-law bytes and resample to 16kHz mono 16-bit PCM for Whisper."""
    pcm8k = ulaw_to_pcm16_8k(ulaw_bytes)
    if not pcm8k:
        return b""
    pcm16k, _ = audioop.ratecv(pcm8k, 2, 1, 8000, 16000, None)
    return pcm16k


def pcm16_to_ulaw_8k(pcm_bytes: bytes, source_rate: int = 8000, channels: int = 1) -> bytes:
    """Convert signed 16-bit PCM at `source_rate` to 8kHz mono G.711 u-law."""
    if not pcm_bytes:
        return b""
    mono_pcm = audioop.tomono(pcm_bytes, 2, 0.5, 0.5) if channels == 2 else pcm_bytes
    if source_rate != 8000:
        mono_pcm, _ = audioop.ratecv(mono_pcm, 2, 1, source_rate, 8000, None)
    return audioop.lin2ulaw(mono_pcm, 2)


def pcm16_8k_to_ulaw(pcm8k: bytes) -> bytes:
    """Encode 8kHz mono signed 16-bit PCM into G.711 u-law."""
    return pcm16_to_ulaw_8k(pcm8k, source_rate=8000, channels=1)


class LocalWhisperStt:
    """Local offline STT backed by faster-whisper (CTranslate2 int8 CPU)."""

    def __init__(self, model_size: Optional[str] = None) -> None:
        self.model_size = model_size or settings.WHISPER_MODEL_SIZE or "base"
        self._model = None
        self._lock = threading.Lock()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from faster_whisper import WhisperModel

                    self._model = WhisperModel(
                        self.model_size,
                        device="cpu",
                        compute_type="int8",
                    )
        return self._model

    def transcribe_ulaw(self, ulaw_bytes: bytes, language: Optional[str] = "en") -> str:
        """Transcribe 8kHz u-law audio bytes into text."""
        pcm16k = ulaw_to_pcm16_16k(ulaw_bytes)
        if len(pcm16k) < 3200:  # < 100ms at 16kHz 16-bit
            return ""
        audio_float = np.frombuffer(pcm16k, dtype=np.int16).astype(np.float32) / 32768.0
        model = self._get_model()
        segments, _ = model.transcribe(
            audio_float,
            language=language,
            beam_size=1,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip())
        return text.strip()

    async def transcribe_ulaw_async(self, ulaw_bytes: bytes, language: Optional[str] = "en") -> str:
        return await asyncio.to_thread(self.transcribe_ulaw, ulaw_bytes, language)


class HybridConversationBrain:
    """Routes AI voice turns to Lyzr when configured, else local Ollama."""

    def active_brain_name(self) -> str:
        provider = (settings.AI_VOICE_PROVIDER or "auto").strip().lower()
        if provider == "lyzr":
            return "lyzr" if settings.is_lyzr_configured else "ollama"
        if provider == "local":
            return "ollama"
        # "auto"
        return "lyzr" if settings.is_lyzr_configured else "ollama"

    async def generate_reply(
        self,
        *,
        call_id: str,
        user_text: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Tuple[str, str]:
        """Return (reply_text, brain_used) for a caller utterance."""
        cleaned = (user_text or "").strip()
        if not cleaned:
            return ("", self.active_brain_name())

        provider = (settings.AI_VOICE_PROVIDER or "auto").strip().lower()
        use_lyzr = (provider == "lyzr" or provider == "auto") and settings.is_lyzr_configured

        if use_lyzr:
            try:
                resp = await lyzr_voice_service.run_conversation_turn(
                    call_id=call_id,
                    customer_name="Local Caller",
                    customer_utterance=cleaned,
                    business_name="VoicePulse AI",
                    call_purpose="Local AI Voice Call",
                    base_prompt=(
                        "You are VoicePulse AI on a live phone call. "
                        "Reply in 1 to 2 short, natural spoken sentences."
                    ),
                    current_language="en-IN",
                )
                if resp.success and resp.response_text and resp.response_text.strip():
                    return (resp.response_text.strip(), "lyzr")
                logger.warning("Lyzr turn returned empty/error (%s); falling back to Ollama", resp.error_message)
            except Exception as exc:
                logger.warning("Lyzr turn failed (%s); falling back to Ollama", exc)
            if provider == "lyzr":
                return ("Sorry, the AI agent is temporarily unavailable. Please try again.", "lyzr")

        return await self._generate_ollama_reply(cleaned, history=history)

    async def _generate_ollama_reply(
        self,
        user_text: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Tuple[str, str]:
        messages: List[Dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "You are VoicePulse AI, a friendly and concise phone voice assistant. "
                    "Reply in 1 to 2 short, natural spoken sentences. "
                    "Do not use markdown, bullet points, asterisks, or emojis."
                ),
            }
        ]
        if history:
            messages.extend(history[-6:])
        messages.append({"role": "user", "content": user_text})

        base_url = (settings.OLLAMA_BASE_URL or "http://127.0.0.1:11434").rstrip("/")
        model_name = settings.OLLAMA_MODEL or "llama3.2:3b"
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    f"{base_url}/api/chat",
                    json={"model": model_name, "messages": messages, "stream": False},
                )
            if resp.status_code == 200:
                data = resp.json()
                reply = ((data.get("message") or {}).get("content") or "").strip()
                if reply:
                    return (reply, "ollama")
            logger.warning("Ollama returned HTTP %s: %s", resp.status_code, resp.text[:200])
        except Exception as exc:
            logger.warning("Ollama chat request failed: %s", exc)

        return (f"I heard you say {user_text[:80]}. How can I help you?", "fallback")


class LocalPiperTts:
    """Local offline TTS using Piper ONNX voice with macOS `say` + `afconvert` fallback."""

    def __init__(self, model_path: Optional[str] = None) -> None:
        raw_path = model_path or settings.PIPER_MODEL_PATH or "models/piper/en_US-lessac-medium.onnx"
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = _BACKEND_ROOT / candidate
        self.model_path = candidate
        self._voice = None
        self._lock = threading.Lock()

    def _get_voice(self):
        if self._voice is None and self.model_path.exists():
            with self._lock:
                if self._voice is None and self.model_path.exists():
                    from piper import PiperVoice

                    self._voice = PiperVoice.load(str(self.model_path))
        return self._voice

    def synthesize_ulaw(self, text: str) -> bytes:
        """Synthesize `text` into 8kHz G.711 u-law bytes."""
        cleaned = (text or "").strip()
        if not cleaned:
            return b""

        voice = None
        try:
            voice = self._get_voice()
        except Exception as exc:
            logger.warning("Failed to load Piper voice (%s); using macOS say fallback", exc)

        if voice is not None:
            try:
                wav_buf = io.BytesIO()
                with wave.open(wav_buf, "wb") as wav_file:
                    voice.synthesize_wav(cleaned, wav_file)
                wav_buf.seek(0)
                with wave.open(wav_buf, "rb") as wav_read:
                    rate = wav_read.getframerate()
                    channels = wav_read.getnchannels()
                    frames = wav_read.readframes(wav_read.getnframes())
                return pcm16_to_ulaw_8k(frames, source_rate=rate, channels=channels)
            except Exception as exc:
                logger.warning("Piper synthesis failed (%s); using macOS say fallback", exc)

        return self._synthesize_macos_say_ulaw(cleaned)

    def _synthesize_macos_say_ulaw(self, text: str) -> bytes:
        with tempfile.TemporaryDirectory() as tmpdir:
            aiff_path = os.path.join(tmpdir, "tts.aiff")
            wav_path = os.path.join(tmpdir, "tts.wav")
            subprocess.run(["say", "-o", aiff_path, text], check=True, timeout=15)
            subprocess.run(
                ["afconvert", "-f", "WAVE", "-d", "LEI16@8000", "-c", "1", aiff_path, wav_path],
                check=True,
                timeout=15,
            )
            with wave.open(wav_path, "rb") as wav_read:
                frames = wav_read.readframes(wav_read.getnframes())
            return pcm16_8k_to_ulaw(frames)

    async def synthesize_ulaw_async(self, text: str) -> bytes:
        return await asyncio.to_thread(self.synthesize_ulaw, text)


class LocalVoicePipeline:
    """Unified Phase 13.2 local speech + hybrid AI brain facade."""

    def __init__(self) -> None:
        self.stt = LocalWhisperStt()
        self.brain = HybridConversationBrain()
        self.tts = LocalPiperTts()

    def active_brain_name(self) -> str:
        return self.brain.active_brain_name()


voice_pipeline = LocalVoicePipeline()
