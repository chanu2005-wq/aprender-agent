"""Tests for the async /api/plan and /api/replan views (P3).

The agent is mocked; we exercise SSE streaming, rate limiting, missing keys,
bad input, replan locked-week preservation, and X-Forwarded-For IP handling.
"""

import json
import os
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from planner import views
from planner.schemas import Goal


def make_request(method="POST", body=b"{}", remote="1.2.3.4", xff=None):
    class R:
        pass

    r = R()
    r.method = method
    r.body = body
    r.META = {"REMOTE_ADDR": remote}
    if xff is not None:
        r.META["HTTP_X_FORWARDED_FOR"] = xff
    return r


async def fake_agent(goal, emit, extra="", from_week=1):
    """Mock agent: emits two steps, then returns `goal.weeks` weeks."""
    await emit("roadmap", "drafting the roadmap")
    await emit("search", "searching: python")
    weeks = []
    for i in range(from_week, goal.weeks + 1):
        weeks.append({
            "theme": f"Week {i}",
            "objective": f"objective {i}",
            "hours": 2.0,
            "resources": [],
            "why": "why",
            "tasks": ["task"],
            "practice": "practice",
        })
    return {"weeks": weeks, "changes": [f"change {i}" for i in range(from_week, goal.weeks + 1)]}


async def _collect_events(response):
    parts = []
    async for chunk in response.streaming_content:
        parts.append(chunk.decode() if isinstance(chunk, bytes) else chunk)
    text = "".join(parts)
    events = []
    for block in text.split("\n\n"):
        if block.startswith("data: "):
            events.append(json.loads(block[len("data: "):]))
    return events


class ViewStreamTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        os.environ["GEMINI_API_KEY"] = "test-key"
        os.environ["YOUTUBE_API_KEY"] = "test-key"
        views._rate_records.clear()

    async def asyncTearDown(self):
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("YOUTUBE_API_KEY", None)
        views._rate_records.clear()

    async def test_plan_streams_events_one_at_a_time(self):
        request = make_request(body=json.dumps({
            "skill": "Python", "level": "Beginner", "hours": 8, "weeks": 4,
            "style": "Mixed",
        }).encode())
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=fake_agent)):
            response = await views.plan(request)
            events = await _collect_events(response)
        self.assertEqual(response.status_code, 200)
        steps = [e for e in events if "step" in e]
        plans = [e for e in events if "plan" in e]
        errors = [e for e in events if "error" in e]
        self.assertEqual(errors, [])
        self.assertEqual(len(plans), 1)
        # Events arrive one at a time: roadmap, then search, then plan.
        self.assertEqual([s["step"] for s in steps], ["roadmap", "search"])
        self.assertEqual(len(plans[0]["plan"]["weeks"]), 4)

    async def test_plan_bad_input(self):
        request = make_request(body=b"not json")
        response = await views.plan(request)
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", json.loads(response.content))

    async def test_plan_missing_fields(self):
        request = make_request(body=json.dumps({"skill": "Py"}).encode())
        response = await views.plan(request)
        self.assertEqual(response.status_code, 400)

    async def test_plan_missing_api_keys(self):
        with patch.object(views, "_missing_keys", return_value=["GEMINI_API_KEY"]):
            request = make_request(body=json.dumps({
                "skill": "Python", "level": "Beginner", "hours": 8, "weeks": 4,
                "style": "Mixed",
            }).encode())
            response = await views.plan(request)
            events = await _collect_events(response)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(len(events), 1)
        self.assertIn("error", events[0])

    async def test_rate_limit_per_ip(self):
        body = json.dumps({
            "skill": "Python", "level": "Beginner", "hours": 8, "weeks": 4,
            "style": "Mixed",
        }).encode()
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=fake_agent)):
            # 5 allowed from the same IP.
            for _ in range(5):
                resp = await views.plan(make_request(body=body, remote="9.9.9.9"))
                self.assertEqual(resp.status_code, 200)
            # 6th is rate limited.
            resp = await views.plan(make_request(body=body, remote="9.9.9.9"))
            self.assertEqual(resp.status_code, 429)
            self.assertIn("error", json.loads(resp.content))
        # A different IP is not affected.
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=fake_agent)):
            resp = await views.plan(make_request(body=body, remote="8.8.8.8"))
            self.assertEqual(resp.status_code, 200)


class ReplanTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        os.environ["GEMINI_API_KEY"] = "test-key"
        os.environ["YOUTUBE_API_KEY"] = "test-key"
        views._rate_records.clear()

    async def asyncTearDown(self):
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("YOUTUBE_API_KEY", None)
        views._rate_records.clear()

    def _old_plan_body(self, from_week):
        old = {
            "goal": {"skill": "Python", "level": "Beginner", "hours": 8,
                     "weeks": 4, "style": "Mixed"},
            "plan": {
                "weeks": [
                    {
                        "theme": "Locked Week 1",
                        "objective": "obj1",
                        "hours": 2.0,
                        "resources": [{
                            "id": "v1", "title": "T", "source": "S",
                            "minutes": 10, "url": "https://www.youtube.com/watch?v=v1"
                        }],
                        "why": "w1", "tasks": ["t1"], "practice": "p1",
                    },
                    {
                        "theme": "Locked Week 2",
                        "objective": "obj2",
                        "hours": 2.0,
                        "resources": [],
                        "why": "w2", "tasks": ["t2"], "practice": "p2",
                    },
                    {"theme": "Old 3", "objective": "o3", "hours": 2.0,
                     "resources": [], "why": "w3", "tasks": [], "practice": "p3"},
                    {"theme": "Old 4", "objective": "o4", "hours": 2.0,
                     "resources": [], "why": "w4", "tasks": [], "practice": "p4"},
                ],
                "changes": ["old change"],
            },
            "from_week": from_week,
            "feedback": "too hard",
        }
        return json.dumps(old).encode()

    async def test_replan_keeps_locked_weeks_unchanged(self):
        request = make_request(body=self._old_plan_body(3))
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=fake_agent)):
            response = await views.replan(request)
            events = await _collect_events(response)
        self.assertEqual(response.status_code, 200)
        plans = [e for e in events if "plan" in e]
        self.assertEqual(len(plans), 1)
        weeks = plans[0]["plan"]["weeks"]
        # Weeks 1-2 are locked and exactly unchanged (with resources carried over).
        self.assertEqual(weeks[0]["theme"], "Locked Week 1")
        self.assertEqual(len(weeks[0]["resources"]), 1)
        self.assertEqual(weeks[0]["resources"][0]["id"], "v1")
        self.assertEqual(weeks[1]["theme"], "Locked Week 2")
        # Weeks 3-4 come from the (mocked) agent tail.
        self.assertEqual(weeks[2]["theme"], "Week 3")
        self.assertEqual(weeks[3]["theme"], "Week 4")

    async def test_replan_invalid_resource_link_rejected(self):
        old = json.dumps({
            "goal": {"skill": "Python", "level": "Beginner", "hours": 8,
                     "weeks": 4, "style": "Mixed"},
            "plan": {
                "weeks": [
                    {"theme": "W1", "objective": "o", "hours": 2.0,
                     "resources": [{"url": "https://evil.example.com/x"}],
                     "why": "w", "tasks": [], "practice": "p"},
                    {"theme": "W2", "objective": "o", "hours": 2.0,
                     "resources": [], "why": "w", "tasks": [], "practice": "p"},
                    {"theme": "W3", "objective": "o", "hours": 2.0,
                     "resources": [], "why": "w", "tasks": [], "practice": "p"},
                    {"theme": "W4", "objective": "o", "hours": 2.0,
                     "resources": [], "why": "w", "tasks": [], "practice": "p"},
                ],
                "changes": [],
            },
            "from_week": 2,
            "feedback": "x",
        }).encode()
        request = make_request(body=old)
        response = await views.replan(request)
        self.assertEqual(response.status_code, 400)

    async def test_replan_bad_input(self):
        response = await views.replan(make_request(body=b"not json"))
        self.assertEqual(response.status_code, 400)

    async def test_feedback_is_forwarded(self):
        agent = AsyncMock(side_effect=fake_agent)
        with patch.object(views, "agent_run", new=agent):
            response = await views.replan(make_request(body=self._old_plan_body(2)))
            events = await _collect_events(response)
        self.assertTrue(any("plan" in event for event in events))
        self.assertEqual(agent.await_args.kwargs["from_week"], 2)
        self.assertIn("too hard", agent.await_args.kwargs["extra"])

    async def test_fell_behind_from_week_two_preserves_week_one(self):
        body = json.loads(self._old_plan_body(2))
        body["feedback"] = "I fell behind"
        agent = AsyncMock(side_effect=fake_agent)
        with patch.object(views, "agent_run", new=agent):
            response = await views.replan(make_request(body=json.dumps(body).encode()))
            events = await _collect_events(response)
        plan = next(event["plan"] for event in events if "plan" in event)
        self.assertEqual(plan["weeks"][0], body["plan"]["weeks"][0])
        self.assertEqual([w["theme"] for w in plan["weeks"][1:]],
                         ["Week 2", "Week 3", "Week 4"])
        self.assertEqual(agent.await_args.kwargs["from_week"], 2)
        self.assertIn("I fell behind", agent.await_args.kwargs["extra"])

    async def test_replan_error_does_not_return_or_mutate_plan(self):
        body = json.loads(self._old_plan_body(2))
        body["feedback"] = "I fell behind"
        original = json.dumps(body, sort_keys=True)
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=RuntimeError("unavailable"))), \
             self.assertLogs("planner.views", level="ERROR"):
            response = await views.replan(make_request(body=json.dumps(body).encode()))
            events = await _collect_events(response)
        self.assertTrue(any("error" in event for event in events))
        self.assertFalse(any("plan" in event for event in events))
        self.assertEqual(json.dumps(body, sort_keys=True), original)

    async def test_invalid_replan_fields_are_rejected(self):
        for field, value in (
            ("feedback", None), ("feedback", "x" * 501),
            ("from_week", 5), ("plan", {"weeks": []}),
            ("goal", {"skill": "Python"}),
        ):
            with self.subTest(field=field):
                body = json.loads(self._old_plan_body(2))
                if value is None:
                    del body[field]
                else:
                    body[field] = value
                response = await views.replan(make_request(body=json.dumps(body).encode()))
                self.assertEqual(response.status_code, 400)


class ClientIPTests(IsolatedAsyncioTestCase):
    def test_behind_proxy_uses_xff(self):
        # Render's load balancer sets X-Forwarded-For to the real client IP.
        req = make_request(remote="10.0.0.5", xff="203.0.113.7")
        ip = views.get_client_ip(req)
        self.assertEqual(ip, "203.0.113.7")

    def test_client_cannot_forge_ip_via_forwarded_for(self):
        # Client prepends a fake; Render's LB appends the real client IP
        # (rightmost). We must NOT return the client's fake (leftmost).
        req = make_request(remote="10.0.0.5", xff="1.2.3.4, 203.0.113.7")
        ip = views.get_client_ip(req)
        self.assertEqual(ip, "203.0.113.7")
        self.assertNotEqual(ip, "1.2.3.4")

    def test_direct_connection_ignores_forged_xff(self):
        # REMOTE_ADDR is loopback (direct/local): forged X-Forwarded-For ignored.
        req = make_request(remote="127.0.0.1", xff="203.0.113.99")
        ip = views.get_client_ip(req)
        self.assertEqual(ip, "127.0.0.1")

    def test_no_xff_uses_remote_addr(self):
        req = make_request(remote="1.2.3.4")
        ip = views.get_client_ip(req)
        self.assertEqual(ip, "1.2.3.4")


class DailyLimitTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        os.environ["GEMINI_API_KEY"] = "test-key"
        os.environ["YOUTUBE_API_KEY"] = "test-key"
        views._rate_records.clear()
        views._daily_counts.clear()
        self._orig_daily_limit = views.DAILY_PLAN_LIMIT
        views.DAILY_PLAN_LIMIT = 3

    async def asyncTearDown(self):
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("YOUTUBE_API_KEY", None)
        views._rate_records.clear()
        views._daily_counts.clear()
        views.DAILY_PLAN_LIMIT = self._orig_daily_limit

    def _plan_body(self):
        return json.dumps({
            "skill": "Python", "level": "Beginner", "hours": 8, "weeks": 4,
            "style": "Mixed",
        }).encode()

    async def test_daily_limit_allows_under_limit(self):
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=fake_agent)):
            for i in range(3):
                resp = await views.plan(make_request(body=self._plan_body(), remote="1.2.3.4"))
                self.assertEqual(resp.status_code, 200, f"request {i+1} should be allowed")

    async def test_daily_limit_rejects_over_limit(self):
        body = self._plan_body()
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=fake_agent)):
            for _ in range(3):
                await views.plan(make_request(body=body, remote="1.2.3.4"))
            resp = await views.plan(make_request(body=body, remote="1.2.3.4"))
        self.assertEqual(resp.status_code, 429)
        self.assertIn("daily plan limit", json.loads(resp.content)["error"].lower())

    async def test_daily_limit_is_global_across_ips(self):
        body = self._plan_body()
        with patch.object(views, "agent_run", new=AsyncMock(side_effect=fake_agent)):
            # Use up the limit from one IP.
            for _ in range(3):
                await views.plan(make_request(body=body, remote="1.1.1.1"))
            # A different IP is also blocked (global limit).
            resp = await views.plan(make_request(body=body, remote="2.2.2.2"))
        self.assertEqual(resp.status_code, 429)

