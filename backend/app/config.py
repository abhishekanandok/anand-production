"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = [REPO_ROOT / ".env", Path(".env")]


class Settings(BaseSettings):
    """Typed environment settings for AI Creator Studio."""

    model_config = SettingsConfigDict(
        env_file=[str(p) for p in ENV_FILES if p.exists()] or str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_env: str = "development"
    app_name: str = "AI Creator Studio"
    debug: bool = True
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_url: str = "http://localhost:3000"

    # Database (Cloud MongoDB Atlas)
    mongodb_uri: SecretStr | None = None
    mongodb_db_name: str = "ai_creator_studio"
    mongodb_timeout_ms: int = Field(default=5000, ge=500, le=60000)

    # Default AI Provider
    default_ai_provider: str = "gemini"

    # Task-specific providers & models
    text_provider: str = "gemini"
    text_model: str = "gemini-3.8-flash"

    research_provider: str = "gemini"
    research_model: str = "gemini-3.8-flash"

    structure_provider: str = "openai"
    structure_model: str = "gpt-4o-mini"

    image_provider: str = "gemini"
    image_model: str = "imagen-3.0-generate-002"

    # AI Video Clip Generation:
    #   gemini -> veo-2.0-generate-001 (requires GEMINI_API_KEY)
    #   runway -> gen4_turbo, gen3a_turbo (requires RUNWAY_API_KEY)
    video_provider: str = "gemini"
    video_model: str = "veo-2.0-generate-001"

    voice_provider: str = "elevenlabs"
    voice_model: str = "eleven_multilingual_v2"

    transcription_provider: str = "whisper"
    transcription_model: str = "whisper-1"
    lipsync_provider: str = ""
    lipsync_model: str = ""

    # Optional explicit fallbacks
    text_fallback_provider: str = ""
    text_fallback_model: str = ""
    research_fallback_provider: str = ""
    research_fallback_model: str = ""
    structure_fallback_provider: str = ""
    structure_fallback_model: str = ""

    # API Keys (server-side only)
    gemini_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    elevenlabs_api_key: SecretStr | None = None
    google_tts_api_key: SecretStr | None = None
    tavily_api_key: SecretStr | None = None
    runway_api_key: SecretStr | None = None
    lipsync_api_key: SecretStr | None = None
    openai_tts_model: str = "tts-1"

    # 3D Animation & Video Rendering
    blender_executable: str = ""
    blender_assets_dir: str = "assets/3d"
    ffmpeg_executable: str = "ffmpeg"
    video_output_dir: str = "storage/exports"
    remotion_dir: str = "remotion"
    remotion_max_repair_attempts: int = Field(default=2, ge=0, le=5)

    # Storage
    storage_root: str = "storage"
    max_upload_mb: int = Field(default=250, ge=1, le=5000)

    # Cost Control
    enable_cost_tracking: bool = True
    monthly_budget_usd: float = Field(default=50.0, ge=0.0)
    require_approval_before_expensive_generation: bool = True

    # Generation & Reliability Settings
    max_retries: int = Field(default=3, ge=0, le=10)
    request_timeout_seconds: int = Field(default=120, ge=5, le=1800)
    max_concurrent_generations: int = Field(default=2, ge=1, le=16)

    # Style Studio (reference learning)
    reference_analysis_concurrency: int = Field(default=6, ge=1, le=32)
    reference_full_video_timeout_seconds: int = Field(default=900, ge=60, le=3600)

    # Visual quality engine
    # off: images + camera motion only. ai_video_scenes: Veo for ai_video/character scenes.
    # hero_scenes: also the opening hook scene. all_image_scenes: every image scene becomes a clip.
    autopilot_ai_video_mode: str = "hero_scenes"
    cinematic_finishing_enabled: bool = True
    film_grain_strength: int = Field(default=7, ge=0, le=30)

    @field_validator(
        "default_ai_provider",
        "text_provider",
        "research_provider",
        "structure_provider",
        "image_provider",
        "video_provider",
        "voice_provider",
        "transcription_provider",
        "lipsync_provider",
        "text_fallback_provider",
        "research_fallback_provider",
        "structure_fallback_provider",
        mode="before",
    )
    @classmethod
    def _normalize_provider(cls, value: str | None) -> str:
        return (value or "").strip().lower()

    @property
    def storage_root_path(self) -> Path:
        path = Path(self.storage_root)
        return path if path.is_absolute() else (REPO_ROOT / path)

    @property
    def video_output_path(self) -> Path:
        path = Path(self.video_output_dir)
        return path if path.is_absolute() else (REPO_ROOT / path)

    @property
    def blender_assets_path(self) -> Path:
        path = Path(self.blender_assets_dir)
        return path if path.is_absolute() else (REPO_ROOT / path)

    @property
    def remotion_path(self) -> Path:
        path = Path(self.remotion_dir)
        return path if path.is_absolute() else (REPO_ROOT / path)

    def has_mongodb_uri(self) -> bool:
        return bool(self.mongodb_uri and self.mongodb_uri.get_secret_value().strip())

    def get_provider_api_key(self, provider: str) -> str | None:
        """Return secret value server-side only; never serialize this to API output."""
        mapping = {
            "gemini": self.gemini_api_key,
            "openai": self.openai_api_key,
            "openai_tts": self.openai_api_key,
            "whisper": self.openai_api_key,
            "openai_whisper": self.openai_api_key,
            "elevenlabs": self.elevenlabs_api_key,
            "google_tts": self.google_tts_api_key,
            "tavily": self.tavily_api_key,
            "runway": self.runway_api_key,
            "lipsync": self.lipsync_api_key,
        }
        secret = mapping.get(provider.lower())
        if not secret:
            return None
        val = secret.get_secret_value().strip()
        return val or None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
