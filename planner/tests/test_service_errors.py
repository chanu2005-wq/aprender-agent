from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from planner.agent import Roadmap, _gemini
from planner.service_errors import PlanningError
from planner.tools.youtube import _get
from planner.tests.test_views import _collect_events
from planner import views


class ServiceErrorTests(IsolatedAsyncioTestCase):
    async def test_gemini_quota_logs_only_structured_details(self):
        exc = Exception("private diagnostic")
        exc.code = 429
        exc.details = {"error": {"details": [
            {"violations": [{"quotaId": "RequestsPerDay"}]},
            {"retryDelay": "12s"},
        ]}}
        client = MagicMock()
        client.aio.models.generate_content = AsyncMock(side_effect=exc)
        with self.assertLogs("planner.agent", level="WARNING") as logs:
            with self.assertRaises(PlanningError) as caught:
                await _gemini(client, "test", Roadmap, "test")
        self.assertEqual(caught.exception.kind, "quota")
        output = " ".join(logs.output)
        for expected in ("service=gemini", "status=429", "RequestsPerDay", "12s", "elapsed=", "exception=Exception"):
            self.assertIn(expected, output)
        self.assertNotIn("private diagnostic", output)

    async def test_youtube_quota_and_configuration(self):
        for status, reason, kind in ((403, "quotaExceeded", "quota"),
                                     (403, "forbidden", "configuration"),
                                     (429, "", "quota")):
            response = httpx.Response(status, request=httpx.Request("GET", "https://example.invalid"),
                                      json={"error": {"errors": [{"reason": reason}], "message": "private diagnostic"}},
                                      headers={"Retry-After": "15"})
            client = MagicMock()
            client.get = AsyncMock(return_value=response)
            with self.assertLogs("planner.tools.youtube", level="WARNING") as logs:
                with self.assertRaises(PlanningError) as caught:
                    await _get(client, "search", {})
            self.assertEqual(caught.exception.kind, kind)
            self.assertIn("retry_delay=", " ".join(logs.output))
            self.assertNotIn("private diagnostic", " ".join(logs.output))

    async def test_timeout_and_stream_messages(self):
        client = MagicMock()
        client.aio.models.generate_content = AsyncMock(side_effect=TimeoutError())
        with self.assertLogs("planner.agent", level="WARNING"):
            with self.assertRaises(PlanningError) as caught:
                await _gemini(client, "test", Roadmap, "test")
        self.assertEqual(caught.exception.kind, "timeout")
        for kind in ("quota", "timeout", "configuration"):
            async def failing_job(emit):
                raise PlanningError(kind)

            with patch.object(views, "_missing_keys", return_value=[]):
                response = await views._stream_events(failing_job, None)
                events = await _collect_events(response)
            self.assertEqual(events, [{"error": str(PlanningError(kind))}])
