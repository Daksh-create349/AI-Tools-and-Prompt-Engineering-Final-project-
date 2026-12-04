"""Local transport and checkpoint tests. These make no external API calls."""

import asyncio
import csv
import io
import json
import os
import sqlite3
import unittest
from argparse import Namespace
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx2

from backend.model_client import Attempt, ConfigurationError, GeminiClient, MODELS, ModelResult, Usage
from evaluation import model_batch
from prompts.render_prompt import build_messages

TEST_KEY = "local-test-double-placeholder"
SCHEMA = model_batch.SMOKE_SCHEMA


class ClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = patch.dict(os.environ, {
            "GEMINI_API_KEY": TEST_KEY, "CITYCARE_GEMINI_FREE_TIER_CONFIRMED": "yes",
        })
        env.start()
        self.addCleanup(env.stop)

    async def test_both_pinned_models_use_json_and_record_reported_usage(self):
        for alias, model in MODELS.items():
            def handler(request):
                self.assertTrue(request.url.path.endswith(f"{model.identifier}:generateContent"))
                self.assertEqual(request.headers["x-goog-api-key"], TEST_KEY)
                self.assertEqual(request.url.query, b"")
                body = json.loads(request.content)
                self.assertFalse(body["store"])
                settings = body["generationConfig"]
                self.assertEqual(settings["responseMimeType"], "application/json")
                self.assertEqual(settings["thinkingConfig"]["thinkingLevel"], model.thinking_level)
                self.assertEqual(settings["responseJsonSchema"]["required"], ["probe"])
                self.assertNotIn("tools", body)
                return httpx2.Response(200, json={
                    "modelVersion": model.identifier,
                    "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 4, "thoughtsTokenCount": 3},
                    "candidates": [{"finishReason": "STOP", "content": {"parts": [
                        {"thought": True, "text": "discarded test-double text"},
                        {"text": '{"probe":"citycare_connectivity"}'},
                    ]}}],
                })

            async with GeminiClient(transport=httpx2.MockTransport(handler)) as client:
                result = await client.generate(alias, "system", "user", SCHEMA)
            self.assertEqual(result.status, "ok")
            self.assertEqual(result.model_version, model.identifier)
            self.assertEqual(result.output, {"probe": "citycare_connectivity"})
            self.assertEqual(result.attempts[0].usage, Usage(input_tokens=12, output_tokens=4, thinking_tokens=3))

    async def test_missing_free_tier_confirmation_blocks_initialization(self):
        with patch.dict(os.environ, {"CITYCARE_GEMINI_FREE_TIER_CONFIRMED": "no"}):
            with self.assertRaises(ConfigurationError):
                GeminiClient(transport=httpx2.MockTransport(lambda _: self.fail("Network attempted")))

    async def test_rate_limit_reads_provider_hint_without_logging_response_body(self):
        transport = httpx2.MockTransport(lambda _: httpx2.Response(429, json={
            "error": {"message": TEST_KEY, "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "19.5s"}
            ]}
        }))
        async with GeminiClient(transport=transport) as client:
            with self.assertLogs("backend.model_client", level="WARNING") as captured:
                result = await client.generate("fast", "system", "user", SCHEMA)
        self.assertEqual(result.status, "rate_limited")
        self.assertEqual(len(result.attempts), 1)
        self.assertEqual(result.attempts[0].retry_after_s, 19.5)
        self.assertNotIn(TEST_KEY, "\n".join(captured.output))

    async def test_repair_is_bounded_and_duplicate_keys_are_rejected(self):
        seen = []

        def handler(request):
            seen.append(json.loads(request.content))
            return httpx2.Response(200, json={"candidates": [{
                "finishReason": "STOP", "content": {"parts": [
                    {"text": '{"probe":"citycare_connectivity","probe":"citycare_connectivity"}'}
                ]},
            }]})

        async with GeminiClient(transport=httpx2.MockTransport(handler)) as client:
            with self.assertLogs("backend.model_client", level="WARNING"):
                result = await client.generate("fast", "system", "user", SCHEMA)
        self.assertEqual(result.status, "invalid_output")
        self.assertEqual(len(seen), 2)
        self.assertIn("failed validation", seen[1]["systemInstruction"]["parts"][1]["text"])
        self.assertIsNone(result.output)

    async def test_deadline_cancels_slow_transport(self):
        async def handler(_):
            await asyncio.sleep(1)
            self.fail("Expected deadline to interrupt the request")

        async with GeminiClient(timeout_s=0.01, transport=httpx2.MockTransport(handler)) as client:
            with self.assertLogs("backend.model_client", level="WARNING"):
                result = await client.generate("fast", "system", "user", SCHEMA, max_attempts=1)
        self.assertEqual(result.status, "timeout")
        self.assertIsNone(result.attempts[0].http_status)


class BatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_reopen_checkpoint_skips_completed_and_preserves_usage(self):
        calls = []
        prepared = {
            key: build_messages("main", {"case_id": key, "complaint_text": "Test double input."})
            for key in ("CCG-0001", "CCG-0002")
        }

        class ClientDouble:
            def __init__(self, **_):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                pass

            async def generate(self, alias, _system, user, _schema, **kwargs):
                calls.append(json.loads(user)["case_id"])
                attempt = Attempt("ok", 8, 200, usage=Usage(total_tokens=25))
                kwargs["on_attempt"](attempt)
                return ModelResult(MODELS[alias].identifier, 10, (attempt,), {"fixture": True})

        args = Namespace(run="resume-test", split="development", model="fast", max_cases=1,
                         output_limit=4096, requeue_interrupted=False)
        with (TemporaryDirectory() as path, patch.object(model_batch, "RUNS", Path(path)),
              patch.object(model_batch, "prepare_cases", return_value=prepared),
              patch.object(model_batch, "GeminiClient", ClientDouble),
              redirect_stdout(io.StringIO())):
            await model_batch.batch(args)
            await model_batch.batch(args)
            await model_batch.batch(args)
            self.assertEqual(calls, ["CCG-0001", "CCG-0002"])
            with closing(sqlite3.connect(Path(path) / "resume-test.sqlite3")) as db:
                total = db.execute("SELECT COUNT(*) FROM cases WHERE state='completed'").fetchone()[0]
            self.assertEqual(total, 2)
            attempt_output = io.StringIO()
            with redirect_stdout(attempt_output):
                model_batch.export(Namespace(run="resume-test", attempts=True))
            rows = list(csv.DictReader(io.StringIO(attempt_output.getvalue())))
            self.assertEqual([row["total_tokens"] for row in rows], ["25", "25"])
            self.assertEqual({row["model"] for row in rows}, {MODELS["fast"].identifier})
            args.model = "reasoning"
            with self.assertRaises(model_batch.BatchError):
                await model_batch.batch(args)
