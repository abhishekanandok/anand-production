"""Deterministic offline mock adapter for automated Phase 2+ tests."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from app.providers.base import ProviderCallResult
from app.providers.json_utils import parse_structured_response


class MockTextAdapter:
    """Offline deterministic adapter used when provider='mock' in tests."""

    provider_name = "mock"

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        enable_search: bool = False,
        timeout_seconds: int = 120,
    ) -> ProviderCallResult:
        schema_name = response_schema.__name__
        if "Research" in schema_name:
            payload = {
                "overview": "Structured research overview grounded in verified astronomical observations.",
                "important_facts": [
                    {
                        "claim": "Event Horizon Telescope captured the first black hole shadow image in 2019.",
                        "verification_status": "verified",
                        "source_urls": ["https://www.nasa.gov/black-holes"],
                    },
                    {
                        "claim": "Hawking radiation may slowly evaporate black holes over cosmic timescales.",
                        "verification_status": "reasonable_interpretation",
                        "source_urls": ["https://science.nasa.gov/universe/black-holes/"],
                    },
                ],
                "timeline": [
                    {
                        "date_or_period": "1916",
                        "event": "Karl Schwarzschild derives the first black hole solution.",
                    },
                    {"date_or_period": "2019", "event": "EHT releases first direct image of M87*."},
                ],
                "key_people_and_orgs": [
                    {
                        "name": "Karl Schwarzschild",
                        "role": "Physicist",
                        "significance": "Derived Schwarzschild radius.",
                    },
                    {
                        "name": "Event Horizon Telescope",
                        "role": "Collaboration",
                        "significance": "First black hole image.",
                    },
                ],
                "interesting_discoveries": [
                    "Gravitational waves from merging black holes detected by LIGO."
                ],
                "supporting_evidence": [
                    "LIGO chirp signals and stellar orbits around Sagittarius A*."
                ],
                "potential_controversies": ["Information paradox debate remains active."],
                "important_caveats": [
                    "Interior conditions beyond the event horizon cannot be directly observed."
                ],
                "sources": [
                    {
                        "title": "NASA Black Holes Overview",
                        "url": "https://www.nasa.gov/black-holes",
                        "publisher": "NASA",
                        "snippet": "Authoritative space agency overview of black hole physics.",
                    }
                ],
            }
        elif "MetadataOutput" in schema_name:
            payload = {
                "youtube_title": "Black Holes Ka Sabse Bada Rahasya | Event Horizon Explained",
                "alternative_titles": [
                    "Kya Time Black Hole Ke Paas Ruk Jata Hai?",
                    "Inside a Black Hole: Science Documentary in Hinglish",
                ],
                "description": (
                    "Is documentary mein hum black holes ke event horizon, Hawking radiation, "
                    "aur EHT image ke peeche ki science ko samjhenge.\n\n"
                    "Sources: NASA Space Exploration Overview."
                ),
                "tags": ["black holes", "space documentary", "hinglish science", "astrophysics"],
                "hashtags": ["#blackhole", "#space", "#science", "#hindidocumentary"],
                "pinned_comment": "Aapke hisab se universe ka sabse mysterious object kaunsa hai? Comment mein batayein!",
                "short_form_captions": [
                    "Imagine karo ek aisi jagah jahan se light bhi escape nahi kar sakti!",
                    "Event Horizon cross karne ke baad kya hota hai?",
                ],
                "thumbnail_overlay_text": "NO ESCAPE!",
                "thumbnail_prompt": (
                    "High-contrast cinematic YouTube thumbnail: glowing golden-orange black hole "
                    "accretion disk on right third against deep dark cosmos, clean focal subject, "
                    "dramatic rim light, space on left for bold large readable text, uncluttered"
                ),
            }
        elif "ShortsExtraction" in schema_name:
            import re as _re

            scene_ids = _re.findall(r"scene_id=([A-Za-z0-9-]+)", user_prompt)
            payload = {
                "shorts": [
                    {
                        "title": "Light Cannot Escape Black Holes!",
                        "hook_text": "Imagine karo ek aisi jagah jahan se light bhi nahi bhaag sakti!",
                        "middle_summary": "Explains event horizon gravity in crisp 25-second punch.",
                        "ending_curiosity_gap": "Par kya time sach mein event horizon par ruk jata hai?",
                        "caption": "Kya hota hai jab aap Event Horizon cross karte ho? #space #blackhole #hinglish",
                        "hashtags": ["#blackhole", "#spacefacts", "#hinglish", "#science"],
                        "source_start_seconds": 0.0,
                        "source_end_seconds": 30.0,
                        "scene_ids": scene_ids[:2],
                        "reframing_strategy": "vertical_rerender",
                    }
                ]
            }
        elif "MemeSuggestions" in schema_name:
            # Extract first scene_id from prompt if present
            import re as _re

            match = _re.search(r"scene_id=([A-Za-z0-9-]+)", user_prompt)
            sid = match.group(1) if match else "scene-1"
            payload = {
                "suggestions": [
                    {
                        "scene_id": sid,
                        "category": "Shock",
                        "reaction_preset": "dramatic_zoom",
                        "caption_text": "Wait... light bhi escape nahi kar sakti?!",
                        "rationale": "Adds a light comedic pause right after the mind-bending gravity hook.",
                        "start_offset_seconds": 2.0,
                        "duration_seconds": 2.5,
                        "audio_sync_mode": "sfx_overlay",
                    }
                ]
            }
        elif "Storyboard" in schema_name:
            payload = {
                "scenes": [
                    {
                        "title": "Event Horizon Orbit",
                        "duration_seconds": 12,
                        "section_id": "hook",
                        "dialogue_ids": [],
                        "characters": ["narrator"],
                        "visual_type": "blender_3d",
                        "visual_description": "Camera orbits a glowing relativistic accretion disk around a dark black hole.",
                        "visual_prompt": "Cinematic 3D black hole with glowing amber accretion disk and gravitational lensing in deep space",
                        "character_reference": "",
                        "camera_movement": "Orbit",
                        "animation_type": "3D volumetric rotation",
                        "lighting": "High-contrast rim light from accretion disk",
                        "environment": "Deep space starfield",
                        "background_music": "Deep cosmic synth drone",
                        "sound_effects": ["low_gravity_rumble"],
                        "transition": "crossfade",
                        "production_decision_reason": "Blender 3D template renders accurate gravitational lensing and orbital motion.",
                        "blender_template": "black_hole",
                    },
                    {
                        "title": "Observatory Control Room",
                        "duration_seconds": 15,
                        "section_id": "discovery",
                        "dialogue_ids": [],
                        "characters": ["scientist_female", "scientist_male"],
                        "visual_type": "character_animation",
                        "visual_description": "Dr. Meera points at holographic black hole telemetry while Dr. Kabir explains gravity.",
                        "visual_prompt": "Two astrophysicists in a futuristic dark observatory reviewing glowing hologram telemetry",
                        "character_reference": "Dr. Meera (glasses, navy blazer); Dr. Kabir (grey jacket)",
                        "camera_movement": "Over-the-shoulder",
                        "animation_type": "Dialogue gesture animation",
                        "lighting": "Cool cyan holographic bounce light",
                        "environment": "Modern astrophysics observatory lab",
                        "background_music": "Curious pulse",
                        "sound_effects": ["hologram_chime"],
                        "transition": "cut",
                        "production_decision_reason": "Character animation best conveys multi-speaker conversation.",
                        "blender_template": "science_lab",
                    },
                    {
                        "title": "Cosmic Time Dilation",
                        "duration_seconds": 10,
                        "section_id": "ending",
                        "dialogue_ids": [],
                        "characters": ["narrator"],
                        "visual_type": "ai_video",
                        "visual_description": "Cinematic time-lapse of galaxies warping near an event horizon.",
                        "visual_prompt": "Photorealistic deep space nebula slowly stretching toward a black hole horizon, 4k cinematic",
                        "character_reference": "",
                        "camera_movement": "Slow push-in",
                        "animation_type": "AI fluid cosmic motion",
                        "lighting": "Golden starlight contrast",
                        "environment": "Interstellar void",
                        "background_music": "Inspiring orchestral swell",
                        "sound_effects": ["whoosh_transition"],
                        "transition": "dip_to_black",
                        "production_decision_reason": "AI video excels at organic cosmic nebula motion.",
                        "blender_template": None,
                    },
                ]
            }
        elif "SceneItem" in schema_name:
            payload = {
                "title": "Regenerated Space Scene",
                "duration_seconds": 14,
                "section_id": "discovery",
                "dialogue_ids": [],
                "characters": ["narrator"],
                "visual_type": "ai_image",
                "visual_description": "Dramatic close-up of light bending around an event horizon.",
                "visual_prompt": "Ultra-detailed astrophysical visualization of light rays curving around a dark singularity",
                "character_reference": "",
                "camera_movement": "Dolly",
                "animation_type": "Ken Burns slow push",
                "lighting": "Dramatic high-contrast",
                "environment": "Event horizon boundary",
                "background_music": "Suspenseful ambient",
                "sound_effects": ["deep_sub_hit"],
                "transition": "crossfade",
                "production_decision_reason": "Targeted single-scene regeneration.",
                "blender_template": None,
            }
        elif "AICastPlan" in schema_name:
            payload = {
                "characters": [
                    {
                        "speaker_key": "narrator",
                        "name": "Narrator",
                        "role": "Storyteller",
                        "gender": "male",
                        "personality": "Warm and curious",
                        "appearance": "Off-screen voice",
                        "on_camera": False,
                        "voice_id": "mock_narrator_male",
                        "voice_direction": "Calm, steady pace",
                    },
                    {
                        "speaker_key": "scientist_female",
                        "name": "Tara",
                        "role": "Curious young scientist",
                        "gender": "female",
                        "personality": "Bright, asks sharp questions",
                        "appearance": "Round-faced cartoon girl, short black bob, yellow lab coat",
                        "on_camera": True,
                        "voice_id": "mock_scientist_female",
                        "voice_direction": "Energetic and quick",
                    },
                    {
                        "speaker_key": "scientist_male",
                        "name": "Bolt",
                        "role": "Robot sidekick",
                        "gender": "male",
                        "personality": "Playful, explains simply",
                        "appearance": "Small orange robot, big blue eyes, antenna",
                        "on_camera": True,
                        "voice_id": "mock_scientist_male",
                        "voice_direction": "Upbeat, slightly robotic",
                    },
                ]
            }
        elif "DialogueConversion" in schema_name:
            payload = {
                "dialogues": [
                    {
                        "section_id": "hook",
                        "speaker_key": "narrator",
                        "text": "Imagine karo ek aisi jagah jahan se light bhi escape nahi kar sakti.",
                        "emotion": "mysterious",
                        "pause_after_ms": 400,
                    },
                    {
                        "section_id": "discovery",
                        "speaker_key": "scientist_female",
                        "text": "Lekin black hole ke andar actually hota kya hai?",
                        "emotion": "curious",
                        "pause_after_ms": 350,
                    },
                    {
                        "section_id": "discovery",
                        "speaker_key": "scientist_male",
                        "text": "Iska jawab samajhne ke liye humein gravity ko samajhna hoga.",
                        "emotion": "explaining",
                        "pause_after_ms": 450,
                    },
                ]
            }
        elif "SectionTransform" in schema_name:
            payload = {
                "title": "Updated Section",
                "narration_text": "Is section ko aur engaging aur curious banaya gaya hai taaki viewers end tak jude rahein.",
                "curiosity_moment": "Kya time sach mein event horizon par ruk jata hai?",
                "estimated_duration_seconds": 65,
            }
        elif "RemotionSpec" in schema_name:
            payload = {
                "template_type": "kinetic_text",
                "headline": "Event Horizon Physics",
                "subheadline": "Where gravity bends space, time, and light itself.",
                "accent_color": "#6366f1",
                "secondary_color": "#22d3ee",
                "background_color": "#07090f",
                "camera_motion": "Slow push-in",
                "items": [
                    {
                        "label": "Escape Velocity",
                        "value": "> 299,792 km/s",
                        "detail": "Faster than light inside the horizon.",
                        "numeric_value": 100.0,
                    },
                    {
                        "label": "Time Dilation",
                        "value": "Extreme",
                        "detail": "Clocks slow near intense spacetime curvature.",
                        "numeric_value": 85.0,
                    },
                    {
                        "label": "Accretion Heat",
                        "value": "Millions K",
                        "detail": "Superheated plasma emits X-ray radiation.",
                        "numeric_value": 72.0,
                    },
                ],
                "custom_tsx_body": None,
            }
        elif "AIYouTubeTrendPlan" in schema_name:
            payload = {
                "viral_hook_angle": "Open with a 5-second visual mystery hook & rapid motion contrast.",
                "pacing_tempo": "Fast 4s dynamic visual cuts with curiosity escalation every 12s",
                "visual_direction": "Hybrid Remotion HUD + 3D cinematic lighting + Ken Burns camera push",
                "music_vibe": "Modern emotional synth pulse with ducked multi-speaker dialogue",
                "scene_mix_guidance": "Use Remotion motion graphics for UI/data beats and cinema AI/3D for hero shots.",
            }
        elif "ReferenceStyleProfile" in schema_name:
            payload = {
                "style_name": "Warm Archival Object Documentary",
                "one_line_summary": "Moody photoreal close-ups of period objects that tell a person's story.",
                "genre_format": "Narrative mini-documentary",
                "hook_formula": "Open on a single telling object plus a contradiction in the first line.",
                "narrative_structure": ["Hook object", "Context", "Conflict", "Turn", "Legacy reveal"],
                "narration_style": "Calm, intimate storyteller voice; short declarative sentences.",
                "script_patterns": ["Rhetorical question before each reveal"],
                "visual_look": "Photoreal tabletop still-life, warm tungsten key, deep shadows.",
                "image_prompt_style": "photoreal macro still life, warm tungsten key light, deep shadows, worn paper textures, 1960s period props, shallow depth of field, 35mm film grain",
                "negative_prompt": "cartoon, flat vector, neon, text artifacts",
                "color_grade": "Warm amber highlights, crushed blacks",
                "grade_preset": "warm_documentary",
                "lighting": "Single warm practical key with soft falloff",
                "camera_language": "Slow push-ins on objects, gentle lateral drifts",
                "motion_techniques": ["slow push_in", "parallax drift"],
                "typography_and_text": "Rubber-stamp reveals and typewriter date labels",
                "caption_style": "Small serif lower captions",
                "transitions": ["Cross dissolve", "Dip to black", "hard cut"],
                "pacing": "Unhurried 3-5s shots with faster cuts at reveals",
                "music_and_sound": "Low piano and paper/foley textures",
                "signature_moves": ["Red stamp slam on key word", "Typewriter date label"],
                "preferred_visual_types": ["ai_image", "ai_video", "text_animation"],
                "do_rules": ["Keep one hero object per frame"],
                "dont_rules": ["No bright saturated colours"],
            }
        elif "AnalyzedSceneObservations" in schema_name:
            payload = {
                "scene_summary": "Dynamic medium shot transitioning into glowing particle data overlay.",
                "camera_angle": "Eye-level slightly low tilt",
                "camera_movement": "push_in",
                "shot_type": "Medium close-up to wide reveal",
                "subject_placement": "Rule-of-thirds center-left subject balance",
                "composition": "Clean foreground negative space with luminous teal-gold focal anchor",
                "lighting": "High-contrast soft key rim lighting on deep dusk gradient backdrop",
                "color_palette": ["#087F7F", "#FFD21F", "#121620", "#FFFFFF"],
                "visual_effects": "Subtle glassmorphic glow particles and smooth motion blur",
                "character_appearance": "Abstract expressive narrator silhouette (no likeness cloning)",
                "character_actions": "Gestures toward floating holographic cards",
                "facial_expressions": "Curious and assured engagement",
                "animation_style": "Fluid 2.5D UI glass cards with eased spring physics",
                "motion_graphics": "Kinetic lower-third typography with animated accent rule",
                "typography": "Bold geometric grotesque headline paired with high-contrast mono captions",
                "transitions": "crossfade",
                "editing_rhythm": "Crisp 1.5s–3.5s beat-synced visual escalations",
                "sound_effects": "Subtle digital whoosh and warm bass impact",
                "music": "Modern minimalist synth underscore ducked behind speech",
                "narration_sync": "Visual transition lands cleanly on emphasis word",
                "recommended_production_engine": "remotion",
                "evidence_confidence": 0.86,
            }
        elif "ExtractedSkillsBatch" in schema_name:
            payload = {
                "skills": [
                    {
                        "name": "Kinetic Glassmorphic Tech Hook",
                        "description": "High-contrast dark-to-teal opening hook combining rapid punch-in framing with kinetic glass UI overlays.",
                        "visual_style": "Frosted glassmorphism over deep slate gradient with vibrant accent highlights",
                        "camera_language": "Intentional push-in medium shots alternating with wide contextual reveals",
                        "composition_rules": [
                            "Anchor primary subject in center-left third",
                            "Reserve right third for kinetic glass cards or data metrics",
                        ],
                        "lighting_rules": [
                            "Soft cyan/teal key fill with crisp edge separation",
                            "Keep contrast ratio readable behind white typography",
                        ],
                        "animation_techniques": [
                            "Eased spring entrance on overlay panels",
                            "Subtle continuous push-in camera motion",
                        ],
                        "motion_graphics_techniques": [
                            "Kinetic headline reveal",
                            "Diagram pulse highlight synchronized to narration",
                        ],
                        "transition_rules": [
                            "Fast crossfade or dip-to-black on narrative pivots"
                        ],
                        "editing_rhythm": "2-4 second shot cadence accelerating before core reveal",
                        "audio_design_principles": [
                            "Duck music -14dB under dialogue",
                            "Pair card entrances with crisp soft whoosh transients",
                        ],
                        "reusable_prompts": [
                            "Original futuristic frosted glass interface floating in clean dark teal lighting, high craft commercial cinematography, shallow depth of field, no logos or trademarked faces"
                        ],
                        "example_scenes": ["Scene 1 rapid hook reveal", "Scene 2 unified UI transition"],
                        "remotion_templates": ["kinetic_text", "ui_demo"],
                        "blender_templates": ["abstract_data_viz"],
                        "observed_characteristics": [
                            "Teal and warm yellow color contrast across scene boundaries",
                            "Average shot duration 1.5s-3.0s with center focal framing",
                        ],
                        "inferred_techniques": [
                            "Quick contrast shifts heighten hook curiosity before core reveal"
                        ],
                        "verified_methods": [
                            "FFmpeg push_in zoompan + crossfade 0.45s",
                            "Remotion kinetic_text template with spring entrance",
                        ],
                        "skill_kind": "master_style",
                        "grade_preset": "teal_orange",
                        "preferred_transitions": ["Fast crossfade", "dip to black"],
                        "preferred_visual_types": ["remotion_motion_graphics", "ai_image", "bogus"],
                        "hook_formula": "Contrast shot plus a question in the first second.",
                        "signature_moves": ["Glass card slides in on the key number"],
                        "confidence": 0.88,
                    }
                ]
            }
        elif "DirectorPlanPayload" in schema_name:
            payload = {
                "creative_direction": (
                    "Blend sharp documentary curiosity with frosted glass UI storytelling: "
                    "open on a high-contrast problem montage, transition into clean teal-accented motion graphics, "
                    "and sustain dynamic 4-6s visual pacing tailored to the target audience."
                ),
                "target_audience_profile": "Tech-forward decision makers and curious YouTube viewers",
                "hook_strategy": "Open with an emotional contrast question paired with rapid kinetic typography.",
                "visual_language": "Original frosted glass HUD panels + cinematic bokeh scenes + 3D accents",
                "audio_and_music_direction": "Conversational dual-voice delivery over atmospheric synth pulse ducked cleanly.",
                "script_title": "Original Directed Film",
                "script_hook": "What if one intelligent flow replaced every disconnected step?",
                "script_sections": [
                    {
                        "section_id": "hook",
                        "title": "Opening Friction Hook",
                        "purpose": "Grab viewer attention immediately",
                        "narration_text": "Every breakthrough starts with noticing how fragmented everyday tools still feel.",
                        "curiosity_moment": "Can a single unified experience change everything?",
                        "estimated_duration_seconds": 15,
                    },
                    {
                        "section_id": "core",
                        "title": "Unified Solution Reveal",
                        "purpose": "Demonstrate architecture via motion graphics & 3D depth",
                        "narration_text": "When intelligent orchestration connects the dots in real time, complexity fades into effortless clarity.",
                        "curiosity_moment": "How does autonomous coordination work behind the scenes?",
                        "estimated_duration_seconds": 25,
                    },
                    {
                        "section_id": "outro",
                        "title": "Future Horizon",
                        "purpose": "Inspiring closing takeaway",
                        "narration_text": "Built for clarity, speed, and human trust from day one.",
                        "curiosity_moment": "Ready to experience what comes next?",
                        "estimated_duration_seconds": 15,
                    },
                ],
                "scenes": [
                    {
                        "order_index": 1,
                        "section_id": "hook",
                        "title": "Fragmented Reality Hook",
                        "narration_excerpt": "Every breakthrough starts with noticing how fragmented everyday tools still feel.",
                        "production_engine": "ai_image",
                        "visual_prompt": "Original moody shallow-depth cinematic shot of glowing glass cards suspended in dusk slate lighting, no copied brand marks",
                        "camera_movement": "push_in",
                        "transition_to_next": "crossfade",
                        "duration_seconds": 6,
                        "applied_skill_names": ["Kinetic Glassmorphic Tech Hook"],
                        "style_notes": "Teal rim lighting + negative space on right",
                    },
                    {
                        "order_index": 2,
                        "section_id": "core",
                        "title": "Unified Architecture Motion Graphic",
                        "narration_excerpt": "When intelligent orchestration connects the dots in real time, complexity fades into effortless clarity.",
                        "production_engine": "remotion",
                        "visual_prompt": "Clean kinetic glassmorphic node flow diagram connecting glowing nodes on slate canvas",
                        "camera_movement": "pan",
                        "transition_to_next": "dissolve",
                        "duration_seconds": 8,
                        "applied_skill_names": ["Kinetic Glassmorphic Tech Hook"],
                        "style_notes": "Remotion diagram/kinetic_text aligned to speech cues",
                    },
                    {
                        "order_index": 3,
                        "section_id": "outro",
                        "title": "Clarity Closing Horizon",
                        "narration_excerpt": "Built for clarity, speed, and human trust from day one.",
                        "production_engine": "ken_burns",
                        "visual_prompt": "Original warm dawn architectural horizon with clean frosted glass typography frame",
                        "camera_movement": "pull_out",
                        "transition_to_next": "fade",
                        "duration_seconds": 6,
                        "applied_skill_names": ["Kinetic Glassmorphic Tech Hook"],
                        "style_notes": "Gentle pull-out resolve",
                    },
                ],
            }
        elif "QualityEvaluationPayload" in schema_name:
            payload = {
                "overall_score": 0.91,
                "visual_consistency_score": 0.92,
                "character_consistency_score": 0.9,
                "continuity_score": 0.91,
                "narration_sync_score": 0.93,
                "pacing_score": 0.89,
                "summary": "Output matches creative direction, clean scene transitions, and synchronized narration.",
                "flagged_scenes": [],
                "skill_improvement_notes": [
                    "Maintain crisp 0.45s crossfade pacing on motion-graphic transitions."
                ],
            }
        else:
            is_devanagari = "devanagari" in user_prompt.lower()
            hook_text = (
                "कल्पना कीजिए एक ऐसी जगह जहाँ से रोशनी भी बाहर नहीं निकल सकती।"
                if is_devanagari
                else "Imagine karo ek aisi jagah jahan se light bhi escape nahi kar sakti."
            )
            body_text = (
                "वैज्ञानिकों ने कई दशकों की रिसर्च के बाद ब्लैक होल के रहस्यों को समझा है।"
                if is_devanagari
                else "Scientists ne decades ki research ke baad samjha ki black hole ki gravity space aur time dono ko bend kar deti hai."
            )
            payload = {
                "title": "Black Holes ka Asli Rahasya",
                "hook": hook_text,
                "sections": [
                    {
                        "section_id": "hook",
                        "title": "Opening Hook",
                        "purpose": "Hook viewer curiosity in first 15 seconds",
                        "narration_text": hook_text,
                        "curiosity_moment": "What happens if you cross the point of no return?",
                        "estimated_duration_seconds": 30,
                    },
                    {
                        "section_id": "discovery",
                        "title": "The Core Mystery",
                        "purpose": "Explain gravity and event horizon clearly",
                        "narration_text": body_text,
                        "curiosity_moment": "Why does time slow down near extreme mass?",
                        "estimated_duration_seconds": 120,
                    },
                    {
                        "section_id": "ending",
                        "title": "Conclusion & CTA",
                        "purpose": "Strong closing thought and subscribe CTA",
                        "narration_text": "Agli baar jab aap aasman dekhein, yaad rakhein ki universe abhi bhi apne sabse bade secrets chhupa kar baitha hai.",
                        "curiosity_moment": "Which cosmic mystery should we explore next?",
                        "estimated_duration_seconds": 30,
                    },
                ],
            }

        raw = json.dumps(payload)
        parsed = parse_structured_response(raw, response_schema, provider="mock", model=model)
        return ProviderCallResult(
            content_text=raw,
            parsed_json=parsed,
            grounding_urls=[],
            provider="mock",
            model=model,
            input_units=120,
            output_units=240,
            estimated_cost_usd=0.0,
        )

    async def analyze_multimodal_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        image_paths: list[Path] | None = None,
        video_path: Path | None = None,
        timeout_seconds: int = 120,
    ) -> ProviderCallResult:
        return await self.generate_structured(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=response_schema,
            enable_search=False,
            timeout_seconds=timeout_seconds,
        )
