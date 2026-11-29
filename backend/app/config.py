from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", BASE_DIR.parent / ".env"), extra="ignore"
    )

    database_url: str = f"sqlite:///{(BASE_DIR / 'voice_exchange.db').as_posix()}"
    upload_dir: str = str(BASE_DIR / "uploads")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    # Use Gemini Live API for real-time streaming conversations
    use_gemini_live: bool = True
    ai_timeout_seconds: float = 15.0
    # Send a duplicate request when the first is this slow; the faster answer wins.
    ai_hedge_seconds: float = 3.0
    ai_max_retries: int = 1

    max_image_mb: float = 8.0
    max_video_mb: float = 60.0
    max_video_seconds: float = 60.0
    max_images_per_listing: int = 8

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Demo mode shows both sides' price limits in the negotiation room.
    demo_reveal_bounds: bool = True
    # One LLM call per offer adds ~1.5 s each, so templated messages are the default.
    negotiation_llm_messages: bool = False
    # Rewrites templated replies into natural speech; numbers are verified so facts cannot change.
    naturalize_replies: bool = True
    
    # Supported languages for multi-language support
    supported_languages: str = "en,hi"  # English, Hindi
    # Auto-translate listings to supported languages
    auto_translate_listings: bool = True

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def languages(self) -> list[str]:
        return [lang.strip() for lang in self.supported_languages.split(",") if lang.strip()]


settings = Settings()
