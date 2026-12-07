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

    structure_provider: str = "gemini"
    structure_model: str = "gemini-3.8-flash"

    image_provider: str = "gemini"
    image_model: str = "gemini-nano-banana-2.1"

    # AI video: Gemini Omni (Interactions API) - animated clips with motion, lip-sync & audio.
    video_provider: str = "gemini"
    video_model: str = "gemini-omni-1.2-flash"

    # Background music: Lyria (Interactions API, v1beta).
    music_provider: str = "gemini"
    music_model: str = "lyria-3-clip-preview"

    voice_provider: str = "gemini"
    voice_model: str = "gemini-3.8-flash-tts"

    transcription_provider: str = "gemini"
    transcription_model: str = "gemini-3.5-flash-lite"
    lipsync_provider: str = ""
    lipsync_model: str = ""

    # Optional explicit fallbacks
    text_fallback_provider: str = ""
    text_fallback_model: str = ""
    research_fallback_provider: str = ""
    research_fallback_model: str = ""
    structure_fallback_provider: str = ""
    structure_fallback_model: str = ""

    # Gemini model fallback chains (tried in order after the primary model keeps failing;
    # each model gets exponential-backoff retries first). JSON lists in .env.
    # Every model below answered a real probe with this project's Tier 1 key (Dec 2026); the
    # order is quality first, then the models with the most daily quota. A model out of daily
    # quota is skipped until Google resets it (see providers/resilience.py QuotaBook).
    text_fallback_models: list[str] = [
        "gemini-4-carbon",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-4-neon",
        "gemini-4-hydrogen",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]
    voice_fallback_models: list[str] = [
        "gemini-3.8-flash-lite-tts",
        "gemini-3.1-flash-tts-preview",
        "gemini-2.5-flash-preview-tts",
        "gemini-2.5-pro-preview-tts",
    ]
    image_fallback_models: list[str] = [
        "gemini-3.1-flash-image",
        "gemini-3-pro-image",
        "gemini-2.5-flash-image",
        "gemini-3.1-flash-lite-image",
    ]
    video_fallback_models: list[str] = ["gemini-omni-1.1-flash", "gemini-omni-flash-preview"]
    music_fallback_models: list[str] = ["lyria-3-pro-preview"]
    transcription_fallback_models: list[str] = [
        "gemini-3.6-flash",
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
    ]

    # API Keys (server-side only)
    gemini_api_key: SecretStr | None = None
    google_tts_api_key: SecretStr | None = None
    lipsync_api_key: SecretStr | None = None

    # 3D Animation & Video Rendering
    blender_executable: str = ""
    blender_assets_dir: str = "assets/3d"
    ffmpeg_executable: str = "ffmpeg"
    # Voice cloning (Google Cloud TTS Chirp 3 Instant Custom Voice). Needs a Google Cloud project
    # allow-listed for the feature and service-account credentials; the Gemini key is not enough.
    google_cloud_project: str | None = None
    google_application_credentials: str | None = None
    video_output_dir: str = "storage/exports"
    remotion_dir: str = "remotion"
    remotion_max_repair_attempts: int = Field(default=2, ge=0, le=5)

    # Storage
    storage_root: str = "storage"
    max_upload_mb: int = Field(default=250, ge=1, le=5000)

    # Cost Control
    enable_cost_tracking: bool = True
    monthly_budget_usd: float = Field(default=0.0, ge=0.0)  # 0 = no monthly limit
    require_approval_before_expensive_generation: bool = True

    # Generation & Reliability Settings
    max_retries: int = Field(default=3, ge=0, le=10)
    request_timeout_seconds: int = Field(default=120, ge=5, le=1800)
    max_concurrent_generations: int = Field(default=2, ge=1, le=16)

    # Visual quality engine
    # off: images + camera motion. ai_video_scenes / hero_scenes / all_image_scenes: legacy
    # per-scene modes.
    # all_scenes: every shot becomes an AI-video clip (character sheet -> keyframe -> Omni clip).
    autopilot_ai_video_mode: str = "all_scenes"
    scene_production_concurrency: int = Field(default=8, ge=1, le=24)
    # Burn word-by-word captions (highlighted from our own voice alignment) into autopilot
    # renders, and add synthesized attention sound effects.
    # Pause autopilot after the shot plan so a human can approve it or send feedback before any
    # expensive generation (keyframes, video clips, music). Per project: `review_storyboard`.
    autopilot_storyboard_review: bool = True
    autopilot_burn_captions: bool = True
    autopilot_sound_effects: bool = True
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
            # Google Cloud TTS needs its own credential (it rejects Gemini API keys).
            "google_tts": self.google_tts_api_key,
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
