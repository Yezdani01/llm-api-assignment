import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient
from openai import AsyncOpenAI

from main import app
from src.llm.provider import retry_after
from src.llm.settings import Settings, load_settings


def model_response(raw):
    return httpx.Response(
        200,
        json={
            "id": "test",
            "object": "chat.completion",
            "created": 1,
            "model": "test-model",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": raw}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 600, "completion_tokens": 60, "total_tokens": 660},
        },
    )


class PriorityEndpointTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        self.quarantine = Path(directory) / "quarantine.jsonl"
        self.settings = Settings(api_key="test", quarantine=self.quarantine)
        app.dependency_overrides[load_settings] = lambda: self.settings
        self.addCleanup(app.dependency_overrides.clear)
        self.client = stack.enter_context(TestClient(app))
        self.calls = []
        self.answers = []

        def provider(request):
            self.calls.append(json.loads(request.content))
            answer = self.answers.pop(0)
            if answer == "timeout":
                raise httpx.ReadTimeout("simulated timeout", request=request)
            return answer

        def make_client(settings):
            return AsyncOpenAI(
                api_key=settings.api_key, base_url=settings.base_url, max_retries=0,
                http_client=httpx.AsyncClient(transport=httpx.MockTransport(provider)),
            )

        stack.enter_context(patch("src.llm.decision.make_client", side_effect=make_client))
        self.sleep = stack.enter_context(patch("src.llm.provider.asyncio.sleep", new_callable=AsyncMock))
        stack.enter_context(patch("src.llm.provider.random.uniform", return_value=0.125))

    def submit(self, payload=None):
        return self.client.post("/prioritize", json=payload or {"text": "Draft the report"})

    def test_input_validation_happens_before_model_calls(self):
        for payload in ({}, {"text": 7}, {"text": "  "}, {"text": "x" * 2001}):
            with self.subTest(payload=payload):
                response = self.client.post("/prioritize", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertIn("text", response.json()["error"])
        self.assertEqual(self.calls, [])

    def test_stub_and_kill_switch_never_call_provider(self):
        for settings, mode in ((Settings(stub=True), "stub"), (Settings(stub=True, enabled=False), "disabled")):
            with self.subTest(mode=mode):
                self.settings = settings
                response = self.submit()
                self.assertEqual(response.json(), {"priority": "review", "confidence": 0.0})
                self.assertEqual(response.headers["X-LLM-Mode"], mode)
        self.assertEqual(self.calls, [])

    def test_live_output_is_validated_and_usage_is_logged(self):
        self.answers = [model_response('Here is the result: {"priority":"normal","confidence":0.9}')]
        with self.assertLogs("uvicorn.error", level="INFO") as logs:
            response = self.submit({"text": "Draft the report"})
        self.assertEqual(response.json(), {"priority": "normal", "confidence": 0.9})
        self.assertEqual(response.headers["X-LLM-Mode"], "live")
        messages = self.calls[0]["messages"]
        self.assertEqual(messages[0]["role"], "system")
        self.assertNotIn("Draft the report", messages[0]["content"])
        self.assertEqual(json.loads(messages[1]["content"]), {"text": "Draft the report"})
        event = json.loads(logs.records[0].getMessage())
        self.assertEqual((event["prompt_version"], event["repair_count"]), ("prioritize-v1", 0))
        self.assertEqual((event["input_tokens"], event["output_tokens"]), (600, 60))

    def test_invalid_output_repairs_once(self):
        self.answers = [
            model_response('{"priority":"unknown","confidence":0.8}'),
            model_response('```json\n{"priority":"review","confidence":0.25}\n```'),
        ]
        response = self.submit()
        self.assertEqual(response.json(), {"priority": "review", "confidence": 0.25})
        self.assertEqual(len(self.calls), 2)
        detail = json.loads(self.calls[1]["messages"][-1]["content"])
        self.assertIn("priority", detail["validation_error"])
        self.assertIn("unknown", detail["previous_output"])
        self.assertFalse(self.quarantine.exists())

    def test_two_bad_outputs_return_422_and_record_one_line(self):
        self.answers = [model_response("internal raw text"), model_response('{"priority":"review","confidence":0.9}')]
        response = self.submit()
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("internal raw text", response.text)
        record = json.loads(self.quarantine.read_text())
        self.assertEqual(record["prompt_version"], "prioritize-v1")
        self.assertEqual(len(record["attempts"]), 2)
        self.assertEqual(self.quarantine.stat().st_mode & 0o777, 0o600)

    def test_bad_request_and_bad_credentials_are_never_retried(self):
        for status in (400, 401, 403):
            with self.subTest(status=status):
                self.answers = [httpx.Response(status, json={"error": {"message": "private details"}})]
                response = self.submit()
                self.assertEqual(response.status_code, 502)
                self.assertNotIn("private details", response.text)
        self.assertEqual(len(self.calls), 3)
        self.sleep.assert_not_awaited()

    def test_rate_limit_retry_after_and_server_error_backoff(self):
        self.answers = [
            httpx.Response(429, headers={"Retry-After": "3"}, json={"error": {}}),
            httpx.Response(502, json={"error": {}}),
            model_response('{"priority":"normal","confidence":0.9}'),
        ]
        self.assertEqual(self.submit().status_code, 200)
        self.assertEqual([item.args[0] for item in self.sleep.await_args_list], [3, 2.125])
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(retry_after("Wed, 01 Jan 2020 00:00:00 GMT"), 0)

    def test_retry_after_beyond_budget_does_not_retry_early(self):
        self.answers = [httpx.Response(429, headers={"Retry-After": "600"}, json={"error": {}})]
        self.assertEqual(self.submit().status_code, 503)
        self.assertEqual(len(self.calls), 1)
        self.sleep.assert_not_awaited()

    def test_timeout_retries_are_bounded_and_return_504(self):
        self.answers = ["timeout"] * 4
        self.assertEqual(self.submit().status_code, 504)
        self.assertEqual([item.args[0] for item in self.sleep.await_args_list], [1.125, 2.125, 4.125])
        self.assertEqual(len(self.calls), 4)

    def test_missing_key_is_reported_without_network(self):
        self.settings = Settings()
        self.assertEqual(self.submit().status_code, 503)
        self.assertEqual(self.calls, [])

    def test_original_task_routes_still_work(self):
        response = self.client.post("/tasks", json={"title": "Week 7"})
        self.assertEqual(response.status_code, 201)
        path = f"/tasks/{response.json()['id']}"
        self.assertTrue(self.client.put(path, json={"done": True}).json()["done"])
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.get(path).status_code, 404)


if __name__ == "__main__":
    unittest.main()
