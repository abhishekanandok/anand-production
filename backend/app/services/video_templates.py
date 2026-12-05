"""Built-in video templates: the recipe each new video is produced with.

A template bundles four things the whole pipeline reads:

* a visual **style** (a built-in style skill: medium, look, voice, pacing, grade);
* an **engine** that decides how shots are made (AI-animated clips, code-animated motion
  graphics, or a mix);
* the **craft skills** (vendored motion-design SKILL.md files) injected into the script,
  storyboard and motion-graphics writers;
* defaults for format and length.

To add a template: append a `_T(...)` entry. Skill ids are `<pack>/<skill>` folders under
`assets/motion-skills/iart-ai/`; unknown ids are ignored (see `motion_skills.py`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.exceptions import NotFoundError
from app.schemas.video_template import TemplateEngine, TemplateSkillRef, VideoTemplateResponse
from app.services.motion_skills import craft_brief, get_skill


@dataclass(frozen=True)
class VideoTemplate:
    id: str
    name: str
    tagline: str
    description: str
    category: str
    engine: TemplateEngine
    style_skill_id: str | None
    craft_skill_ids: tuple[str, ...]
    shot_mix: str
    motion_graphics_kinds: tuple[str, ...] = ()
    default_format: str = "Shorts 9:16"
    default_seconds: int = 60
    example_topics: tuple[str, ...] = field(default_factory=tuple)
    accent: str = "#fe6e58"
    # Fraction of the normal spoken-word budget (1.0 = narrated video; slapstick is ~0.3, so
    # most of the runtime is silent action carried by the score).
    speech_density: float = 1.0
    # Extra direction for AI casting and for splitting the script into dialogue lines.
    casting_brief: str = ""
    dialogue_brief: str = ""

    def craft(self, *, budget_chars: int = 14000) -> str:
        return craft_brief(list(self.craft_skill_ids), budget_chars=budget_chars)

    def motion_graphics_craft(self, *, budget_chars: int = 9000) -> str:
        """Craft for the code-animated motion-graphics writer (typography/data/maps/etc.)."""
        mg = [s for s in self.craft_skill_ids if s.split("/")[0] in _MG_PACKS] + [
            "motion-design-skills/animation-principles",
            "motion-design-skills/remotion-video",
        ]
        seen: list[str] = []
        for s in mg:
            if s not in seen:
                seen.append(s)
        return craft_brief(seen, budget_chars=budget_chars)

    def to_response(self) -> VideoTemplateResponse:
        refs = []
        for sid in self.craft_skill_ids:
            sk = get_skill(sid)
            if sk:
                refs.append(
                    TemplateSkillRef(id=sid, name=sk.name, description=sk.description[:240])
                )
        return VideoTemplateResponse(
            id=self.id,
            name=self.name,
            tagline=self.tagline,
            description=self.description,
            category=self.category,
            engine=self.engine,
            default_format=self.default_format,
            default_seconds=self.default_seconds,
            style_skill_id=self.style_skill_id,
            shot_mix=self.shot_mix,
            motion_graphics_kinds=list(self.motion_graphics_kinds),
            craft_skills=refs,
            example_topics=list(self.example_topics),
            accent=self.accent,
        )


_MG_PACKS = frozenset(
    {
        "kinetic-typography-skills",
        "data-animation-skills",
        "map-animation-skills",
        "text-message-video-skills",
        "explainer-video-skills",
        "tiktok-video-skills",
        "youtube-video-skills",
        "ad-video-skills",
        "ecommerce-video-skills",
        "lower-thirds-skills",
    }
)

_T = VideoTemplate

TEMPLATES: tuple[VideoTemplate, ...] = (
    _T(
        id="talking-cartoon-story",
        name="Talking Cartoon Story",
        tagline="3D cartoon characters act out the topic and talk on camera.",
        description=(
            "Original Pixar-style characters (and the subject itself as a character) discuss "
            "the topic with lip-synced dialogue. Best for kids, families and fun facts."
        ),
        category="Story",
        engine="ai_video",
        style_skill_id="builtin-style-talking-cartoon",
        craft_skill_ids=(
            "tiktok-video-skills/short-form-video",
            "motion-design-skills/animation-principles",
            "motion-design-skills/shot-composition",
        ),
        shot_mix="Every shot is an animated clip; most shots show the speaking character, about a third show the subject in action.",
        default_seconds=45,
        example_topics=("Why do cats always land on their feet?", "How do volcanoes work?"),
        accent="#f59e0b",
    ),
    _T(
        id="slapstick-chase-cartoon",
        name="Slapstick Chase Cartoon",
        tagline="A cat-and-mouse style rivalry: original duo, escalating gags, almost no words.",
        description=(
            "Classic 2D theatrical slapstick. A proud hunter keeps trying to catch a clever "
            "little trickster in a world built from your topic; every plan backfires, the gags "
            "escalate, and the topic itself powers the comedy. Mostly silent action with "
            "exclamations, held reactions and a score that follows every move. Original "
            "characters every time."
        ),
        category="Story",
        engine="ai_video",
        style_skill_id="builtin-style-slapstick-chase",
        craft_skill_ids=(
            "cartoon-comedy-skills/slapstick-chase-story",
            "cartoon-comedy-skills/cartoon-comic-timing",
        ),
        shot_mix=(
            "Every shot is an animated clip of ONE gag beat (anticipation, action, held "
            "reaction): locked wides for gags and contraptions, close-ups for takes, side-on "
            "tracking for chases."
        ),
        default_seconds=45,
        example_topics=(
            "Why is ice slippery?",
            "How do magnets work?",
            "Why do we sneeze?",
            "Monsoon in Mumbai",
        ),
        accent="#22c55e",
        speech_density=0.3,
        casting_brief=(
            "This is a slapstick chase cartoon. Cast an ORIGINAL rival duo: a bigger, proud, "
            "scheming HUNTER and a small, quick, cheeky TRICKSTER (animals or topic objects in a "
            "fresh species pairing that fits the topic; never a grey-blue cat with a brown "
            "mouse, never existing cartoon characters). Optionally ONE more: a sleepy enforcer "
            "or an innocent wildcard, or an off-camera narrator only if the topic needs facts "
            "explained. Give each a signature accessory and bright distinct colours."
        ),
        dialogue_brief=(
            "SLAPSTICK TIMING: lines are short exclamations, gasps, one-word reactions or a "
            "smug one-liner (1-6 words). After a line that is followed by physical action (a "
            "lunge, a fall, a chase, a contraption firing) set pause_after_ms between 1500 and "
            "4500: the gag plays silently in that pause. Use 300-600 only between quick "
            "back-and-forth lines."
        ),
    ),
    _T(
        id="viral-shorts-explainer",
        name="Viral Shorts Explainer",
        tagline="Hook in 1 second, a new visual every 2 seconds, punchy type.",
        description=(
            "Retention-engineered vertical short: an open-loop hook, fast AI clips of the "
            "subject, and kinetic-typography cards for the key words and numbers."
        ),
        category="Shorts",
        engine="hybrid",
        style_skill_id="builtin-style-retention-shorts",
        craft_skill_ids=(
            "tiktok-video-skills/short-form-video",
            "kinetic-typography-skills/kinetic-typography",
            "explainer-video-skills/explainer-video",
            "motion-design-skills/beat-sync-editing",
        ),
        shot_mix="About 70% AI clips of the subject; about 30% kinetic-typography cards for the hook line, key words and numbers.",
        motion_graphics_kinds=("kinetic typography hook card", "big number reveal"),
        default_seconds=30,
        example_topics=("You've been brushing your teeth wrong", "The 3-second rule is a lie"),
        accent="#ef4444",
    ),
    _T(
        id="cinematic-documentary",
        name="Cinematic Documentary",
        tagline="Moody, photoreal storytelling about people and history.",
        description=(
            "Hidden-history style: photoreal period objects and places, warm low-key light, "
            "slow camera moves and stamped reveals."
        ),
        category="Documentary",
        engine="ai_video",
        style_skill_id="builtin-style-object-documentary",
        craft_skill_ids=(
            "motion-design-skills/shot-composition",
            "motion-design-skills/motion-art-direction",
            "motion-design-skills/color-motion",
            "explainer-video-skills/explainer-video",
        ),
        shot_mix="Every shot is a cinematic AI clip; no on-camera dialogue, a narrator tells the story.",
        default_format="YouTube 16:9",
        default_seconds=90,
        example_topics=(
            "The woman IBM fired who changed every chip",
            "The forgotten inventor of the TV",
        ),
        accent="#b45309",
    ),
    _T(
        id="animated-explainer-2d",
        name="2D Animated Explainer",
        tagline="Flat vector characters plus diagrams that build as you talk.",
        description=(
            "Classic explainer: friendly 2D characters introduce the problem, then animated "
            "diagrams and icons build the explanation step by step."
        ),
        category="Education",
        engine="hybrid",
        style_skill_id="builtin-style-flat-2d-explainer",
        craft_skill_ids=(
            "explainer-video-skills/explainer-video",
            "explainer-video-skills/diagram-animation",
            "explainer-video-skills/whiteboard-animation",
            "explainer-video-skills/isometric-animation",
            "motion-design-skills/animation-principles",
        ),
        shot_mix="About half AI clips of the characters and situations; half code-animated diagrams, icons and step builds.",
        motion_graphics_kinds=("diagram build", "step-by-step process", "icon grid"),
        default_seconds=60,
        example_topics=("How does the internet reach your phone?", "What is compound interest?"),
        accent="#6366f1",
    ),
    _T(
        id="data-story",
        name="Data Story",
        tagline="Animated charts and big numbers that make data feel real.",
        description=(
            "Data-journalism format: the story is carried by animated charts, counters and "
            "comparisons, with short real-world inserts between data beats."
        ),
        category="Data",
        engine="hybrid",
        style_skill_id="builtin-style-data-story",
        craft_skill_ids=(
            "data-animation-skills/chart-animation",
            "data-animation-skills/animated-infographic",
            "data-animation-skills/presentation-video",
            "kinetic-typography-skills/kinetic-typography",
        ),
        shot_mix="About 70% code-animated charts, counters and comparison cards; about 30% AI clips that show what the numbers mean.",
        motion_graphics_kinds=(
            "bar chart race",
            "line chart",
            "big number counter",
            "comparison split",
        ),
        default_format="YouTube 16:9",
        default_seconds=60,
        example_topics=("How India's UPI took over payments", "The real cost of a cup of coffee"),
        accent="#0ea5e9",
    ),
    _T(
        id="map-history-explainer",
        name="Map & History Explainer",
        tagline="Editorial maps, routes and timelines for history and geography.",
        description=(
            "Vox-style editorial maps: routes draw on, regions highlight and timelines move, "
            "intercut with archival-style AI scenes."
        ),
        category="Education",
        engine="hybrid",
        style_skill_id="builtin-style-archival-collage",
        craft_skill_ids=(
            "map-animation-skills/map-animation",
            "explainer-video-skills/explainer-video",
            "data-animation-skills/animated-infographic",
        ),
        shot_mix="About half code-animated maps and timelines; half archival-collage AI clips of people and places.",
        motion_graphics_kinds=("map with route draw-on", "region highlight", "timeline"),
        default_format="YouTube 16:9",
        default_seconds=90,
        example_topics=("How the Silk Road worked", "Why India and Pakistan split in 1947"),
        accent="#a16207",
    ),
    _T(
        id="kinetic-typography",
        name="Kinetic Typography",
        tagline="Words are the visuals: animated type synced to the voice.",
        description=(
            "Quote, motivational and lyric-style videos where expressive animated typography "
            "carries every beat, cut to the rhythm of the voice and music."
        ),
        category="Shorts",
        engine="motion_graphics",
        style_skill_id="builtin-style-bold-kinetic-type",
        craft_skill_ids=(
            "kinetic-typography-skills/kinetic-typography",
            "motion-design-skills/beat-sync-editing",
            "motion-design-skills/color-motion",
            "motion-design-skills/motion-background",
        ),
        shot_mix="Every shot is code-animated typography: one phrase per shot, strongest word emphasised.",
        motion_graphics_kinds=("kinetic headline", "word-by-word reveal", "quote card"),
        default_seconds=30,
        example_topics=("5 rules for deep work", "Why discipline beats motivation"),
        accent="#22c55e",
    ),
    _T(
        id="product-ad",
        name="Product Ad / Launch",
        tagline="Premium launch film: hero reveals, benefits, clear call to action.",
        description=(
            "Brand ad structure: problem, hero product reveal, three benefits, social proof and "
            "an end card, with premium studio-lit AI shots and crisp motion type."
        ),
        category="Marketing",
        engine="hybrid",
        style_skill_id="builtin-style-premium-tech",
        craft_skill_ids=(
            "ad-video-skills/ad-creative-video",
            "ad-video-skills/launch-video",
            "ecommerce-video-skills/product-demo-video",
            "ecommerce-video-skills/promo-video",
            "motion-design-skills/logo-animation",
        ),
        shot_mix="About 70% premium AI product and lifestyle shots; about 30% motion-type benefit cards and an end card.",
        motion_graphics_kinds=("benefit callout card", "price/offer card", "end card with CTA"),
        default_seconds=30,
        example_topics=("Launch of a smart water bottle", "Our new budgeting app"),
        accent="#111827",
    ),
    _T(
        id="text-message-story",
        name="Text-Message Story",
        tagline="A story told through an animated chat conversation.",
        description=(
            "Viral chat-story format: messages pop in with typing indicators and reactions, "
            "building tension to a twist."
        ),
        category="Shorts",
        engine="motion_graphics",
        style_skill_id=None,
        craft_skill_ids=(
            "text-message-video-skills/text-message-animation",
            "tiktok-video-skills/short-form-video",
        ),
        shot_mix="Every shot is a code-animated phone chat screen; each shot adds one or two messages.",
        motion_graphics_kinds=("chat conversation", "typing indicator", "reaction pop"),
        default_seconds=45,
        example_topics=(
            "My landlord texted me at 3 AM",
            "The wrong-number text that changed my life",
        ),
        accent="#10b981",
    ),
    _T(
        id="mystery-true-story",
        name="Mystery / True Story",
        tagline="Suspenseful cold open, slow reveals, dread score.",
        description=(
            "Thriller structure for unsolved cases and strange history: cold open at the "
            "climax, rewind, escalating clues and a lingering question."
        ),
        category="Documentary",
        engine="ai_video",
        style_skill_id="builtin-style-mystery-thriller",
        craft_skill_ids=(
            "motion-design-skills/shot-composition",
            "motion-design-skills/motion-art-direction",
            "motion-design-skills/beat-sync-editing",
        ),
        shot_mix="Every shot is a dark cinematic AI clip; a narrator tells the story.",
        default_format="YouTube 16:9",
        default_seconds=90,
        example_topics=(
            "The ship that vanished with everyone aboard",
            "The signal from space nobody explained",
        ),
        accent="#334155",
    ),
    _T(
        id="science-explainer-3d",
        name="3D Science Explainer",
        tagline="Macro-to-cosmic visuals with clean labelled diagrams.",
        description=(
            "Makes the invisible visible: photoreal 3D science shots plus labelled diagrams "
            "and number comparisons."
        ),
        category="Education",
        engine="hybrid",
        style_skill_id="builtin-style-science-explainer",
        craft_skill_ids=(
            "explainer-video-skills/explainer-video",
            "explainer-video-skills/diagram-animation",
            "data-animation-skills/animated-infographic",
        ),
        shot_mix="About 70% 3D science AI clips; about 30% labelled diagram and scale-comparison cards.",
        motion_graphics_kinds=("labelled diagram", "scale comparison", "big number"),
        default_seconds=60,
        example_topics=("What happens inside a black hole?", "How vaccines train your body"),
        accent="#14b8a6",
    ),
    _T(
        id="top-n-countdown",
        name="Top-N Countdown",
        tagline="Numbered countdown with a reveal at number one.",
        description=(
            "List format built for watch-time: big animated numbers introduce each item, an AI "
            "clip shows it, and the best is saved for last."
        ),
        category="Shorts",
        engine="hybrid",
        style_skill_id="builtin-style-retention-shorts",
        craft_skill_ids=(
            "tiktok-video-skills/countdown-video",
            "tiktok-video-skills/short-form-video",
            "kinetic-typography-skills/kinetic-typography",
        ),
        shot_mix="For each item: one code-animated number card, then AI clips of the item.",
        motion_graphics_kinds=("countdown number card",),
        default_seconds=45,
        example_topics=("5 animals with superpowers", "Top 5 inventions from India"),
        accent="#f97316",
    ),
    _T(
        id="ai-presenter",
        name="AI Presenter",
        tagline="A consistent on-camera host explains, with b-roll and lower thirds.",
        description=(
            "Talking-head format: an original AI host presents to camera, cut with b-roll that "
            "shows what is being said and clean lower-third labels."
        ),
        category="Education",
        engine="hybrid",
        style_skill_id=None,
        craft_skill_ids=(
            "talking-head-skills/talking-head",
            "b-roll-skills/talking-head-b-roll",
            "lower-thirds-skills/lower-thirds",
        ),
        shot_mix="About half host-to-camera AI clips; half b-roll AI clips; a code-animated lower third when the host is introduced.",
        motion_graphics_kinds=("lower third name card",),
        default_format="YouTube 16:9",
        default_seconds=60,
        example_topics=("How to save your first 1 lakh", "Is AI coming for your job?"),
        accent="#8b5cf6",
    ),
)

TEMPLATES_BY_ID: dict[str, VideoTemplate] = {t.id: t for t in TEMPLATES}


def list_templates() -> list[VideoTemplateResponse]:
    return [t.to_response() for t in TEMPLATES]


def find_template(template_id: str | None) -> VideoTemplate | None:
    return TEMPLATES_BY_ID.get(str(template_id)) if template_id else None


def get_template(template_id: str) -> VideoTemplateResponse:
    tpl = find_template(template_id)
    if tpl is None:
        raise NotFoundError("VideoTemplate", template_id)
    return tpl.to_response()
