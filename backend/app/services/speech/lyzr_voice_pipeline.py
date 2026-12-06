from __future__ import annotations

import asyncio
import audioop
import io
import logging
import os
import re
import subprocess
import tempfile
import threading
import wave
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

from app.core.config import settings
from app.integrations.lyzr.voice_agent import lyzr_voice_service

logger = logging.getLogger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
_FILLER_WORDS = {
    "um",
    "uh",
    "ah",
    "er",
    "hmm",
    "hm",
    "mhm",
    "uhh",
    "umm",
    "oh",
}
_GREETING_WORDS = {"hi", "hello", "hey", "namaste", "helo"}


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

    def transcribe_ulaw(self, ulaw_bytes: bytes, language: Optional[str] = None) -> Tuple[str, str]:
        """Transcribe 8kHz u-law audio bytes into (transcript, detected_language)."""
        pcm16k = ulaw_to_pcm16_16k(ulaw_bytes)
        if len(pcm16k) < 3200:  # < 100ms at 16kHz 16-bit
            return ("", "en")
        audio_float = np.frombuffer(pcm16k, dtype=np.int16).astype(np.float32) / 32768.0
        model = self._get_model()
        segments, info = model.transcribe(
            audio_float,
            language=language,
            beam_size=1,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip()).strip()
        detected_lang = getattr(info, "language", None) or "en"
        return (text, detected_lang)

    async def transcribe_ulaw_async(
        self, ulaw_bytes: bytes, language: Optional[str] = None
    ) -> Tuple[str, str]:
        return await asyncio.to_thread(self.transcribe_ulaw, ulaw_bytes, language)


class CreditSafeLyzrBrain:
    """Wraps LyzrVoiceAgentService with strict credit-saving guards."""

    STATIC_GREETING = "Hello! Welcome to VoicePulse AI. How can I help you today?"

    def __init__(self) -> None:
        self.lyzr_calls_made: int = 0

    @staticmethod
    def is_meaningful_utterance(text: str) -> bool:
        """Reject empty transcripts, noise bursts, and 1-word fillers to save Lyzr credits."""
        cleaned = (text or "").strip()
        if not cleaned:
            return False
        alnum_chars = re.sub(r"[^A-Za-z0-9]", "", cleaned)
        if len(alnum_chars) < 4:
            return False
        words = re.findall(r"[A-Za-z0-9']+", cleaned.lower())
        meaningful_words = [w for w in words if w not in _FILLER_WORDS]
        return len(meaningful_words) >= 2

    @staticmethod
    def sanitize_spoken_reply(text: str) -> str:
        """Strip markdown/bullets and keep replies to 1-2 concise spoken sentences."""
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        cleaned = re.sub(r"[`*_#]+", "", cleaned)
        cleaned = re.sub(r"^\s*[-•\d.]+\s+", "", cleaned, flags=re.MULTILINE)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        if len(sentences) > 2:
            cleaned = " ".join(sentences[:2]).strip()
        return cleaned

    async def generate_reply(
        self,
        *,
        call_id: str,
        user_text: str,
        detected_language: Optional[str] = None,
    ) -> Optional[str]:
        """Call LyzrVoiceAgentService only for meaningful utterances; return plain-text reply."""
        words = re.findall(r"[A-Za-z0-9']+", (user_text or "").lower())
        if words and all(w in _GREETING_WORDS for w in words):
            logger.info("Handled short greeting %r locally (0 Lyzr credits)", user_text)
            return "Hi there! I can hear you clearly. How can I help you today?"

        if not self.is_meaningful_utterance(user_text):
            logger.info("Credit guard skipped non-meaningful transcript: %r", user_text)
            return None

        if not settings.is_lyzr_configured:
            return "Lyzr API key is not configured yet. Please add it to your backend environment."

        agent_id = settings.LYZR_AGENT_ID.strip()
        scoped_session = f"{agent_id}-{call_id}"
        self.lyzr_calls_made += 1
        try:
            resp = await lyzr_voice_service.run_conversation_turn(
                call_id=scoped_session,
                customer_name="Local Caller",
                customer_utterance=user_text.strip(),
                business_name="VoicePulse AI",
                call_purpose="Live AI Voice Call",
                base_prompt=(
                    "You are VoicePulse AI on a live phone call. "
                    "Reply in 1 to 2 concise plain-text spoken sentences without markdown, asterisks, or bullet points."
                ),
                agent_id_override=agent_id,
                current_language=detected_language or "en-IN",
            )
            if resp.success and resp.response_text and resp.response_text.strip():
                return self.sanitize_spoken_reply(resp.response_text)
            logger.warning("Lyzr turn returned empty/error: %s", resp.error_message)
            return "Sorry, I did not catch a response from the assistant. Could you please repeat that?"
        except Exception as exc:
            logger.warning("Lyzr turn failed: %s", exc)
            return "Sorry, the assistant is temporarily unavailable. Please try again."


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
                if hasattr(voice, "synthesize_wav"):
                    wav_buf = io.BytesIO()
                    with wave.open(wav_buf, "wb") as wav_file:
                        voice.synthesize_wav(cleaned, wav_file)
                    wav_buf.seek(0)
                    with wave.open(wav_buf, "rb") as wav_read:
                        rate = wav_read.getframerate()
                        channels = wav_read.getnchannels()
                        frames = wav_read.readframes(wav_read.getnframes())
                    return pcm16_to_ulaw_8k(frames, source_rate=rate, channels=channels)

                # Fallback for piper-tts versions yielding AudioChunk or raw PCM bytes
                rate = getattr(getattr(voice, "config", None), "sample_rate", 22050)
                pcm_chunks = []
                for chunk in voice.synthesize(cleaned):
                    if isinstance(chunk, (bytes, bytearray)):
                        pcm_chunks.append(bytes(chunk))
                    elif hasattr(chunk, "audio_int16_bytes"):
                        pcm_chunks.append(bytes(chunk.audio_int16_bytes))
                frames = b"".join(pcm_chunks)
                if frames:
                    return pcm16_to_ulaw_8k(frames, source_rate=rate, channels=1)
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


class LyzrVoicePipeline:
    """Unified Phase 13.2 local speech + credit-safe Lyzr voice pipeline."""

    def __init__(self) -> None:
        self.stt = LocalWhisperStt()
        self.brain = CreditSafeLyzrBrain()
        self.tts = LocalPiperTts()


lyzr_voice_pipeline = LyzrVoicePipeline()
