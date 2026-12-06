from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "VoiceAI Call Management System"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api"
    PUBLIC_BASE_URL: str = "http://localhost:8000"

    SECRET_KEY: str = "dev-secret-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    DEFAULT_ADMIN_EMAIL: str = "admin@voicepulse.ai"
    DEFAULT_ADMIN_PASSWORD: str = "Admin@12345"
    DEFAULT_ADMIN_NAME: str = "System Administrator"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/voice_ai_call_agent"

    # Safety & Indian Regulatory Compliance
    ALLOW_LIVE_CALLS: bool = False
    REQUIRE_CALL_CONSENT: bool = True
    BLOCK_DND_NUMBERS: bool = True
    CALL_RATE_LIMIT_PER_MINUTE: int = 10
    ACTIVE_CALL_COOLDOWN_SECONDS: int = 60
    DEFAULT_COUNTRY_CODE: str = "IN"

    # Telephony
    TELEPHONY_PROVIDER: str = "mock"

    # Asterisk ARI (Open-Source Telephony / Local SIP Softphone)
    ASTERISK_ARI_URL: str = ""
    ASTERISK_ARI_USERNAME: str = ""
    ASTERISK_ARI_PASSWORD: str = ""
    ASTERISK_SIP_ENDPOINT: str = ""
    ASTERISK_APP_NAME: str = "voicepulse"
    ASTERISK_WEBHOOK_SECRET: str = ""
    ASTERISK_RTP_LISTEN_HOST: str = "0.0.0.0"
    ASTERISK_RTP_LISTEN_PORT: int = 40000
    ASTERISK_EXTERNAL_MEDIA_HOST: str = "192.168.65.254:40000"

    # Exotel
    EXOTEL_ACCOUNT_SID: str = ""
    EXOTEL_API_KEY: str = ""
    EXOTEL_API_TOKEN: str = ""
    EXOTEL_SUBDOMAIN: str = "api.in.exotel.com"
    EXOTEL_CALLER_ID: str = ""
    EXOTEL_WEBHOOK_SECRET: str = ""
    EXOTEL_RECORD_CALLS: bool = True
    EXOTEL_DEFAULT_SAMPLE_RATE: int = 16000

    # Lyzr AI
    LYZR_API_KEY: str = ""
    LYZR_AGENT_ID: str = ""
    LYZR_USER_ID: str = ""
    LYZR_BASE_URL: str = "https://agent-prod.studio.lyzr.ai"
    LYZR_VOICE_BASE_URL: str = "https://voice-livekit.studio.lyzr.ai"
    LYZR_SCHEDULER_BASE_URL: str = "https://scheduler.studio.lyzr.ai"
    LYZR_WEBHOOK_SECRET: str = ""

    # LiveKit SIP Trunking (for Direct Exotel vSIP <-> Lyzr LiveKit Voice Agent)
    LIVEKIT_URL: str = ""
    LIVEKIT_API_KEY: str = ""
    LIVEKIT_API_SECRET: str = ""
    LIVEKIT_SIP_TRUNK_ID: str = ""
    LIVEKIT_AGENT_NAME: str = ""

    # Call Reliability
    CALL_TIMEOUT_SECONDS: int = 1800

    # Multilingual Speech Configuration
    DEFAULT_LANGUAGE_MODE: str = "auto"
    SUPPORTED_LANGUAGES: str = "te-IN,en-IN,hi-IN,ta-IN,kn-IN,ml-IN"
    MULTILINGUAL_STT_PROVIDER: str = "sarvam"
    MULTILINGUAL_TTS_PROVIDER: str = "sarvam"

    # Local Speech & Hybrid AI Voice Pipeline (Phase 13.2)
    AI_VOICE_PROVIDER: str = "auto"  # auto | lyzr | local
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "llama3.2:3b"
    PIPER_MODEL_PATH: str = "models/piper/en_US-lessac-medium.onnx"
    WHISPER_MODEL_SIZE: str = "base"

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_asterisk_configured(self) -> bool:
        return bool(
            self.ASTERISK_ARI_URL
            and self.ASTERISK_ARI_USERNAME
            and self.ASTERISK_ARI_PASSWORD
            and self.ASTERISK_SIP_ENDPOINT
        )

    @property
    def is_exotel_configured(self) -> bool:
        return bool(
            self.EXOTEL_ACCOUNT_SID
            and self.EXOTEL_API_KEY
            and self.EXOTEL_API_TOKEN
            and self.EXOTEL_CALLER_ID
        )

    @property
    def is_lyzr_configured(self) -> bool:
        return bool(self.LYZR_API_KEY and self.LYZR_AGENT_ID)

    @property
    def is_livekit_sip_configured(self) -> bool:
        return bool(
            self.LIVEKIT_URL
            and self.LIVEKIT_API_KEY
            and self.LIVEKIT_API_SECRET
            and self.LIVEKIT_SIP_TRUNK_ID
        )

    @property
    def is_public_https_configured(self) -> bool:
        url = (self.PUBLIC_BASE_URL or "").strip().lower()
        return url.startswith("https://") and "localhost" not in url and "127.0.0.1" not in url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
