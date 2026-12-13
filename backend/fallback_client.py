"""Operational provider failover. Controlled Gemini benchmarks use GeminiClient directly."""
import asyncio
import json
import os
import re
import time
from collections import deque
from contextlib import AsyncExitStack
from dataclasses import dataclass, replace

import httpx2
from dotenv import dotenv_values
from jsonschema import Draft202012Validator

from .model_client import (
    MODELS, ROOT, Attempt, ConfigurationError, GeminiClient, ModelResult, Usage,
    free_tier_key, retry_delay, strict_json,
)

ENDPOINTS = {
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
}
# Prefer the larger documented free request allowance before the smaller free pool.
DEFAULT_MODELS = {
    "groq": "qwen/qwen3.8-27b",
    "openrouter": "baidu/ernie-5.5-flash-preview:free",
    "openai": "gpt-6-luna",
}
REGULAR_COMPLETION_TOKENS = 1536
LONG_INPUT_BYTES = 3500
LONG_COMPLETION_TOKENS = 4096
GROQ_TOKEN_BUDGET = 7500
FAILOVER = {"rate_limited", "timeout", "network_error",
            "http_401", "http_402", "http_403", "http_404", "http_408", "http_500",
            "http_502", "http_503", "http_504"}


@dataclass(frozen=True)
class Route:
    provider: str
    key: str
    model: str


def configured_routes(*, ignore_opt_in_for: str | None = None):
    settings = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
    flags = {"openrouter": None, "groq": "CITYCARE_GROQ_FREE_TIER_CONFIRMED",
             "openai": "CITYCARE_OPENAI_PAID_ENABLED"}
    routes = []
    for provider, default in DEFAULT_MODELS.items():
        flag = flags[provider]
        key = (settings.get(f"{provider.upper()}_API_KEY") or "").strip()
        skip_flag = ignore_opt_in_for == provider
        if not key or (flag and not skip_flag and settings.get(flag) != "yes"):
            continue
        model = (settings.get(f"CITYCARE_{provider.upper()}_MODEL") or default).strip()
        if not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
            raise ConfigurationError(f"{provider.upper()}_API_KEY has invalid characters.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./:_-]{0,149}", model):
            raise ConfigurationError(f"The {provider} model identifier is invalid.")
        if provider == "openrouter" and not model.endswith(":free"):
            raise ConfigurationError("OpenRouter requires an explicit :free model identifier.")
        routes.append(Route(provider, key, model))
    return routes


def _tokens(data):
    data = data if isinstance(data, dict) else {}
    prompt = data.get("prompt_tokens_details") or {}
    completion = data.get("completion_tokens_details") or {}

    def count(mapping, name):
        value = mapping.get(name) if isinstance(mapping, dict) else None
        return value if type(value) is int and value >= 0 else None

    return Usage(count(data, "prompt_tokens"), count(data, "completion_tokens"),
                 count(completion, "reasoning_tokens"), count(prompt, "cached_tokens"),
                 count(data, "total_tokens"))


async def generate_chat(http, route, system, user, schema, *, on_response=None):
    body = {
        "model": route.model,
        "messages": [{"role": "system", "content": system + "\nReturn one JSON object."},
                     {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "max_completion_tokens": (LONG_COMPLETION_TOKENS if len(user.encode("utf-8")) > LONG_INPUT_BYTES
                                  else REGULAR_COMPLETION_TOKENS),
    }
    if route.provider == "openrouter":
        body["max_tokens"] = body.pop("max_completion_tokens")
        body["provider"] = {"require_parameters": True, "allow_fallbacks": False,
                            "max_price": {"prompt": 0, "completion": 0}}
        if route.model == "baidu/ernie-5.5-flash-preview:free":
            body["reasoning"] = {"enabled": False, "exclude": True}
        elif route.model in {"openai/gpt-oss-20b:free", "openai/gpt-oss-120b:free"}:
            body["reasoning"] = {"effort": "low", "exclude": True}
    if route.provider == "groq":
        if route.model == "qwen/qwen3.8-27b":
            body["reasoning_effort"] = "none"
        elif route.model in {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}:
            body["reasoning_effort"] = "low"
            body["reasoning_format"] = "hidden"
    if route.provider == "openai":
        body["store"] = False
        if re.fullmatch(r"(?:gpt-6-luna|gpt-5\.4-nano)(?:-\d{4}-\d{2}-\d{2})?", route.model):
            body["reasoning_effort"] = "none"
    start = time.monotonic()

    def finish(status, http_status=None, *, delay=None, usage=Usage(), output=None, version=None):
        ms = round((time.monotonic() - start) * 1000)
        attempt = Attempt(status, ms, http_status, delay, usage, route.provider, route.model)
        return ModelResult(route.model, ms, (attempt,), output, version, route.provider, delay)

    try:
        async with asyncio.timeout(45):
            response = await http.post(ENDPOINTS[route.provider], json=body,
                                       headers={"Authorization": f"Bearer {route.key}"})
    except (TimeoutError, httpx2.TimeoutException):
        return finish("timeout")
    except httpx2.RequestError:
        return finish("network_error")
    http_status = response.status_code
    if http_status == 429:
        return finish("rate_limited", 429, delay=retry_delay(response) or 60.0)
    if http_status != 200:
        return finish(f"http_{http_status}", http_status)

    raw = response.text
    if on_response:
        on_response(raw.replace(route.key, "[REDACTED]"))
    usage = Usage()
    try:
        result = strict_json(raw)
        usage = _tokens(result.get("usage"))
        if isinstance(result.get("error"), dict):
            code = result["error"].get("code")
            if code == 429:
                return finish("rate_limited", 429, delay=retry_delay(response) or 60.0, usage=usage)
            if type(code) is int and 400 <= code <= 599:
                return finish(f"http_{code}", code, usage=usage)
        choice, = result["choices"]
        message = choice["message"]
        if message.get("refusal") or choice["finish_reason"] == "content_filter":
            return finish("blocked", 200, usage=usage)
        if choice["finish_reason"] != "stop":
            status = "output_limit" if choice["finish_reason"] == "length" else "incomplete"
            return finish(status, 200, usage=usage)
        version = result["model"]
        allowed = {route.model}
        if route.provider == "openrouter":
            allowed.add(route.model.removesuffix(":free"))
        if version not in allowed and not (
                route.provider == "openai" and re.fullmatch(re.escape(route.model) + r"-\d{4}-\d{2}-\d{2}", version)):
            return finish("unexpected_model", 200, usage=usage)
        output = strict_json(message["content"])
        if (not isinstance(output, dict) or route.key in json.dumps(output, ensure_ascii=False)
                or not Draft202012Validator(schema).is_valid(output)):
            return finish("invalid_output", 200, usage=usage, version=version)
        return finish("ok", 200, usage=usage, output=output, version=version)
    except (ValueError, AttributeError, TypeError, KeyError, RecursionError):
        return finish("invalid_output", 200, usage=usage)


class ProviderRouter:
    def __init__(self, *, transport=None, gemini_factory=GeminiClient,
                 only_provider: str | None = None, model_override: str | None = None):
        self.cooldowns = {}
        self.groq_usage = deque()
        self.transport = transport
        self.gemini_factory = gemini_factory
        self.only_provider = only_provider
        self.model_override = model_override

    def defer_gemini(self, seconds):
        self.cooldowns["gemini"] = max(self.cooldowns.get("gemini", 0), time.monotonic() + seconds)

    def fallback_ready(self):
        return any(self.cooldowns.get(route.provider, 0) <= time.monotonic() for route in configured_routes())

    async def pace_groq(self, system, user):
        # Published free allowance is 8K tokens/minute. Estimate only the upcoming call;
        # account for completed calls using actual provider usage.
        estimated = (len(system.encode("utf-8")) + len(user.encode("utf-8"))) // 3 + 256
        while self.groq_usage:
            now = time.monotonic()
            while self.groq_usage and self.groq_usage[0][0] <= now:
                self.groq_usage.popleft()
            if not self.groq_usage or sum(tokens for _, tokens in self.groq_usage) + estimated <= GROQ_TOKEN_BUDGET:
                return
            await asyncio.sleep(max(0, self.groq_usage[0][0] - now))

    def record_groq_usage(self, usage):
        if usage.total_tokens is not None:
            self.groq_usage.append((time.monotonic() + 60,
                                    max(0, usage.total_tokens - (usage.cached_input_tokens or 0))))

    def __call__(self):
        return RoutedClient(self)


class RoutedClient:
    def __init__(self, router):
        self.router = router
        self.preferred = router.only_provider or "gemini"
        self.stack = AsyncExitStack()
        self.gemini = None

    async def __aenter__(self):
        await self.stack.__aenter__()
        try:
            routes = configured_routes(ignore_opt_in_for=self.router.only_provider)
            if self.router.only_provider:
                matched = [r for r in routes if r.provider == self.router.only_provider]
                if self.router.model_override:
                    matched = [replace(r, model=self.router.model_override) for r in matched]
                self.routes = matched
                self.has_gemini = self.router.only_provider == "gemini"
                if self.has_gemini:
                    free_tier_key()
                elif not self.routes:
                    raise ConfigurationError(f"{self.router.only_provider.upper()}_API_KEY is required.")
            else:
                self.routes = routes
                try:
                    free_tier_key()
                    self.has_gemini = True
                except ConfigurationError:
                    self.has_gemini = False
                    if not self.routes:
                        raise
            self.http = await self.stack.enter_async_context(httpx2.AsyncClient(
                timeout=httpx2.Timeout(45, connect=10), follow_redirects=False, trust_env=False,
                transport=self.router.transport))
        except BaseException:
            await self.stack.aclose()
            raise
        return self

    async def __aexit__(self, *exc):
        return await self.stack.__aexit__(*exc)

    async def generate(self, alias, system, user, schema, *, max_attempts, on_response=None):
        if max_attempts != 1:
            raise ValueError("The workflow supplies one attempt per provider and controls validation retries.")
        start = time.monotonic()
        routes = {route.provider: route for route in self.routes}
        order = (["gemini"] if self.has_gemini else []) + list(routes)
        if self.preferred in order:
            order.remove(self.preferred)
            order.insert(0, self.preferred)
        attempts = []
        pending = []
        last_result = None
        for provider in order:
            model = MODELS[alias].identifier if provider == "gemini" else routes[provider].model
            wait = self.router.cooldowns.get(provider, 0) - time.monotonic()
            if wait > 0:
                pending.append((wait, provider, model))
                continue
            responses = []
            if provider == "gemini":
                if self.gemini is None:
                    self.gemini = await self.stack.enter_async_context(self.router.gemini_factory())
                result = await self.gemini.generate(alias, system, user, schema, max_attempts=1,
                                                    on_response=responses.append)
            else:
                if provider == "groq":
                    await self.router.pace_groq(system, user)
                result = await generate_chat(self.http, routes[provider], system, user, schema,
                                             on_response=responses.append)
                if provider == "groq":
                    self.router.record_groq_usage(result.attempts[-1].usage)
            attempts.extend(replace(item, provider=provider, model=model) for item in result.attempts)
            last_result = result
            if result.status == "rate_limited":
                pause = max(1, result.attempts[-1].retry_after_s or 60)
                self.router.cooldowns[provider] = time.monotonic() + pause
                pending.append((pause, provider, model))
            if result.status not in FAILOVER:
                if result.status == "ok":
                    self.preferred = provider
                if on_response and responses:
                    on_response(responses[-1])
                return replace(result, provider=provider, attempts=tuple(attempts),
                               elapsed_ms=round((time.monotonic() - start) * 1000))
        elapsed_ms = round((time.monotonic() - start) * 1000)
        if pending and (last_result is None or last_result.status == "rate_limited"):
            wait, provider, model = min((max(1, self.router.cooldowns[name] - time.monotonic()), name, model)
                                        for _, name, model in pending)
            return ModelResult(model, elapsed_ms, tuple(attempts), None, provider=provider,
                               retry_after_s=wait, status_override="rate_limited")
        if last_result is not None:
            return replace(last_result, attempts=tuple(attempts), elapsed_ms=elapsed_ms)
        raise ConfigurationError("No provider is configured for this workflow.")
