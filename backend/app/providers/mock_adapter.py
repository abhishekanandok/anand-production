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
