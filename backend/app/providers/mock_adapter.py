"""Deterministic offline mock adapter for automated Phase 2+ tests."""

from __future__ import annotations

import json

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
