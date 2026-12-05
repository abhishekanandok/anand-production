"""Shared enums and helpers for AI Creator Studio."""

from datetime import UTC, datetime
from enum import StrEnum


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class ProjectCategory(StrEnum):
    MYSTERY = "Mystery"
    SCIENCE = "Science"
    TECHNOLOGY = "Technology"
    HISTORY = "History"
    INTERESTING_STORIES = "Interesting Stories"
    REAL_LIFE_STORIES = "Real-life Stories"
    OTHER = "Other"


class ProjectLanguage(StrEnum):
    HINGLISH = "Hinglish"
    HINDI = "Hindi"
    ENGLISH = "English"
    BHOJPURI = "Bhojpuri"


class ContentStyle(StrEnum):
    DOCUMENTARY = "Documentary"
    CINEMATIC_STORYTELLING = "Cinematic storytelling"
    EDUCATIONAL_EXPLANATION = "Educational explanation"
    MYSTERY_NARRATION = "Mystery narration"
    ANIMATED_STORYTELLING = "Animated storytelling"
    COMEDY_ENTERTAINMENT = "Comedy and entertainment"


class NarrationPreference(StrEnum):
    MALE = "Male"
    FEMALE = "Female"
    MULTIPLE_SPEAKERS = "Multiple speakers"


class OutputFormat(StrEnum):
    YOUTUBE_16_9 = "YouTube 16:9"
    SHORTS_9_16 = "Shorts 9:16"
    REELS_9_16 = "Reels 9:16"
    SQUARE_1_1 = "Square 1:1"


class ProductionMode(StrEnum):
    DOCUMENTARY = "documentary"
    MOTION_GRAPHICS = "motion_graphics"
    CINEMATIC_AI = "cinematic_ai"
    AUDIO_TO_VIDEO = "audio_to_video"


class PipelineStatus(StrEnum):
    DRAFT = "draft"
    RESEARCHING = "researching"
    SCRIPTING = "scripting"
    GENERATING_VOICE = "generating_voice"
    ALIGNING_AUDIO = "aligning_audio"
    STORYBOARDING = "storyboarding"
    AWAITING_APPROVAL = "awaiting_approval"
    GENERATING_VISUALS = "generating_visuals"
    COMPOSING = "composing"
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProductionStage(StrEnum):
    RESEARCH = "research"
    SCRIPT = "script"
    CHARACTERS = "characters"
    STORYBOARD = "storyboard"
    ASSETS = "assets"
    AUDIO = "audio"
    TIMELINE = "timeline"
    RENDER = "render"
    SHORTS = "shorts"
    METADATA = "metadata"
    COMPLETED = "completed"


class GenerationStatus(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    RUNNING = "running"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AssetType(StrEnum):
    IMAGE = "image"
    VIDEO_CLIP = "video_clip"
    BLENDER_RENDER = "blender_render"
    MOTION_GRAPHICS = "motion_graphics"
    CHARACTER_REFERENCE = "character_reference"
    BACKGROUND = "background"
    DIAGRAM = "diagram"
    LOGO = "logo"
    REACTION = "reaction"
    AUDIO = "audio"
    USER_REFERENCE = "user_reference"  # creator-supplied reference image for a video


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class TaskType(StrEnum):
    TEXT = "text"
    RESEARCH = "research"
    STRUCTURE = "structure"
    IMAGE = "image"
    VIDEO = "video"
    VOICE = "voice"
    TRANSCRIPTION = "transcription"


DURATION_PRESETS_SECONDS: dict[str, int] = {
    "1 minute": 60,
    "3 minutes": 180,
    "5 minutes": 300,
    "8 minutes": 480,
    "10 minutes": 600,
    "15 minutes": 900,
}
