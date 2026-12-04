"""Provider fallback tests use transport doubles and never send data externally."""
import json
import unittest
from unittest.mock import patch

import httpx2

from backend.fallback_client import ProviderRouter, configured_routes
from backend.model_client import GeminiClient

CONFIG = {
    "GEMINI_API_KEY": "gemini-test-key",
    "CITYCARE_GEMINI_FREE_TIER_CONFIRMED": "yes",
    "OPENROUTER_API_KEY": "openrouter-test-key",
    "CITYCARE_OPENROUTER_MODEL": "baidu/ernie-5.5-flash-preview:free",
    "CITYCARE_GROQ_MODEL": "qwen/qwen3.8-27b",
    "CITYCARE_OPENAI_MODEL": "gpt-6-luna",
    "GROQ_API_KEY": "groq-test-key",
    "CITYCARE_GROQ_FREE_TIER_CONFIRMED": "yes",
    "OPENAI_API_KEY": "openai-test-key",
    "CITYCARE_OPENAI_PAID_ENABLED": "no",
}
SCHEMA = {"type": "object", "properties": {"probe": {"type": "string"}},
          "required": ["probe"], "additionalProperties": False}


def answer(model, content='{"probe":"ok"}'):
    return httpx2.Response(200, json={"model": model,
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20,
                  "completion_tokens_details": {"reasoning_tokens": 6}}})


class FallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_rate_limit_uses_openrouter_and_remembers_provider(self):
        calls = []

        def respond(request):
            calls.append(request.url.host)
            if request.url.host == "generativelanguage.googleapis.com":
                return httpx2.Response(429, headers={"Retry-After": "120"})
            if request.url.host == "api.groq.com":
                return httpx2.Response(429, headers={"Retry-After": "120"})
            self.assertEqual(request.headers["authorization"], "Bearer openrouter-test-key")
            payload = json.loads(request.content)
            self.assertEqual(payload["provider"]["max_price"], {"prompt": 0, "completion": 0})
            self.assertFalse(payload["provider"]["allow_fallbacks"])
            self.assertEqual(payload["model"], "baidu/ernie-5.5-flash-preview:free")
            self.assertEqual(payload["reasoning"], {"enabled": False, "exclude": True})
            self.assertEqual(payload["max_tokens"], 1536)
            return answer("baidu/ernie-5.5-flash-preview")

        transport = httpx2.MockTransport(respond)
        with patch.dict("os.environ", CONFIG):
            router = ProviderRouter(transport=transport, gemini_factory=lambda: GeminiClient(transport=transport))
            async with router() as client:
                first = await client.generate("fast", "system", "input", SCHEMA, max_attempts=1)
                second = await client.generate("fast", "system", "input", SCHEMA, max_attempts=1)
            async with router() as client:
                third = await client.generate("fast", "system", "input", SCHEMA, max_attempts=1)
        self.assertEqual(first.output, {"probe": "ok"})
        self.assertEqual(first.provider, "openrouter")
        self.assertEqual(first.attempts[0].provider, "gemini")
        self.assertEqual(first.attempts[0].status, "rate_limited")
        self.assertEqual(first.attempts[1].provider, "groq")
        self.assertEqual(first.attempts[2].usage.thinking_tokens, 6)
        self.assertEqual(second.provider, "openrouter")
        self.assertEqual(third.provider, "openrouter")
        self.assertEqual(calls, ["generativelanguage.googleapis.com", "api.groq.com"]
                         + ["openrouter.ai"] * 3)

    async def test_groq_invalid_json_preserves_gate_and_never_reaches_openai(self):
        def respond(request):
            self.assertEqual(request.url.host, "api.groq.com")
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "qwen/qwen3.8-27b")
            self.assertEqual(payload["reasoning_effort"], "none")
            self.assertEqual(payload["max_completion_tokens"], 1536)
            return answer("qwen/qwen3.8-27b", '{"probe":"one","probe":"two"}')

        with patch.dict("os.environ", CONFIG | {"CITYCARE_OPENAI_PAID_ENABLED": "yes"}):
            router = ProviderRouter(transport=httpx2.MockTransport(respond))
            router.defer_gemini(100)
            async with router() as client:
                result = await client.generate("fast", "system", "input", SCHEMA, max_attempts=1)
        self.assertEqual(result.status, "invalid_output")
        self.assertEqual([item.provider for item in result.attempts], ["groq"])

    async def test_openai_requests_require_explicit_opt_in(self):
        def respond(request):
            self.assertEqual(request.url.host, "api.openai.com")
            body = json.loads(request.content)
            self.assertFalse(body["store"])
            self.assertEqual(body["reasoning_effort"], "none")
            self.assertEqual(body["max_completion_tokens"], 4096)
            return answer("gpt-6-luna")

        settings = CONFIG | {"OPENROUTER_API_KEY": "", "GROQ_API_KEY": ""}
        with patch.dict("os.environ", settings):
            router = ProviderRouter(transport=httpx2.MockTransport(respond))
            router.defer_gemini(100)
            self.assertFalse(router.fallback_ready())
            async with router() as client:
                result = await client.generate("fast", "system", "input", SCHEMA, max_attempts=1)
            self.assertEqual(result.status, "rate_limited")
            self.assertEqual(result.attempts, ())
        with patch.dict("os.environ", settings | {"CITYCARE_OPENAI_PAID_ENABLED": "yes"}):
            self.assertTrue(router.fallback_ready())
            async with router() as client:
                result = await client.generate("fast", "system", "x" * 4000, SCHEMA, max_attempts=1)
            self.assertEqual(result.provider, "openai")
            self.assertEqual(result.status, "ok")

    def test_paid_openrouter_model_is_blocked_and_groq_needs_confirmation(self):
        with patch.dict("os.environ", CONFIG | {"CITYCARE_OPENROUTER_MODEL": "openai/gpt-oss-120b"}):
            with self.assertRaisesRegex(ValueError, "explicit :free"):
                configured_routes()
        with patch.dict("os.environ", CONFIG | {"CITYCARE_GROQ_FREE_TIER_CONFIRMED": "no"}):
            self.assertEqual([route.provider for route in configured_routes()], ["openrouter"])


if __name__ == "__main__":
    unittest.main()
