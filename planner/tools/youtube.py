"""YouTube Data API v3 client.

Search results are cached by query (quota is small). A search that returns
no videos is handled cleanly and returns an empty list (problem 4).
"""

import os
import logging
import time
import re
import httpx

from planner.service_errors import PlanningError, log_failure

logger = logging.getLogger(__name__)

API = "https://www.googleapis.com/youtube/v3/"
CACHE: dict[str, list] = {}

_DURATION_RE = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def minutes(iso: str | None) -> int:
    """Convert an ISO 8601 duration (e.g. PT4M32S) to whole minutes."""
    if not iso:
        return 0
    match = _DURATION_RE.match(iso)
    if not match:
        return 0
    days, hours, mins, secs = (int(x or 0) for x in match.groups())
    # Round up so a fractional minute cannot exceed the weekly budget.
    return days * 1440 + hours * 60 + mins + (secs + 59) // 60


async def _get(client, endpoint, params):
    started = time.monotonic()
    try:
        response = await client.get(endpoint, params=params)
        logger.info("youtube endpoint=%s status=%s elapsed=%.2fs retries=0",
                    endpoint, response.status_code, time.monotonic()-started)
        response.raise_for_status()
        return response
    except Exception as exc:
        response = getattr(exc, "response", None)
        status = response.status_code if response is not None else None
        reasons = []
        if response is not None and status in (403, 429):
            try:
                errors = response.json().get("error", {}).get("errors", [])
                reasons = sorted({e.get("reason") for e in errors if isinstance(e, dict)
                                  and e.get("reason") in (
                                      "quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded",
                                      "userRateLimitExceeded", "dailyLimitExceededUnreg")})
            except (ValueError, AttributeError, TypeError):
                pass
        retry = ()
        if response is not None:
            seconds = response.headers.get("Retry-After", "")
            if re.fullmatch(r"\d{1,8}", seconds):
                retry = (seconds + "s",)
        log_failure(logger, "youtube", exc, time.monotonic()-started, status, reasons, retry)
        if status == 429 or reasons:
            kind = "quota"
        elif isinstance(exc, (TimeoutError, httpx.TimeoutException)):
            kind = "timeout"
        elif status in (401, 403, 404):
            kind = "configuration"
        else:
            kind = "unavailable"
        raise PlanningError(kind) from None


async def search(query: str) -> list[dict]:
    """Search YouTube for learning videos. Results are cached by query."""
    key = query.lower().strip()
    if key in CACHE:
        return CACHE[key]

    auth = {"key": os.environ["YOUTUBE_API_KEY"]}
    async with httpx.AsyncClient(base_url=API, timeout=15) as client:
        r = await _get(client,
            "search",
            params={
                **auth,
                "q": query,
                "part": "id",
                "type": "video",
                "maxResults": 4,
                "safeSearch": "strict",
            },
        )
        r.raise_for_status()
        items = r.json().get("items", [])
        ids = ",".join(i["id"]["videoId"] for i in items)
        if not ids:
            CACHE[key] = []
            return []

        v = await _get(client,
            "videos",
            params={**auth, "id": ids, "part": "snippet,contentDetails"},
        )
        v.raise_for_status()
        CACHE[key] = [
            {
                "id": i["id"],
                "title": i["snippet"]["title"],
                "source": i["snippet"]["channelTitle"],
                "minutes": minutes(i["contentDetails"].get("duration")),
                "url": "https://www.youtube.com/watch?v=" + i["id"],
            }
            for i in v.json()["items"]
        ]
    return CACHE[key]
