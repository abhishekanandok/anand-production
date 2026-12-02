"""Optional Tavily grounded web research helper."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


async def fetch_tavily_sources(
    *,
    api_key: str | None,
    query: str,
    max_results: int = 5,
    timeout_seconds: int = 20,
) -> list[dict[str, str]]:
    """Query Tavily search when TAVILY_API_KEY is configured; returns validated source dicts."""
    key = (api_key or "").strip()
    if not key:
        return []
    try:
        async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": key,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": max(1, min(10, max_results)),
                    "include_answer": False,
                },
            )
            if resp.status_code != 200:
                logger.warning(
                    "Tavily search returned status %s; continuing without it.", resp.status_code
                )
                return []
            data: dict[str, Any] = resp.json()
            out: list[dict[str, str]] = []
            for item in data.get("results") or []:
                url = str(item.get("url") or "").strip()
                title = str(item.get("title") or "").strip()
                if url.startswith(("http://", "https://")) and title:
                    out.append(
                        {
                            "title": title[:300],
                            "url": url[:2000],
                            "publisher": "Tavily Web Search",
                            "snippet": str(item.get("content") or "")[:900],
                        }
                    )
            return out
    except httpx.HTTPError as exc:
        logger.warning("Tavily web search skipped (%s).", type(exc).__name__)
        return []
