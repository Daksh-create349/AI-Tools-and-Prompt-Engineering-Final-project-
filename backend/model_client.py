"""Structured, non-streaming Gemini Developer API client for synthetic CityCare calls."""

import asyncio
import json
import logging
import math
import os
import re
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Callable

import httpx2
from dotenv import dotenv_values
from jsonschema import Draft202012Validator
from referencing import Registry

LOGGER = logging.getLogger(__name__)
API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
GENERATE_RETRY_CODES = {"http_500", "http_502", "http_503", "http_504",
                        "timeout", "network_error", "invalid_output", "rate_limited"}
ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Model:
    identifier: str
    thinking_level: str


MODELS = {
    "fast": Model("gemini-3.1-flash-lite", "MINIMAL"),
    "reasoning": Model("gemini-3.5-flash-lite", "HIGH"),
}


class ConfigurationError(ValueError):
    pass


def free_tier_key() -> str:
    settings = (os.environ if "GEMINI_API_KEY" in os.environ
                else dotenv_values(ROOT / ".env", interpolate=False))
    key = (settings.get("GEMINI_API_KEY") or "").strip()
    confirmed = settings.get("CITYCARE_GEMINI_FREE_TIER_CONFIRMED")
    if not key:
        raise ConfigurationError("GEMINI_API_KEY is required for both models.")
    if confirmed != "yes":
        raise ConfigurationError("Verify the key belongs to an unbilled Free-tier project first.")
    if not key.isascii() or not key.isprintable() or any(char.isspace() for char in key):
        raise ConfigurationError("GEMINI_API_KEY has invalid characters.")
    return key


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    cached_input_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class Attempt:
    status: str
    elapsed_ms: int
    http_status: int | None = None
    retry_after_s: float | None = None
    usage: Usage = field(default_factory=Usage)
    provider: str | None = None
    model: str | None = None


@dataclass(frozen=True)
class ModelResult:
    model: str
    elapsed_ms: int
    attempts: tuple[Attempt, ...]
    output: dict | None
    model_version: str | None = None
    provider: str = "gemini"
    retry_after_s: float | None = None
    status_override: str | None = None

    @property
    def status(self) -> str:
        return self.status_override or self.attempts[-1].status

    @property
    def quota_retry_after_s(self) -> float:
        return self.retry_after_s or (self.attempts[-1].retry_after_s if self.attempts else None) or 0


def strict_json(text: str):
    def object_pairs(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return result

    def reject_constant(_):
        raise ValueError("Non-JSON number")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Non-finite JSON number")
        return number

    return json.loads(text, object_pairs_hook=object_pairs,
                      parse_constant=reject_constant, parse_float=finite_float)


def gemini_schema(schema: dict) -> dict:
    """Project CityCare's finite tree onto Gemini's structural subset."""
    definitions = schema.get("$defs", {})

    def project(node, ancestors=()):
        if "$ref" in node:
            pointer = node["$ref"]
            name = pointer.removeprefix("#/$defs/")
            if name == pointer or name not in definitions or name in ancestors:
                raise ValueError("Expected a local, nonrecursive schema reference.")
            return project(definitions[name], (*ancestors, name))

        result = {key: node[key] for key in ("type", "required", "additionalProperties", "enum")
                  if key in node}
        if "const" in node:
            result["enum"] = [node["const"]]
        if "enum" in result and all(value is None or isinstance(value, str) for value in result["enum"]):
            values = [value for value in result["enum"] if value is not None]
            if len(values) == len(result["enum"]):
                result.setdefault("type", "string")
            else:
                choices = [{"type": "null"}]
                if values:
                    choices.insert(0, {"type": "string", "enum": values})
                return {"anyOf": choices}
        if "properties" in node:
            result["properties"] = {key: project(value, ancestors)
                                    for key, value in node["properties"].items()}
        if "items" in node:
            result["items"] = project(node["items"], ancestors)
        if "anyOf" in node:
            result["anyOf"] = [project(value, ancestors) for value in node["anyOf"]]
        return result

    return project(schema)


def retry_delay(response: httpx2.Response) -> float | None:
    value = response.headers.get("retry-after", "")
    if value:
        try:
            seconds = float(value)
        except ValueError:
            try:
                seconds = parsedate_to_datetime(value).timestamp() - time.time()
            except (ValueError, TypeError, OverflowError, OSError):
                seconds = math.nan
        if math.isfinite(seconds):
            return max(0.0, seconds)
    try:
        details = response.json()["error"]["details"]
        for detail in details:
            if detail.get("@type") == "type.googleapis.com/google.rpc.RetryInfo":
                match = re.fullmatch(r"(\d{1,8}(?:\.\d{1,9})?)s", detail.get("retryDelay", ""))
                if match:
                    return float(match[1])
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def _usage(body: dict) -> Usage:
    metadata = body.get("usageMetadata")
    if not isinstance(metadata, dict):
        return Usage()

    def count(key):
        value = metadata.get(key)
        return value if type(value) is int and value >= 0 else None

    return Usage(count("promptTokenCount"), count("candidatesTokenCount"),
                 count("thoughtsTokenCount"), count("cachedContentTokenCount"), count("totalTokenCount"))


class GeminiClient:
    def __init__(self, *, timeout_s=45, interval_s=0, output_limit=4096,
                 max_inline_wait_s=10, transport=None):
        key = free_tier_key()
        if (not all(math.isfinite(x) for x in (timeout_s, interval_s, max_inline_wait_s))
                or timeout_s <= 0 or interval_s < 0 or max_inline_wait_s < 0
                or not 32 <= output_limit <= 65536):
            raise ValueError("Invalid timeout, pacing or token limit.")
        self._key = key
        self.timeout_s = timeout_s
        self.interval_s = interval_s
        self.output_limit = output_limit
        self.max_inline_wait_s = max_inline_wait_s
        self._http = httpx2.AsyncClient(
            timeout=httpx2.Timeout(timeout_s, connect=min(timeout_s, 10)),
            transport=transport, follow_redirects=False, trust_env=False,
            headers={"x-goog-api-key": key},
        )
        self._lock = asyncio.Lock()
        self._next_request = 0.0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self._http.aclose()

    async def generate(self, model_name: str, system: str, user: str, schema: dict, *,
                       semantic_check: Callable[[dict], bool] | None = None,
                       on_attempt: Callable[[Attempt], None] | None = None,
                       on_response: Callable[[str], None] | None = None,
                       max_attempts: int = 2) -> ModelResult:
        if max_attempts not in {1, 2}:
            raise ValueError("Use one initial attempt and at most one retry.")
        model = MODELS[model_name]
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, registry=Registry())
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "store": False,
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": gemini_schema(schema),
                "maxOutputTokens": self.output_limit,
                "thinkingConfig": {"thinkingLevel": model.thinking_level},
            },
        }
        started = time.monotonic()
        attempts = []
        async with self._lock:
            for number in range(max_attempts):
                await asyncio.sleep(max(0, self._next_request - time.monotonic()))
                self._next_request = time.monotonic() + self.interval_s
                attempt, output, version = await self._request(model, body, validator, semantic_check, on_response)
                attempts.append(attempt)
                if on_attempt:
                    on_attempt(attempt)
                if attempt.status != "ok":
                    LOGGER.warning("model=%s attempt=%d status=%s http=%s elapsed_ms=%d",
                                   model.identifier, number + 1, attempt.status,
                                   attempt.http_status, attempt.elapsed_ms)
                if attempt.status == "rate_limited":
                    self._next_request = max(self._next_request,
                                             time.monotonic() + (attempt.retry_after_s or 0))
                if attempt.status not in GENERATE_RETRY_CODES or number + 1 == max_attempts:
                    break
                delay = max(1.0, attempt.retry_after_s or 0.0)
                if delay > self.max_inline_wait_s:
                    break
                if attempt.status == "invalid_output":
                    body["systemInstruction"]["parts"].append({
                        "text": "The previous attempt failed validation. Follow the contract and use only supported evidence."
                    })
                await asyncio.sleep(delay)
        return ModelResult(model.identifier, round((time.monotonic() - started) * 1000),
                           tuple(attempts), output, version)

    async def _request(self, model, request, validator, semantic_check, on_response):
        started = time.monotonic()

        def result(status, http=None, delay=None, usage=None, output=None, version=None):
            return (Attempt(status, round((time.monotonic() - started) * 1000), http, delay,
                            usage if usage is not None else Usage()), output, version)

        try:
            async with asyncio.timeout(self.timeout_s):
                response = await self._http.post(f"{API_ROOT}/{model.identifier}:generateContent", json=request)
        except (TimeoutError, httpx2.TimeoutException):
            return result("timeout")
        except httpx2.RequestError:
            return result("network_error")

        status = response.status_code
        if status == 429:
            delay = retry_delay(response)
            return result("rate_limited", status, 60.0 if delay is None else delay)
        if status != 200:
            return result(f"http_{status}", status)

        if on_response and status == 200:
            on_response(response.text.replace(self._key, "[REDACTED]"))

        usage = Usage()
        try:
            body = strict_json(response.text)
            if not isinstance(body, dict):
                return result("invalid_output", status)
            usage = _usage(body)
            candidates = body.get("candidates") or []
            if not candidates and body.get("promptFeedback"):
                return result("blocked", status, usage=usage)
            if len(candidates) != 1:
                return result("invalid_output", status, usage=usage)
            candidate = candidates[0]
            finish = candidate.get("finishReason")
            if finish != "STOP":
                code = {"MAX_TOKENS": "output_limit", "SAFETY": "blocked",
                        "RECITATION": "blocked"}.get(finish, "incomplete")
                return result(code, status, usage=usage)
            parts = candidate["content"]["parts"]
            text = "".join(part["text"] for part in parts if not part.get("thought"))
            output = strict_json(text)
            if (not isinstance(output, dict) or self._key in json.dumps(output, ensure_ascii=False)
                    or not validator.is_valid(output)):
                return result("invalid_output", status, usage=usage)
            if semantic_check and not semantic_check(output):
                return result("invalid_output", status, usage=usage)
            version = body.get("modelVersion")
            if version is not None and (
                not isinstance(version, str)
                or not re.fullmatch(re.escape(model.identifier) + r"(?:-[a-zA-Z0-9.-]{1,32})?", version)
            ):
                return result("unexpected_model", status, usage=usage)
            return result("ok", status, usage=usage, output=output, version=version)
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            return result("invalid_output", status, usage=usage)
