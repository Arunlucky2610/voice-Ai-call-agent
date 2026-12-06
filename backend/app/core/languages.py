from dataclasses import asdict, dataclass
import re
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class LanguageProfile:
    code: str
    name: str
    native_name: str
    stt_provider: str
    stt_verified: bool
    tts_provider: str
    tts_verified: bool
    mock_tested: bool
    real_audio_tested: bool
    language_switching_tested: bool
    verified_real_audio: bool
    final_status: str
    failure_reason: str


_PENDING_REASON = (
    "Pending: LYZR_API_KEY, LYZR_AGENT_ID, and live STT/TTS provider credentials are not configured."
)

SUPPORTED_LANGUAGES: Dict[str, LanguageProfile] = {
    "te-IN": LanguageProfile(
        code="te-IN",
        name="Telugu",
        native_name="తెలుగు",
        stt_provider="Sarvam (saaras:v2) / Deepgram (via Lyzr LiveKit)",
        stt_verified=False,
        tts_provider="Sarvam (bulbul) / ElevenLabs (via Lyzr LiveKit)",
        tts_verified=False,
        mock_tested=True,
        real_audio_tested=False,
        language_switching_tested=False,
        verified_real_audio=False,
        final_status="Configured",
        failure_reason=_PENDING_REASON,
    ),
    "en-IN": LanguageProfile(
        code="en-IN",
        name="English (India)",
        native_name="English",
        stt_provider="Sarvam (saaras:v2) / Deepgram Nova-2 (via Lyzr LiveKit)",
        stt_verified=False,
        tts_provider="ElevenLabs / Cartesia / Sarvam (via Lyzr LiveKit)",
        tts_verified=False,
        mock_tested=True,
        real_audio_tested=False,
        language_switching_tested=False,
        verified_real_audio=False,
        final_status="Configured",
        failure_reason=_PENDING_REASON,
    ),
    "hi-IN": LanguageProfile(
        code="hi-IN",
        name="Hindi",
        native_name="हिन्दी",
        stt_provider="Sarvam (saaras:v2) / Deepgram (via Lyzr LiveKit)",
        stt_verified=False,
        tts_provider="Sarvam (bulbul) / ElevenLabs (via Lyzr LiveKit)",
        tts_verified=False,
        mock_tested=True,
        real_audio_tested=False,
        language_switching_tested=False,
        verified_real_audio=False,
        final_status="Configured",
        failure_reason=_PENDING_REASON,
    ),
    "ta-IN": LanguageProfile(
        code="ta-IN",
        name="Tamil",
        native_name="தமிழ்",
        stt_provider="Sarvam (saaras:v2) (via Lyzr LiveKit)",
        stt_verified=False,
        tts_provider="Sarvam (bulbul) / ElevenLabs (via Lyzr LiveKit)",
        tts_verified=False,
        mock_tested=True,
        real_audio_tested=False,
        language_switching_tested=False,
        verified_real_audio=False,
        final_status="Configured",
        failure_reason=_PENDING_REASON,
    ),
    "kn-IN": LanguageProfile(
        code="kn-IN",
        name="Kannada",
        native_name="ಕನ್ನಡ",
        stt_provider="Sarvam (saaras:v2) (via Lyzr LiveKit)",
        stt_verified=False,
        tts_provider="Sarvam (bulbul) (via Lyzr LiveKit)",
        tts_verified=False,
        mock_tested=True,
        real_audio_tested=False,
        language_switching_tested=False,
        verified_real_audio=False,
        final_status="Configured",
        failure_reason=_PENDING_REASON,
    ),
    "ml-IN": LanguageProfile(
        code="ml-IN",
        name="Malayalam",
        native_name="മലയാളം",
        stt_provider="Sarvam (saaras:v2) (via Lyzr LiveKit)",
        stt_verified=False,
        tts_provider="Sarvam (bulbul) (via Lyzr LiveKit)",
        tts_verified=False,
        mock_tested=True,
        real_audio_tested=False,
        language_switching_tested=False,
        verified_real_audio=False,
        final_status="Configured",
        failure_reason=_PENDING_REASON,
    ),
}

_SCRIPT_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("te-IN", re.compile(r"[\u0C00-\u0C7F]")),  # Telugu
    ("hi-IN", re.compile(r"[\u0900-\u097F]")),  # Devanagari (Hindi)
    ("ta-IN", re.compile(r"[\u0B80-\u0BFF]")),  # Tamil
    ("kn-IN", re.compile(r"[\u0C80-\u0CFF]")),  # Kannada
    ("ml-IN", re.compile(r"[\u0D00-\u0D7F]")),  # Malayalam
]

_LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")


def detect_text_language(text: str) -> Tuple[Optional[str], float]:
    """
    Detect language from transcript/utterance text.
    Returns (language_code or None if uncertain, confidence 0.0-1.0).
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return None, 0.0

    counts: Dict[str, int] = {}
    for code, pattern in _SCRIPT_PATTERNS:
        matches = pattern.findall(cleaned)
        if matches:
            counts[code] = len(matches)

    latin_chars = sum(len(w) for w in _LATIN_WORD_RE.findall(cleaned))
    if latin_chars > 0:
        counts["en-IN"] = latin_chars

    if not counts:
        return None, 0.0

    total = sum(counts.values())
    best_code, best_count = max(counts.items(), key=lambda kv: kv[1])
    confidence = round(best_count / max(1, total), 2)

    indic_counts = {k: v for k, v in counts.items() if k != "en-IN"}
    if indic_counts and best_code == "en-IN":
        top_indic, top_indic_cnt = max(indic_counts.items(), key=lambda kv: kv[1])
        if top_indic_cnt >= 3:
            return top_indic, round(max(0.6, top_indic_cnt / total), 2)

    if confidence < 0.45:
        return None, confidence
    return best_code, confidence


def resolve_turn_language(
    utterance: str,
    current_language: Optional[str] = None,
    customer_preferred_language: Optional[str] = None,
) -> Dict[str, Optional[str] | float | bool]:
    """
    Determine the active response language for the current turn, supporting
    mid-call language switching and polite clarification when uncertain.
    """
    detected, confidence = detect_text_language(utterance)
    if detected:
        switched = bool(current_language and current_language != detected)
        return {
            "active_language": detected,
            "confidence": confidence,
            "switched": switched,
            "uncertain": False,
        }

    fallback = (
        current_language
        or (customer_preferred_language if customer_preferred_language in SUPPORTED_LANGUAGES else None)
    )
    return {
        "active_language": fallback,
        "confidence": confidence,
        "switched": False,
        "uncertain": fallback is None,
    }


def list_supported_languages() -> List[dict]:
    return [asdict(profile) for profile in SUPPORTED_LANGUAGES.values()]
