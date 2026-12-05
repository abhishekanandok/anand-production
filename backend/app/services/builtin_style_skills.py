"""Built-in master style skills: complete, reusable production recipes.

Each one is a `master_style` skill, so choosing it shapes script, storyboard, image prompts,
AI-video, transitions and colour grade at once. They encode widely used craft from documentary,
retention-focused Shorts editing and science explainers. They describe techniques only, never
any specific channel's content, characters or branding.

Bump `builtin_revision` on an entry to push an improved version to existing databases on the
next startup (learned lessons, usage and approval status are preserved).
"""

from __future__ import annotations

from typing import Any

from app.schemas.skill import SkillValidationStatus

_BUILTIN_REF = [{"reference_id": "builtin", "reference_name": "Built-in Style Library"}]


def _style(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "skill_id": fields["id"],
        "skill_kind": "master_style",
        "builtin_revision": 1,
        "validation_status": SkillValidationStatus.APPROVED.value,
        "source_references": _BUILTIN_REF,
        "feedback_notes": ["Built-in master style recipe."],
        "learned_lessons": [],
        "usage_count": 0,
        "remotion_templates": [],
        "blender_templates": [],
        "observed_characteristics": [],
        "verified_methods": [],
        "example_scenes": [],
        "audio_design_principles": [],
        "motion_graphics_techniques": [],
        "animation_techniques": [],
        "composition_rules": [],
        "lighting_rules": [],
        "transition_rules": [],
        "reusable_prompts": [],
        "style_profile": {},
        "confidence": 0.9,
    }
    base.update(fields)
    return base


BUILTIN_STYLE_SKILLS: tuple[dict[str, Any], ...] = (
    _style(
        id="builtin-style-bold-kinetic-type",
        name="Bold Kinetic Type",
        description=(
            "Words are the visuals: huge, heavy type in a few saturated colour fields, "
            "slamming and sliding on the beat."
        ),
        animation_medium="Kinetic typography motion graphics",
        visual_style=(
            "Bold editorial typography on flat saturated colour fields (cream, tomato red, "
            "electric blue, sunflower yellow); one or two colours per shot; no UI chrome."
        ),
        camera_language="Locked frame; scale punches and whip slides between phrases.",
        composition_rules=[
            "One phrase per shot, set as large as the safe area allows.",
            "The key word is the biggest, boldest or a different colour.",
        ],
        lighting_rules=["Flat colour fields with strong contrast between type and background."],
        animation_techniques=["Word-by-word slams", "Mask reveals", "Scale punches on the beat"],
        motion_graphics_techniques=["Kinetic headline", "Colour-field wipes between phrases"],
        transition_rules=["Hard cuts and colour wipes on the beat."],
        editing_rhythm="A new phrase every 1.5-3 s, cut on the beat.",
        grade_preset="none",
        preferred_transitions=["cut", "wipe", "zoom_in", "flash_white"],
        preferred_visual_types=["text_animation", "remotion_motion_graphics"],
        target_shot_seconds=2.5,
        narration_style="Short, punchy declarative lines with a strong rhythm.",
        hook_formula="A contrarian one-liner in the first second.",
        script_structure=["Contrarian hook", "Three punchy beats", "Payoff line"],
        signature_moves=["Key word slams in larger and in the accent colour"],
        do_rules=["Huge type, few words, saturated colour"],
        dont_rules=["No dark dashboard screens", "No decorative micro-text"],
    ),
    _style(
        id="builtin-style-flat-2d-explainer",
        name="Flat 2D Animated Explainer",
        description=(
            "Clean vector explainer look: flat shapes, bold friendly characters, simple "
            "diagrams that build piece by piece, generous negative space."
        ),
        animation_medium="2D flat vector animation (motion-graphics explainer)",
        characters_on_camera=True,
        characters_speak_on_camera=True,
        character_design=(
            "Flat vector characters with simple geometric bodies, dot or oval eyes, limited "
            "palette, no outlines or thin consistent outlines"
        ),
        visual_style="Flat 2D vector illustration, soft pastel backgrounds, one strong accent colour.",
        camera_language="Locked-off frames with smooth zooms into diagram parts; slide transitions between ideas.",
        composition_rules=[
            "One idea per frame; the element being explained is the largest thing on screen.",
            "Build diagrams incrementally in the order the narration mentions them.",
        ],
        lighting_rules=["Flat even lighting; depth from colour value and soft shadows only."],
        animation_techniques=["Ease-out pops for new elements", "Draw-on lines for connections"],
        motion_graphics_techniques=["Diagram builds", "Icon reveals", "Number count-ups"],
        transition_rules=["Slide and wipe between ideas; quick cuts on punchlines."],
        editing_rhythm="New visual element every 1.5-3 s; a full scene change every 5-8 s.",
        image_prompt_style=(
            "flat 2D vector illustration, clean geometric shapes, pastel background, bold accent "
            "colour, minimal shading, explainer-video style, crisp edges"
        ),
        negative_prompt="photoreal, 3D render, cluttered background, text, watermark",
        grade_preset="none",
        preferred_transitions=["slide", "wipe", "cut", "zoom_in"],
        preferred_visual_types=[
            "ai_video",
            "remotion_motion_graphics",
            "infographic",
            "text_animation",
        ],
        target_shot_seconds=3.0,
        narration_style="Friendly teacher voice; one concept per sentence; concrete analogies.",
        hook_formula="State the surprising problem in one sentence over a bold visual.",
        script_structure=[
            "Problem hook",
            "Simple model",
            "Step-by-step build",
            "Real example",
            "Takeaway",
        ],
        signature_moves=[
            "Diagram builds in sync with the words",
            "Zoom into the part being explained",
        ],
        do_rules=["Keep shapes simple and consistent"],
        dont_rules=["No photoreal elements", "No walls of text"],
    ),
    _style(
        id="builtin-style-data-story",
        name="Clean Data Story",
        description=(
            "Editorial data-journalism look: animated charts and numbers carry the story, with "
            "short cinematic inserts that make the numbers feel real."
        ),
        animation_medium="Editorial motion-graphics data visualisation with cinematic b-roll",
        characters_on_camera=False,
        characters_speak_on_camera=False,
        visual_style="Off-white or deep navy canvas, one highlight colour, crisp sans-serif numerals.",
        camera_language="Static frames for charts; slow push-ins on b-roll inserts.",
        composition_rules=[
            "One number or one comparison per shot; highlight the value the narration says.",
            "Label data directly on the chart instead of using legends.",
        ],
        lighting_rules=["B-roll: soft natural light, muted colours that do not fight the charts."],
        animation_techniques=[
            "Bars grow from the baseline",
            "Counters tick up to the value",
            "Lines draw left to right",
        ],
        motion_graphics_techniques=[
            "Animated bar/line charts",
            "Big-number cards",
            "Comparison splits",
        ],
        transition_rules=[
            "Cut or crossfade; morph one chart into the next when the data continues."
        ],
        editing_rhythm="3-5 s per data beat; let the key number hold for at least 1.5 s.",
        image_prompt_style=(
            "editorial documentary photograph, natural light, muted colour palette, shallow depth "
            "of field, realistic, no text"
        ),
        negative_prompt="cartoon, text, logos, watermark",
        grade_preset="clean_natural",
        preferred_transitions=["cut", "crossfade", "wipe"],
        preferred_visual_types=[
            "data_visualization",
            "infographic",
            "remotion_motion_graphics",
            "ai_video",
        ],
        target_shot_seconds=4.0,
        narration_style="Calm analyst voice; every claim backed by a specific number.",
        hook_formula="Lead with the single most surprising number.",
        script_structure=[
            "Shock number",
            "Context",
            "Trend",
            "Comparison",
            "What it means for you",
        ],
        signature_moves=[
            "Number count-up on the key stat",
            "Highlight one bar in the accent colour",
        ],
        do_rules=["Always show units and the time period"],
        dont_rules=["No 3D pie charts", "No more than 5 data points per chart"],
    ),
    _style(
        id="builtin-style-talking-cartoon",
        name="Talking 3D Cartoon Characters",
        description=(
            "Pixar-style 3D animated story where expressive original characters act and speak "
            "their lines on camera with lip-sync, in bright, appealing worlds. Ideal for "
            "explainers for all ages, kids' science, mythology and fun facts."
        ),
        animation_medium="3D Pixar-style cartoon animation",
        characters_on_camera=True,
        characters_speak_on_camera=True,
        character_design=(
            "Appealing stylised proportions (big heads, large expressive eyes), soft rounded "
            "shapes, clean saturated colours, distinctive silhouettes and simple outfits"
        ),
        visual_style="Bright, warm 3D animated feature-film look with soft global illumination.",
        camera_language=(
            "Medium shots and close-ups on whoever is speaking, reaction shots, playful "
            "push-ins on punchlines, wide establishing shots for new places."
        ),
        composition_rules=[
            "The speaking character is framed medium or close-up, facing camera or partner.",
            "Keep two-character conversations in clear over-the-shoulder or two-shot framing.",
        ],
        lighting_rules=["Soft warm key with gentle rim light; colourful, friendly world lighting."],
        animation_techniques=[
            "Full-body acting: gestures, head tilts, squash-and-stretch reactions",
            "Lip-synced dialogue on every spoken line",
        ],
        transition_rules=["Quick cuts between speakers; whip pans to new locations."],
        editing_rhythm="Cut on every line change; 2-4 s shots, faster on jokes.",
        audio_design_principles=[
            "Playful orchestral or ukulele/marimba score under dialogue; cartoon foley accents."
        ],
        image_prompt_style=(
            "3D Pixar-style animated film still, appealing stylised characters, big expressive "
            "eyes, soft global illumination, warm saturated colours, clean shapes, subsurface "
            "skin, cinematic depth of field"
        ),
        negative_prompt="photoreal humans, live action, text, captions, watermark, creepy faces",
        grade_preset="none",
        preferred_transitions=["cut", "whip_pan", "zoom_in", "crossfade"],
        preferred_visual_types=["character_animation", "ai_video"],
        target_shot_seconds=3.0,
        narration_style=(
            "Characters talk to each other and to the viewer; playful, curious, short lines; "
            "one character asks, another explains with a fun analogy."
        ),
        hook_formula="A character reacts to something surprising and asks the viewer a question.",
        script_structure=[
            "Character hook question",
            "Funny wrong guess",
            "Simple explanation with a visual analogy",
            "Surprising extra fact",
            "Callback joke ending",
        ],
        signature_moves=[
            "Reaction close-up after each surprise",
            "Character points at the thing being explained",
        ],
        do_rules=[
            "Every spoken line is shown on the speaking character",
            "Keep characters on-model",
        ],
        dont_rules=["No narrator-over-stills", "No on-screen text"],
    ),
    _style(
        id="builtin-style-slapstick-chase",
        name="Slapstick Chase Cartoon (golden-age 2D)",
        description=(
            "Classic theatrical-cartoon slapstick: an original hunter-and-trickster rival duo, "
            "escalating chase gags, squash-and-stretch takes and a lively orchestral score that "
            "follows every move. Mostly silent physical comedy with rare exclamations. Ideal "
            "for kids, families and topics that can become gags (physics, nature, food, weather)."
        ),
        animation_medium="Classic 2D hand-drawn theatrical cartoon animation",
        characters_on_camera=True,
        characters_speak_on_camera=True,
        character_design=(
            "Original rubbery cartoon animals or objects with bold, simple silhouettes: a bigger "
            "proud hunter and a small quick trickster, huge expressive eyes and brows, white "
            "gloves or bare paws, one signature accessory each, fresh distinctive colour "
            "palettes (never a grey-blue cat with a brown mouse)"
        ),
        visual_style=(
            "Golden-age 2D cartoon: bold clean ink outlines, flat cel-shaded characters, lush "
            "painted watercolour/gouache backgrounds, warm saturated palette, theatrical lighting."
        ),
        camera_language=(
            "Locked-off wides and mediums for gags so cause and effect read in one frame; "
            "close-ups for takes and props; tracking side-on shots for chases; a deadpan "
            "look-to-camera close-up for the punchline."
        ),
        composition_rules=[
            "Stage every gag in clear silhouette with the hazard visible before it matters.",
            "Keep the location geography consistent: same doors, shelves and windows.",
            "Vertical formats stack gags top-to-bottom (falls, shelves, ladders, stairs).",
        ],
        lighting_rules=["Bright, even, theatrical cartoon lighting with painted shadows."],
        animation_techniques=[
            "Anticipation -> fast action -> held reaction on every gag",
            "Squash-and-stretch impacts that always pop back into shape",
            "Speed smears, dust-cloud exits, spinning-leg run starts",
            "Extreme takes, double takes and slow burns",
        ],
        transition_rules=[
            "Cut on action; whip pans only in chase montages; final iris-style circle close on the button gag."
        ],
        editing_rhythm="One gag beat per shot, 3-6 s; never cut during a reaction; hold longer before the button ending.",
        audio_design_principles=[
            "Lively orchestral/big-band cartoon score that mickey-mouses the action: tiptoe "
            "pizzicato, rising runs on wind-ups, percussion crashes on impacts, sliding "
            "trombone on failures, sudden silences before falls",
            "Very sparse dialogue: exclamations and one-word reactions; music carries the story",
        ],
        image_prompt_style=(
            "classic 2D hand-drawn theatrical cartoon frame, golden-age animation style, bold "
            "clean ink outlines, flat cel shading, painted watercolour background, exaggerated "
            "expressive poses, squash and stretch, vibrant saturated colours"
        ),
        negative_prompt=(
            "photoreal, 3D render, live action, text, captions, watermark, logos, blood, "
            "injury, realistic weapons, existing famous cartoon characters"
        ),
        grade_preset="none",
        preferred_transitions=["cut", "whip_pan", "zoom_in"],
        preferred_visual_types=["character_animation", "ai_video"],
        target_shot_seconds=4.5,
        narration_style=(
            "Almost wordless: short exclamations, gasps, smug one-liners to camera; at most one "
            "short fact per round, delivered as a punchline by the trickster or a warm "
            "nature-documentary narrator."
        ),
        hook_formula="Show the prize and the rivalry in one look within the first 3 seconds.",
        script_structure=[
            "Cold open: the want (prize, hungry hunter, smug trickster)",
            "Attempt 1: simple grab, small gag",
            "Attempt 2: clever topic-powered plan that backfires",
            "Attempt 3: biggest set-piece chase / contraption chaos",
            "Turn: elegant trickster win or forced truce",
            "Button: callback gag and look to camera",
        ],
        signature_moves=[
            "Runs off a ledge, hangs, notices, gulps, falls",
            "Hunter's contraption backfires on the hunter",
            "Held slow-burn reaction close-up",
            "Trickster's wink to camera",
        ],
        do_rules=[
            "Invent original characters, names and designs every time",
            "The topic concept powers the gags",
            "Hold every reaction; cartoon-safe impacts that recover instantly",
        ],
        dont_rules=[
            "No imitation of famous cartoon duos (names, designs, palettes, music)",
            "No long speeches or narrator over stills",
            "No blood, lasting injury or realistic weapons",
            "No on-screen text",
        ],
    ),
    _style(
        id="builtin-style-object-documentary",
        name="Cinematic Object Documentary (hidden-history)",
        description=(
            "Story of a person or invention told through moody, photoreal close-ups of period "
            "objects: ID badges, letters, punch cards, tools. Warm tungsten light, deep shadows, "
            "tactile wear, stamped reveals and typewriter dates. Ideal for biographies, "
            "forgotten inventors and 'the story behind' videos."
        ),
        visual_style=(
            "Photoreal tabletop still-life cinematography: one hero object per frame on dark "
            "wood or paper, warm practical light pooling from one side, rich texture and wear."
        ),
        camera_language=(
            "Slow eased push-ins on the hero object, gentle lateral drifts across desks and "
            "documents, occasional pull-out to reveal context. Macro detail inserts on reveals."
        ),
        composition_rules=[
            "One hero object per frame, placed on a rule-of-thirds line with negative space for text.",
            "Shallow depth of field: foreground object sharp, background props soft.",
            "Show period evidence (dates, documents, tools) instead of faces whenever possible.",
        ],
        lighting_rules=[
            "Single warm tungsten key from the side with long soft falloff into near-black shadow.",
            "Small warm highlights on metal and glass edges; no flat or overhead light.",
        ],
        animation_techniques=["Eased push_in and drift camera moves", "Subtle dust and grain"],
        motion_graphics_techniques=[
            "Red rubber-stamp slam on the key word (FIRED, DENIED, PATENTED)",
            "Typewriter-style date and place labels",
            "Timeline cards for decades",
        ],
        transition_rules=["Slow dissolves between objects; dip to black before each act turn."],
        editing_rhythm="Unhurried 3-5 s shots; quicken to 1.5-2 s cuts at the reveal.",
        audio_design_principles=[
            "Calm close-mic narrator; soft piano or cello bed; paper, typewriter and stamp foley.",
        ],
        reusable_prompts=[
            "photoreal close-up of a worn 1960s employee ID badge on a dark wooden desk, warm "
            "tungsten side light, deep shadows, punch cards softly blurred behind, 50mm macro",
        ],
        image_prompt_style=(
            "photoreal cinematic still life, warm tungsten side light, deep shadows, worn paper "
            "and brass textures, period-accurate props, shallow depth of field, 50mm macro lens, "
            "subtle 35mm film grain, muted amber and deep brown palette"
        ),
        negative_prompt="cartoon, flat vector, neon colours, readable fake text, modern gadgets, faces close-up",
        grade_preset="warm_documentary",
        preferred_transitions=["dissolve", "dip_to_black", "cut", "zoom_in"],
        preferred_visual_types=["ai_image", "ai_video", "timeline_animation", "text_animation"],
        target_shot_seconds=3.5,
        narration_style=(
            "Intimate storyteller, short declarative sentences, past tense, one striking "
            "detail per line, rhetorical question before each reveal."
        ),
        hook_formula=(
            "Open on one telling object and a contradiction: 'In 1968 they fired her. "
            "Today every chip uses her idea.'"
        ),
        script_structure=[
            "Hook object + contradiction",
            "Who they were (context)",
            "The obstacle or injustice",
            "The breakthrough",
            "Why it was hidden",
            "Legacy in today's world",
            "Closing image that echoes the hook",
        ],
        signature_moves=[
            "Stamp slam on the decisive word",
            "Typewriter date label at every time jump",
            "Return to the opening object in the final shot",
        ],
        do_rules=[
            "Keep every frame photoreal and period-consistent",
            "Let silence breathe before reveals",
        ],
        dont_rules=["No bright saturated colours", "No cartoon or vector graphics"],
        inferred_techniques=[
            "Objects stand in for people, which keeps visuals consistent and avoids likeness issues.",
        ],
    ),
    _style(
        id="builtin-style-retention-shorts",
        name="Retention-Engineered Shorts (9:16)",
        description=(
            "Fast vertical format built for watch-time: a visual and spoken hook in the first "
            "second, a new visual every 1.5-2.5 s, big centred word captions, open loops and an "
            "ending that loops back to the start."
        ),
        visual_style="Bold, high-contrast, subject-centred vertical frames with clean backgrounds.",
        camera_language="Punch-in zooms on emphasis words, quick pans, constant subtle motion; never a static hold.",
        composition_rules=[
            "Subject in the centre third; keep the top 15% and bottom 20% clear for captions and UI.",
            "Fill the frame: close-ups over wide shots on a phone screen.",
        ],
        lighting_rules=["Bright, punchy key light with clear subject separation."],
        animation_techniques=["Punch-in zoom on beats", "Shake on impact words"],
        motion_graphics_techniques=[
            "2-4 word captions centred, key word highlighted",
            "Big number pop-ups for stats",
            "Arrow or circle callouts on the subject",
        ],
        transition_rules=["Hard cuts and zoom/whip transitions on beats; never slow dissolves."],
        editing_rhythm="New visual every 1.5-2.5 s; pattern interrupt every 5-7 s.",
        audio_design_principles=[
            "Energetic voice, no pauses over 0.4 s; whoosh and hit SFX on cuts."
        ],
        image_prompt_style=(
            "vertical 9:16 composition, bold high-contrast subject centred, clean uncluttered "
            "background, vivid but natural colours, crisp detail, dramatic lighting"
        ),
        negative_prompt="cluttered background, tiny subject, text, watermark",
        grade_preset="clean_natural",
        preferred_transitions=["cut", "zoom_in", "whip_pan", "flash_white"],
        preferred_visual_types=["ai_image", "ai_video", "text_animation", "data_visualization"],
        target_shot_seconds=1.9,
        narration_style="Direct second person ('you'), present tense, punchy 6-10 word sentences.",
        hook_formula="Visual surprise + a claim that contradicts what the viewer believes, in under 1.5 s.",
        script_structure=[
            "Hook (0-2 s)",
            "Stakes: why it matters to you",
            "3 fast proof beats",
            "Twist or payoff",
            "Last line that loops into the first",
        ],
        signature_moves=["Loopable ending", "Number pop on every statistic"],
        do_rules=["Change the picture at least every 2.5 s", "Front-load the most surprising fact"],
        dont_rules=["No channel intro", "No slow fades or long holds"],
    ),
    _style(
        id="builtin-style-science-explainer",
        name="Cinematic Science Explainer",
        description=(
            "Makes the invisible visible: macro-to-cosmic scale journeys, clean 3D renders, "
            "labelled diagrams and comparisons that anchor abstract numbers to familiar things."
        ),
        visual_style="Clean photoreal and 3D-rendered science visuals with soft studio or space lighting.",
        camera_language="Continuous scale moves: zoom from the everyday object into the microscopic (or out to space).",
        composition_rules=[
            "One concept per shot, centred, with room for a label.",
            "Use scale comparisons (a human, a coin, a football field) for every big or tiny number.",
        ],
        lighting_rules=[
            "Soft key with rim light for 3D objects; volumetric light for space and cells."
        ],
        animation_techniques=[
            "Scale zooms",
            "Exploded-view reveals",
            "Particle flows for processes",
        ],
        motion_graphics_techniques=["Labelled diagrams", "Animated charts", "Number counters"],
        transition_rules=["Zoom transitions to move between scales; dissolves between topics."],
        editing_rhythm="2.5-4 s shots; slow down on the key diagram.",
        audio_design_principles=[
            "Curious, warm narrator; airy ambient synth; subtle UI ticks on labels."
        ],
        image_prompt_style=(
            "high-detail scientific visualization, clean photoreal render, soft studio rim "
            "lighting, crisp focus, accurate anatomy and physics, cool neutral palette with one "
            "warm accent colour"
        ),
        negative_prompt="inaccurate anatomy, cartoonish style, cluttered labels, watermark",
        grade_preset="clean_natural",
        preferred_transitions=["zoom_in", "dissolve", "cut", "blur_dissolve"],
        preferred_visual_types=[
            "ai_image",
            "ai_video",
            "blender_3d",
            "data_visualization",
            "infographic",
        ],
        target_shot_seconds=3.0,
        narration_style="Curious and precise; every claim followed by an everyday comparison.",
        hook_formula="An impossible-sounding fact shown visually ('Your body replaces 330 billion cells today').",
        script_structure=[
            "Surprising fact hook",
            "The question it raises",
            "How it works, step by step",
            "Scale comparison",
            "Implication for the viewer",
        ],
        signature_moves=["Macro-to-micro scale zoom", "Everyday-object scale comparison"],
        do_rules=["Pair every number with a visual comparison"],
        dont_rules=["Never show a wall of text", "No unlabelled diagrams"],
    ),
    _style(
        id="builtin-style-mystery-thriller",
        name="Mystery / True-Story Thriller",
        description=(
            "Suspense structure for unsolved cases, disasters and strange history: cold open in "
            "the middle of the action, cold blue-green grade, slow creeping camera, dread score."
        ),
        visual_style="Dark, desaturated, cold-toned photoreal scenes with fog, rain and practical lights.",
        camera_language="Slow creeping push-ins, handheld-feel drifts, long lenses, partial reveals.",
        composition_rules=[
            "Hide part of the subject (silhouette, doorway, out of focus) to create tension.",
            "Use empty space and long shadows.",
        ],
        lighting_rules=["Low-key cold moonlight or sodium street light; single practical sources."],
        animation_techniques=["Slow push_in", "Flicker on reveal frames"],
        motion_graphics_techniques=[
            "Case-file overlays",
            "Redacted-document reveals",
            "Map pins with dates",
        ],
        transition_rules=["Dip to black between acts; glitch cut on shocking reveals."],
        editing_rhythm="Slow 4-6 s builds, then 1-2 s rapid cuts at each reveal.",
        audio_design_principles=["Low drone, heartbeat pulses, silence right before a reveal."],
        image_prompt_style=(
            "dark cinematic thriller still, cold blue-green tones, fog and wet surfaces, single "
            "practical light source, deep shadows, long lens, desaturated, film grain"
        ),
        negative_prompt="bright cheerful colours, gore, cartoon style",
        grade_preset="cold_thriller",
        preferred_transitions=["dip_to_black", "glitch_cut", "cut", "dissolve"],
        preferred_visual_types=["ai_image", "ai_video", "map_animation", "timeline_animation"],
        target_shot_seconds=3.8,
        narration_style="Low, measured voice; withholds information; poses questions it answers later.",
        hook_formula="Start at the most unsettling moment, then rewind: 'At 2:14 a.m. the signal stopped.'",
        script_structure=[
            "Cold open at the climax",
            "Rewind to normal life",
            "First anomaly",
            "Escalation",
            "Theories",
            "Most likely answer + lingering question",
        ],
        signature_moves=["Redacted document reveal", "Timestamp labels"],
        do_rules=["Withhold the answer until late", "Use silence before reveals"],
        dont_rules=["No graphic violence", "No bright saturated frames"],
    ),
    _style(
        id="builtin-style-archival-collage",
        name="Archival Collage Video Essay",
        description=(
            "Layered paper-cutout look: archival-style photos, halftone textures, torn edges and "
            "parallax layers, with maps, timelines and handwritten annotations."
        ),
        visual_style="Mixed-media collage of vintage-style photos and paper textures with depth layers.",
        camera_language="Parallax drifts across layered cutouts; slow pans along timelines and maps.",
        composition_rules=[
            "Layer foreground cutout, midground photo, background paper texture.",
            "Leave a paper strip area for handwritten or typed annotations.",
        ],
        lighting_rules=["Even, slightly warm scanner-like light with soft paper shadows."],
        animation_techniques=["Parallax drift", "Paper slide-ins", "Tape and pin pop-ons"],
        motion_graphics_techniques=[
            "Map routes drawn on",
            "Timeline ribbons",
            "Circled annotations",
        ],
        transition_rules=[
            "Slide or wipe transitions like turning a page; quick cuts on punchlines."
        ],
        editing_rhythm="3-4 s shots with constant layer motion.",
        audio_design_principles=[
            "Conversational essay voice; light jazz or lo-fi bed; paper rustle SFX."
        ],
        image_prompt_style=(
            "vintage mixed-media collage, halftone print texture, torn paper edges, sepia and "
            "faded red accents, archival photograph style, layered cutouts, scanner lighting"
        ),
        negative_prompt="glossy 3D render, neon, modern UI",
        grade_preset="vintage_film",
        preferred_transitions=["slide", "wipe", "cut", "dissolve"],
        preferred_visual_types=[
            "ai_image",
            "map_animation",
            "timeline_animation",
            "text_animation",
        ],
        target_shot_seconds=3.4,
        narration_style="Witty, opinionated essay voice with asides; builds an argument.",
        hook_formula="A provocative thesis in one line, backed by one striking archival-style image.",
        script_structure=[
            "Thesis hook",
            "Background",
            "Evidence 1-3",
            "Counterpoint",
            "Conclusion",
        ],
        signature_moves=["Hand-drawn circle annotation", "Map route drawn on"],
        do_rules=["Keep everything feeling hand-made and layered"],
        dont_rules=["No glossy CGI look"],
    ),
    _style(
        id="builtin-style-premium-tech",
        name="Premium Tech / Product Cinematic",
        description=(
            "Keynote-grade product and technology look: dark seamless studio, rim-lit hero "
            "objects, slow orbits, precise kinetic typography and clean data callouts."
        ),
        visual_style="Dark studio, glossy hero objects, rim light, reflections, minimal and precise.",
        camera_language="Slow orbits and macro slides across surfaces; reveal shots from darkness.",
        composition_rules=[
            "Hero object centred on a dark seamless background.",
            "Generous negative space for single-line typography.",
        ],
        lighting_rules=[
            "Strong rim and edge lights, soft gradient top light, controlled reflections."
        ],
        animation_techniques=["Slow orbit", "Macro slide", "Light sweep across surfaces"],
        motion_graphics_techniques=[
            "Kinetic single-line headlines",
            "Spec callouts with thin lines",
        ],
        transition_rules=["Smooth dissolves and light flashes; match cuts between shapes."],
        editing_rhythm="Measured 2.5-3.5 s shots synced to the music beat.",
        audio_design_principles=[
            "Confident narrator; minimal electronic score; soft whoosh on reveals."
        ],
        image_prompt_style=(
            "premium product cinematography, dark seamless studio, glossy surfaces, precise rim "
            "lighting, soft reflections, macro detail, minimal composition, high-end commercial"
        ),
        negative_prompt="clutter, cheap plastic look, logos, text",
        grade_preset="teal_orange",
        preferred_transitions=["dissolve", "flash_white", "zoom_in", "cut"],
        preferred_visual_types=["ai_image", "ai_video", "blender_3d", "remotion_motion_graphics"],
        target_shot_seconds=3.0,
        narration_style="Confident, calm, benefit-led; short lines that land on the beat.",
        hook_formula="Reveal the object from darkness with one bold claim.",
        script_structure=["Reveal", "Problem", "How it works", "Key numbers", "Big-picture close"],
        signature_moves=["Light sweep reveal", "Thin-line spec callouts"],
        do_rules=["Keep backgrounds dark and clean"],
        dont_rules=["No busy scenes or real brand logos"],
    ),
)
