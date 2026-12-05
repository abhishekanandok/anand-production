"""The real current date for prompts, and detection of time-sensitive topics.

LLMs default to the year of their training data ("today, in 2025 ..."), so every text call
is told the actual date, and topics about "now" are researched on the live web first.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

_TODAY_OVERRIDE: date | None = None


def today() -> date:
    """Today's date (UTC). Tests may pin it with `set_today`."""
    return _TODAY_OVERRIDE or datetime.now(UTC).date()


def set_today(value: date | None) -> None:
    global _TODAY_OVERRIDE
    _TODAY_OVERRIDE = value


def human_date(d: date | None = None) -> str:
    d = d or today()
    return f"{d.strftime('%A')}, {d.day} {d.strftime('%B %Y')}"


def date_context_line(d: date | None = None) -> str:
    """Appended to every system prompt."""
    d = d or today()
    return (
        f"CURRENT DATE: today is {human_date(d)} (UTC); the current year is {d.year}. Your "
        f"training data is older than this. Never call an earlier year 'this year' or 'today', "
        f"never present old events as current, and when the topic depends on what is happening "
        f"now (news, prices, markets, records, 'latest', 'this year') use only the dated facts "
        f"you are given or find via search, never memory."
    )


# English + Hindi/Hinglish cues that the creator wants what is happening right now.
_TIME_WORDS = re.compile(
    r"\b(today|today's|tonight|yesterday|this (?:week|month|year|morning)|right now|latest|"
    r"breaking|headlines?|news|trending|viral|current(?:ly)?|just (?:happened|"
    r"announced)|recent(?:ly)?|new(?:est)? (?:study|paper|research|report|law|rule|policy)|"
    r"election|market crash|stock market|sensex|nifty|dow|nasdaq|crypto|bitcoin|price of|"
    r"aaj|abhi|taaza|taza|khabar|kal ka)\b"
    r"|आज|अभी|ताज़ा|ताजा|खबर|ख़बर|समाचार|हाल ही",
    re.IGNORECASE,
)


def is_time_sensitive(*texts: str | None, d: date | None = None) -> bool:
    """True when the brief is about current events (or names this/next year)."""
    blob = " ".join(t for t in texts if t)
    if not blob.strip():
        return False
    year = (d or today()).year
    if re.search(rf"\b({year}|{year + 1})\b", blob):
        return True
    return bool(_TIME_WORDS.search(blob))


def parse_date(value: str | None) -> date | None:
    """Best-effort ISO / 'YYYY-MM' / 'YYYY' parse of a published date."""
    raw = str(value or "").strip()
    if not raw:
        return None
    for fmt, size in (("%Y-%m-%d", 10), ("%Y-%m", 7), ("%Y", 4)):
        try:
            return datetime.strptime(raw[:size], fmt).date()
        except ValueError:
            continue
    return None
