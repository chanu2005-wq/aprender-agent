"""Offline tests for bounded planning and weekly budgets."""

import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from planner.agent import run
from planner.schemas import Goal, validate_plan_urls
from planner.tools import youtube


def goal():
    return Goal(skill="Python", level="Beginner", hours=2, weeks=4, style="Mixed")


def draft(count):
    return {"weeks": [{"theme": f"Week {i}", "objective": "Learn basics",
                       "query": f"Python {i}", "why": "Foundation",
                       "tasks": ["Read examples"], "practice": "Write a program"}
                      for i in range(count)], "changes": []}


def video(id="abc", minutes=60):
    return {"id": id, "title": "Python", "source": "Teacher", "minutes": minutes,
            "url": "https://www.youtube.com/watch?v=" + id}


class PlannerTests(IsolatedAsyncioTestCase):
    async def execute(self, replies, search, **kwargs):
        client = MagicMock()
        client.aio.models.generate_content = AsyncMock(side_effect=[
            MagicMock(text=json.dumps(r)) for r in replies])
        client.aio.aclose = AsyncMock()
        with patch("planner.agent.genai.Client", return_value=client), \
             patch.object(youtube, "search", new=AsyncMock(side_effect=search)) as mock:
            result = await run(goal(), kwargs.pop("emit", AsyncMock()), **kwargs)
        return result, client.aio.models.generate_content, mock

    async def test_bounded_selection_and_budget(self):
        videos = [video("a", 70), video("b", 70), video("long", 121)]
        result, calls, searches = await self.execute(
            [draft(4), {"video_ids": [["a", "b", "long", "invented"]] * 4}],
            [videos] * 4)
        self.assertEqual(calls.await_count, 2)
        self.assertEqual(searches.await_count, 4)
        for week in result["weeks"]:
            self.assertEqual([r["id"] for r in week["resources"]], ["a"])
            self.assertEqual(week["hours"], 2)
        validate_plan_urls(result)

    async def test_empty_results_allow_one_retry(self):
        result, calls, searches = await self.execute(
            [draft(4), {"video_ids": [[], [], [], []]}, {"video_ids": [["abc"]]}],
            [[], [], [], [], [video()]])
        self.assertEqual(calls.await_count, 3)
        self.assertEqual(searches.await_count, 5)
        self.assertEqual(len(result["weeks"][0]["resources"]), 1)

    async def test_replan_only_requests_tail(self):
        result, calls, searches = await self.execute(
            [draft(3), {"video_ids": [["abc"]] * 3}], [[video()]] * 3, from_week=2)
        self.assertEqual(len(result["weeks"]), 3)
        self.assertEqual(searches.await_count, 3)

    async def test_stream_reports_selected_video_and_budget(self):
        emit = AsyncMock()
        await self.execute([draft(4), {"video_ids": [["abc"]] * 4}],
                           [[video()]] * 4, emit=emit)
        events = [call.args for call in emit.await_args_list]
        self.assertIn(("video", "Week 1: selected Python (60 min)"), events)
        self.assertIn(("hours", "Week 1: 60 video minutes; 60 minutes for practice"), events)
        self.assertTrue(any(step == "search" and "Python 0" in detail for step, detail in events))

    async def test_wrong_week_count_rejected(self):
        with self.assertRaises(ValueError):
            await self.execute([draft(3)], [])

    async def test_invalid_selection_count_rejected(self):
        with self.assertRaises(ValueError):
            await self.execute([draft(4), {"video_ids": [[]]}], [[]] * 4)

class QuotaDiagnosticsTests(IsolatedAsyncioTestCase):
    def test_extracts_only_structured_fields(self):
        from planner.agent import _quota_details
        exc = Exception()
        exc.details = {"error": {"details": [
            {"violations": [{"quotaId": "RequestsPerDay"}]},
            {"retryDelay": "12s"},
            {"message": "ignored"},
        ]}}
        self.assertEqual(_quota_details(exc), (["RequestsPerDay"], ["12s"]))

    def test_missing_details(self):
        from planner.agent import _quota_details
        self.assertEqual(_quota_details(Exception()), ([], []))

class ModelConfigurationTests(IsolatedAsyncioTestCase):
    async def test_default_and_override_use_structured_output(self):
        import os
        from planner.agent import _gemini, Roadmap
        for setting, expected in ((None, "gemini-3.5-flash-lite"), ("custom-model", "custom-model")):
            with patch.dict(os.environ):
                if setting is None:
                    os.environ.pop("GEMINI_MODEL", None)
                else:
                    os.environ["GEMINI_MODEL"] = setting
                client = MagicMock()
                client.aio.models.generate_content = AsyncMock(
                    return_value=MagicMock(text=json.dumps(draft(4))))
                await _gemini(client, "test", Roadmap, "test")
                kwargs = client.aio.models.generate_content.await_args.kwargs
                self.assertEqual(kwargs["model"], expected)
                self.assertEqual(kwargs["config"].response_mime_type, "application/json")
                self.assertIs(kwargs["config"].response_schema, Roadmap)

    async def test_blank_model_fails_before_request(self):
        import os
        from planner.agent import _gemini, Roadmap
        client = MagicMock()
        client.aio.models.generate_content = AsyncMock()
        with patch.dict(os.environ, {"GEMINI_MODEL": " "}):
            with self.assertRaises(ValueError):
                await _gemini(client, "test", Roadmap, "test")
        client.aio.models.generate_content.assert_not_awaited()
