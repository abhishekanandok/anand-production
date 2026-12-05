"""Built-in starter Creative Skills grounded in verified Remotion, Blender, and FFmpeg templates."""

from __future__ import annotations

from typing import Any

from app.database import DatabaseBackend
from app.repositories.skill_repo import SkillRepository
from app.schemas.skill import SkillValidationStatus
from app.services.builtin_style_skills import BUILTIN_STYLE_SKILLS
from app.services.style_context import normalize_style_fields

BUILTIN_CREATIVE_SKILLS_BASE: tuple[dict[str, Any], ...] = (
    {
        "id": "builtin-skill-documentary-kenburns",
        "skill_id": "builtin-skill-documentary-kenburns",
        "name": "Viral Documentary Storytelling & Ken Burns Pacing",
        "description": (
            "Documentary narration structure pairing high-contrast historical/science stills "
            "with slow Ken Burns camera motion, crisp cross-dissolves, and word-synced captions."
        ),
        "visual_style": "Moody editorial documentary with rich contrast, warm highlights, and archival clarity.",
        "camera_language": (
            "Alternate subtle push_in on key subject beats, pan_left/pan_right reveals on wide scenes, "
            "and zoom_out establishing shots every 4-6 seconds."
        ),
        "composition_rules": [
            "Keep focal subject inside center-left or rule-of-thirds intersection leaving clean lower-third caption space.",
            "Reset visual energy every 4-5 seconds via camera motion or new scene cut.",
        ],
        "lighting_rules": [
            "Directional key lighting with soft rim separation to keep foreground readable under captions.",
        ],
        "animation_techniques": [
            "FFmpeg smooth zoompan Ken Burns presets (push_in, zoom_out, pan_left, pan_right, tilt_up).",
        ],
        "motion_graphics_techniques": [
            "Kinetic title callouts and chronological timeline cards for dates and milestones.",
        ],
        "transition_rules": [
            "Use FFmpeg xfade crossfade between narrative beats and hard cuts on shock reveals.",
        ],
        "editing_rhythm": "Fast 3-5 second visual cadence matching spoken emphasis without static holds.",
        "audio_design_principles": [
            "Duck ambient score under narration while keeping clean LUFS loudness normalization.",
        ],
        "reusable_prompts": [
            "Dramatic editorial illustration, shallow depth of field, warm directional light, crisp textures, clean lower third framing.",
        ],
        "example_scenes": [
            "Opening 0-5s pattern-interrupt mystery visual with punchy historical hook.",
        ],
        "remotion_templates": ["kinetic_text", "timeline"],
        "blender_templates": ["historical_environment"],
        "observed_characteristics": [
            "Continuous slow zoom/pan prevents motionless stills during long narration.",
            "Word-highlighted lower-third subtitles reinforce viewer retention.",
        ],
        "inferred_techniques": [
            "Combining archival stillness with smooth zoompan creates film-like parallax depth.",
        ],
        "verified_methods": [
            "SubprocessFFmpegEngine Ken Burns presets + xfade transitions + audio normalization.",
            "Remotion KineticTitleTemplate & TimelineTemplate via DynamicSceneHost.",
        ],
        "confidence": 0.92,
        "validation_status": SkillValidationStatus.APPROVED.value,
        "source_references": [
            {"reference_id": "builtin", "reference_name": "Built-in Studio Documentary Engine"}
        ],
        "feedback_notes": [
            "Seeded default documentary skill backed by verified FFmpeg/Remotion primitives."
        ],
    },
    {
        "id": "builtin-skill-motion-graphics-explainer",
        "skill_id": "builtin-skill-motion-graphics-explainer",
        "name": "Kinetic Motion Graphics & Data Explainer",
        "description": (
            "Crisp animated infographics, charts, and node diagrams driven by spring physics, "
            "ambient atmosphere gradients, and word-synchronized captions in Remotion."
        ),
        "visual_style": "Clean dark-glass or vibrant editorial canvas with high-legibility accent typography.",
        "camera_language": "Smooth Remotion CameraRig drift paired with staggered spring card entrances.",
        "composition_rules": [
            "Limit each motion scene to 1 headline, 1 subheadline, and up to 4 scannable cards or flow nodes.",
            "Anchor primary data visuals in top 75% of canvas above word-synced captions.",
        ],
        "lighting_rules": [
            "Use subtle glowing AtmosphereLayer radial gradients aligned to primary accent color.",
        ],
        "animation_techniques": [
            "Remotion spring({ damping: 16, stiffness: 120 }) staggered card and node entrances.",
        ],
        "motion_graphics_techniques": [
            "Diagram flow nodes, animated bar/metric charts, and kinetic KPI callouts.",
        ],
        "transition_rules": [
            "Match transition rhythm to data reveal beats.",
        ],
        "editing_rhythm": "Snappy 0.3s-0.5s staggered element reveals synchronized to key spoken stats.",
        "audio_design_principles": [
            "Leave micro-pause (150ms) around key numerical reveals for visual digestion.",
        ],
        "reusable_prompts": [
            "Structured explainer beat with headline, metric items, and clean contrast hierarchy.",
        ],
        "example_scenes": [
            "Cause-and-effect flowchart comparing myth vs historical record.",
        ],
        "remotion_templates": ["kinetic_text", "infographic", "diagram", "chart"],
        "blender_templates": ["abstract_data_viz"],
        "observed_characteristics": [
            "Spring-based stagger prevents abrupt static text overlays.",
        ],
        "inferred_techniques": [
            "Grouping facts into 2-4 visual cards improves viewer comprehension at 1.2x speed.",
        ],
        "verified_methods": [
            "Remotion DynamicSceneHost: KineticTitleTemplate, DiagramFlowTemplate, DataChartTemplate.",
            "Remotion SceneMotionPrimitives: AtmosphereLayer, CameraRig, WordSyncCaptions.",
        ],
        "confidence": 0.94,
        "validation_status": SkillValidationStatus.APPROVED.value,
        "source_references": [
            {"reference_id": "builtin", "reference_name": "Built-in Remotion Motion System"}
        ],
        "feedback_notes": ["Seeded motion graphics skill mapped directly to Remotion components."],
    },
    {
        "id": "builtin-skill-blender-3d-reconstruction",
        "skill_id": "builtin-skill-blender-3d-reconstruction",
        "name": "Blender 3D Science, Space & Historical Reconstruction",
        "description": (
            "Procedural 3D visual storytelling using Blender Python scene templates for labs, "
            "historical sets, abstract data geometry, and cosmic environments."
        ),
        "visual_style": "Volumetric 3D cinema renders with dramatic rim lights and controlled depth cues.",
        "camera_language": "Slow orbital or dolly-in 3D camera trajectories emphasizing scale and spatial depth.",
        "composition_rules": [
            "Keep hero 3D object centered or slightly offset with foreground/background parallax layers.",
        ],
        "lighting_rules": [
            "Three-point + colored accent rim lighting inside procedural bpy scenes.",
        ],
        "animation_techniques": [
            "Procedural keyframed camera & object motion via common_bpy helpers.",
        ],
        "motion_graphics_techniques": [
            "Hybrid overlay captions over rendered 3D MP4 shots.",
        ],
        "transition_rules": [
            "Crossfade cleanly between 3D shots and explanatory overlays.",
        ],
        "editing_rhythm": "Measured 4-6 second orbital reveals letting viewers absorb 3D environment detail.",
        "audio_design_principles": [
            "Deep atmospheric bed under narration to amplify spatial scale.",
        ],
        "reusable_prompts": [
            "Procedural 3D scene focused on tangible apparatus, environment lighting, and camera flythrough.",
        ],
        "example_scenes": [
            "3D apothecary lab / science reconstruction before modern commercialization.",
        ],
        "remotion_templates": ["kinetic_text"],
        "blender_templates": [
            "science_lab",
            "historical_environment",
            "abstract_data_viz",
            "space_environment",
            "black_hole",
            "character_stage",
        ],
        "observed_characteristics": [
            "Consistent geometry lighting eliminates AI morphing artifacts across technical scenes.",
        ],
        "inferred_techniques": [
            "Combining Blender structural shots with AI hero illustrations elevates production value.",
        ],
        "verified_methods": [
            "SubprocessBlenderRunner procedural templates in assets/3d/templates/*.py.",
        ],
        "confidence": 0.9,
        "validation_status": SkillValidationStatus.APPROVED.value,
        "source_references": [
            {"reference_id": "builtin", "reference_name": "Built-in Blender 3D Template Library"}
        ],
        "feedback_notes": ["Seeded 3D skill backed by 6 Blender template scripts."],
    },
    {
        "id": "builtin-skill-multi-speaker-voice",
        "skill_id": "builtin-skill-multi-speaker-voice",
        "name": "Multi-Speaker Hinglish/English Conversational Narrative",
        "description": (
            "Natural multi-voice pacing using Gemini prebuilt expressive voices, concise spoken "
            "beats, and per-word forced audio alignment for frame-accurate subtitle timing."
        ),
        "visual_style": "Dialogue-driven rhythm alternating speaker reactions and visual cutaways.",
        "camera_language": "Cut on speaker changes or key rhetorical questions to maintain conversational momentum.",
        "composition_rules": [
            "Keep spoken segments crisp (1-3 punchy sentences per dialogue beat) so subtitles never crowd the frame.",
        ],
        "lighting_rules": [
            "Consistent contrast between speaker shots and cutaway explainers.",
        ],
        "animation_techniques": [
            "Trigger motion-card or Ken Burns accents directly on aligned word timestamps.",
        ],
        "motion_graphics_techniques": [
            "Active word highlighting in WordSyncCaptions and stylized .ass subtitles.",
        ],
        "transition_rules": [
            "Tight audio J-cuts and clean transitions across speaker handoffs.",
        ],
        "editing_rhythm": "Conversational call-and-response cadence keeping average turn under 6 seconds.",
        "audio_design_principles": [
            "Pair Gemini 3.8 Flash TTS prebuilt voices with Gemini 3.5 Flash Lite word-level timing alignment.",
            "Keep voice mix primary at clear speech presence while ducking background music.",
        ],
        "reusable_prompts": [
            "Write natural conversational Hinglish/English narration with curiosity hooks and zero robotic filler.",
        ],
        "example_scenes": [
            "Co-host skepticism countered immediately by primary narrator with archival proof.",
        ],
        "remotion_templates": ["kinetic_text", "ui_demo"],
        "blender_templates": ["character_stage"],
        "observed_characteristics": [
            "Word-level timings ensure captions highlight exact syllables on beat.",
        ],
        "inferred_techniques": [
            "Two distinct voices prevent viewer fatigue in 5-10 minute explainers.",
        ],
        "verified_methods": [
            "GeminiVoiceAdapter (gemini-3.8-flash-tts) + GeminiTranscriptionAdapter (gemini-3.5-flash-lite).",
        ],
        "confidence": 0.91,
        "validation_status": SkillValidationStatus.APPROVED.value,
        "source_references": [
            {
                "reference_id": "builtin",
                "reference_name": "Built-in Gemini Audio & Alignment Engine",
            }
        ],
        "feedback_notes": ["Seeded voice & subtitle timing skill."],
    },
    {
        "id": "builtin-skill-retention-hook-ui",
        "skill_id": "builtin-skill-retention-hook-ui",
        "name": "YouTube Retention Hook, Timeline & Map Spotlight",
        "description": (
            "First-5-second curiosity gap hook design paired with geographic/historical map "
            "spotlights, chronological timelines, and crisp UI/patent proof callouts."
        ),
        "visual_style": "High-clarity contrast highlights directing eye focus to dates, locations, and proof cards.",
        "camera_language": "Immediate opening hook zoom_in, followed by structured timeline/map progression.",
        "composition_rules": [
            "Show proof artifact, date, or map pin within 0.5 seconds of narrator naming it.",
        ],
        "lighting_rules": [
            "Darken surrounding canvas slightly to pop bright accent callouts (#fe6e58 / warm amber).",
        ],
        "animation_techniques": [
            "Animated timeline progression and spotlight pan/scale transitions.",
        ],
        "motion_graphics_techniques": [
            "Timeline milestones, map spotlights, and interactive-style UI/document proof panels.",
        ],
        "transition_rules": [
            "Punchy direct cuts during hook; smooth timeline sweeps during chronological segments.",
        ],
        "editing_rhythm": "High-energy 2-4s opening hook cadence transitioning into steady storytelling flow.",
        "audio_design_principles": [
            "Place curiosity question or surprising twist in the very first sentence before channel intro.",
        ],
        "reusable_prompts": [
            "Highlight verifiable dates, patent claims, and geographic origins cleanly.",
        ],
        "example_scenes": [
            "1830s Ohio/New York patent map spotlight leading into modern supermarket aisle contrast.",
        ],
        "remotion_templates": ["timeline", "map", "ui_demo"],
        "blender_templates": ["historical_environment", "abstract_data_viz"],
        "observed_characteristics": [
            "Opening with a counter-intuitive claim boosts early audience retention.",
        ],
        "inferred_techniques": [
            "Pairing dates/places with TimelineTemplate and MapSpotlightTemplate grounds story credibility.",
        ],
        "verified_methods": [
            "Remotion TimelineTemplate, MapSpotlightTemplate, and UiDemoTemplate.",
        ],
        "confidence": 0.93,
        "validation_status": SkillValidationStatus.APPROVED.value,
        "source_references": [
            {"reference_id": "builtin", "reference_name": "Built-in Retention & Story Proof Kit"}
        ],
        "feedback_notes": ["Seeded retention & historical/product proof skill."],
    },
)


BUILTIN_CREATIVE_SKILLS: tuple[dict[str, Any], ...] = (
    *BUILTIN_CREATIVE_SKILLS_BASE,
    *BUILTIN_STYLE_SKILLS,
)

# Fields a creator or the learning loop owns; a built-in refresh must never overwrite them.
_PRESERVED_ON_REFRESH = frozenset(
    {"learned_lessons", "usage_count", "validation_status", "feedback_notes", "created_at"}
)


async def seed_builtin_skills(db: DatabaseBackend) -> int:
    """Idempotently seed built-in skills; refresh ones whose builtin_revision increased.

    Returns how many skills were newly inserted.
    """
    repo = SkillRepository(db)
    skills_col = db.collection("creative_skills")
    inserted = 0
    for item in BUILTIN_CREATIVE_SKILLS:
        fields = normalize_style_fields(dict(item))
        existing = await skills_col.find_one({"id": item["id"]})
        if existing is None:
            await repo.create_skill(fields, change_note="Seeded built-in starter studio skill")
            inserted += 1
            continue
        new_rev = int(item.get("builtin_revision") or 1)
        stored_rev = existing.get("builtin_revision")
        if int(stored_rev if stored_rev is not None else 1) < new_rev:
            updates = {
                k: v
                for k, v in fields.items()
                if k not in _PRESERVED_ON_REFRESH and k not in {"id", "skill_id", "version"}
            }
            await repo.update_skill(
                item["id"],
                updates,
                bump_version=True,
                change_note=f"Refreshed built-in skill to revision {new_rev}",
            )
    return inserted
