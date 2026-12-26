"""Async views for Aprender: /health, /, /api/plan, /api/replan.

Streaming:
  POST /api/plan   streams agent steps as SSE, then the plan or an error.
  POST /api/replan streams agent steps for the tail, then the merged plan.

CSRF is enforced (CsrfViewMiddleware is enabled; the index view sets the
csrftoken cookie). The index page's fetch sends X-CSRFToken. No csrf_exempt.

Rate limit: 5 plan/replan requests per minute per client IP, read behind
Render's proxy via X-Forwarded-For. Render's load balancer terminates SSL and
forwards requests to the app, so REMOTE_ADDR is Render's load-balancer IP (not
the client, never loopback) and X-Forwarded-For is set by that load balancer.
The rightmost X-Forwarded-For entry is the IP added by the last hop (Render's
load balancer), i.e. the real client IP; a client cannot forge it by prepending
a fake entry. On a direct/local connection (loopback REMOTE_ADDR) X-Forwarded-For
is ignored entirely.

A global daily plan limit (DAILY_PLAN_LIMIT, default 100) protects the API
quota across all clients.
"""

import asyncio
import datetime as _dt
import ipaddress
import json
import logging
import os
import time

from django.http import JsonResponse
from django.http.response import StreamingHttpResponse as StreamingResponse
from django.shortcuts import render
from django.middleware.csrf import get_token

from planner.agent import run as agent_run
from planner.service_errors import PlanningError
from planner.schemas import (
    Goal,
    Plan,
    ReplanRequest,
    Week,
    validate_plan_shape,
    validate_plan_urls,
)

logger = logging.getLogger(__name__)

MAX_SEARCHES = 6  # kept in agent; exported here for documentation
STREAM_TIMEOUT_SECONDS = 180
RATE_LIMIT = 5
RATE_WINDOW_SECONDS = 60
DAILY_PLAN_LIMIT = int(os.environ.get("DAILY_PLAN_LIMIT", "100"))

# In-memory rate limiter: ip -> [timestamps]. Single Render instance, so a
# process-local dict is fine. Protected by an asyncio lock.
_rate_lock = asyncio.Lock()
_rate_records: dict[str, list[float]] = {}

# Global daily plan counter: ISO date string -> count. Protected by an
# asyncio lock; resets automatically when the date changes.
_daily_lock = asyncio.Lock()
_daily_counts: dict[str, int] = {}


def get_client_ip(request) -> str:
    """Best-effort client IP, safe against forged X-Forwarded-For.

    On Render, the app sits behind Render's load balancer: REMOTE_ADDR is the
    load balancer (never the client, never loopback) and X-Forwarded-For is set
    by that load balancer. X-Forwarded-For lists hops left-to-right
    (client, proxy1, proxy2...), so the rightmost entry is the one added by the
    last hop -- Render's load balancer -- i.e. the real client IP. Taking the
    rightmost entry means a client cannot forge their IP by prepending a fake.

    On a direct/local connection REMOTE_ADDR is loopback, so X-Forwarded-For is
    ignored and REMOTE_ADDR is used instead.
    """
    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    xff = request.META.get("HTTP_X_FORWARDED_FOR")

    def _valid(ip: str) -> bool:
        try:
            ipaddress.ip_address(ip)
            return True
        except ValueError:
            return False

    # Direct/local connection: REMOTE_ADDR is loopback; never trust X-Forwarded-For.
    if remote:
        try:
            if ipaddress.ip_address(remote).is_loopback:
                return remote
        except ValueError:
            pass

    # Behind a proxy (Render's load balancer): REMOTE_ADDR is the proxy, not the
    # client. Trust X-Forwarded-For's rightmost entry, added by Render's LB.
    if xff:
        entries = [e.strip() for e in xff.split(",") if e.strip() and _valid(e.strip())]
        if entries:
            return entries[-1]

    # Fallback to REMOTE_ADDR when it is present and not loopback.
    if remote:
        return remote
    return "unknown"


def _daily_date() -> str:
    return _dt.date.today().isoformat()


async def _daily_limit_allowed() -> tuple[bool, int]:
    """Return (allowed, remaining) for the global daily plan limit.

    Increments the counter for today's date. Resets automatically on a new date.
    """
    today = _daily_date()
    async with _daily_lock:
        # Drop stale dates.
        keys = [k for k in _daily_counts if k != today]
        for k in keys:
            del _daily_counts[k]
        count = _daily_counts.get(today, 0) + 1
        _daily_counts[today] = count
        remaining = max(DAILY_PLAN_LIMIT - count, 0)
        return count <= DAILY_PLAN_LIMIT, remaining


async def _rate_allowed(request) -> tuple[str, bool]:
    """Return (ip, allowed). At most RATE_LIMIT requests per window per IP."""
    ip = get_client_ip(request)
    now = time.monotonic()
    async with _rate_lock:
        stamps = [t for t in _rate_records.get(ip, []) if now - t < RATE_WINDOW_SECONDS]
        if len(stamps) >= RATE_LIMIT:
            return ip, False
        stamps.append(now)
        _rate_records[ip] = stamps
    return ip, True


def _missing_keys() -> list[str]:
    return [k for k in ("GEMINI_API_KEY", "YOUTUBE_API_KEY") if not os.environ.get(k)]


async def _stream_events(job, request) -> StreamingResponse:
    """Stream `job(emit)` steps as SSE, then the plan or a clear error.

    Times out after STREAM_TIMEOUT_SECONDS and cancels the agent task if the
    browser disconnects.
    """
    missing = _missing_keys()
    if missing:
        logger.error("Missing required environment variables: %s", ", ".join(missing))
        async def gen():
            yield f'data: {json.dumps({"error": str(PlanningError("configuration"))})}\n\n'
        return StreamingResponse(gen(), content_type="text/event-stream", status=503)

    queue: asyncio.Queue = asyncio.Queue()

    async def emit(step: str, detail: str) -> None:
        await queue.put({"step": step, "detail": detail})

    async def work() -> None:
        try:
            result = await asyncio.wait_for(job(emit), STREAM_TIMEOUT_SECONDS)
            await queue.put({"plan": result})
        except asyncio.CancelledError:
            await queue.put({"error": "The request was cancelled."})
            raise
        except asyncio.TimeoutError:
            await queue.put(
                {"error": "The plan took too long to build. Please try again."}
            )
        except PlanningError as exc:
            await queue.put({"error": str(exc)})
        except Exception as exc:
            logger.error("agent failed exception=%s", type(exc).__name__)
            await queue.put(
                {"error": "We couldn't finish your plan. Please retry."}
            )
        await queue.put(None)

    async def gen():
        task = asyncio.create_task(work())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
        except (asyncio.CancelledError, GeneratorExit):
            # Browser disconnected: stop sending and cancel the agent task.
            pass
        finally:
            task.cancel()

    return StreamingResponse(gen(), content_type="text/event-stream")


def health(request):
    return JsonResponse({"ok": True})


def index(request):
    # Ensure the csrftoken cookie is set so the fetch-based API calls can send
    # X-CSRFToken. No csrf_exempt anywhere.
    get_token(request)
    return render(request, "index.html")


async def plan(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)

    _, allowed = await _rate_allowed(request)
    if not allowed:
        return JsonResponse(
            {"error": "Too many requests. Please wait a minute and try again."},
            status=429,
        )

    daily_ok, remaining = await _daily_limit_allowed()
    if not daily_ok:
        return JsonResponse(
            {
                "error": "The daily plan limit has been reached. Please try again tomorrow.",
                "remaining": 0,
            },
            status=429,
        )

    try:
        body = json.loads(request.body or "{}")
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({"error": "Invalid request body."}, status=400)

    try:
        goal = Goal.model_validate(body)
    except Exception:
        return JsonResponse(
            {"error": "Invalid inputs. Check skill, level, hours, weeks and style."},
            status=400,
        )

    async def job(emit):
        return await agent_run(goal, emit)

    return await _stream_events(job, request)


async def replan(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)

    _, allowed = await _rate_allowed(request)
    if not allowed:
        return JsonResponse(
            {"error": "Too many requests. Please wait a minute and try again."},
            status=429,
        )

    daily_ok, remaining = await _daily_limit_allowed()
    if not daily_ok:
        return JsonResponse(
            {
                "error": "The daily plan limit has been reached. Please try again tomorrow.",
                "remaining": 0,
            },
            status=429,
        )

    try:
        body = json.loads(request.body or "{}")
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({"error": "Invalid request body."}, status=400)

    try:
        req = ReplanRequest.model_validate(body)
    except Exception:
        return JsonResponse({"error": "Invalid replan request."}, status=400)

    # Problem 1 (replan side): validate the old plan's resource links before
    # trusting anything from the browser.
    try:
        validate_plan_urls(req.plan.model_dump())
    except Exception:
        return JsonResponse(
            {"error": "The saved plan contains invalid resource links."},
            status=400,
        )

    from_week = req.from_week
    old_plan = req.plan

    # Weeks before from_week are kept exactly unchanged, with their resources
    # carried over even though no new search has returned them.
    locked_weeks = list(old_plan.weeks[: from_week - 1])

    extra = (
        f"The learner wants to revise from week {from_week} onward. "
        f"Feedback: {req.feedback}."
    )

    async def job(emit):
        tail = await agent_run(req.goal, emit, extra=extra, from_week=from_week)
        tail_weeks = [Week.model_validate(w) for w in tail["weeks"]]
        combined = locked_weeks + tail_weeks
        changes = list(old_plan.changes) + list(tail.get("changes", []))
        return Plan(weeks=combined, changes=changes).model_dump()

    return await _stream_events(job, request)
