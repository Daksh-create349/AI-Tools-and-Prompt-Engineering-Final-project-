"""Run the pinned, development-only main-prompt comparison against Gemini."""
import asyncio
import csv
import hashlib
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from itertools import permutations
from pathlib import Path

from jsonschema import Draft202012Validator

from backend.model_client import GeminiClient, GENERATE_RETRY_CODES, MODELS
from prompts.render_prompt import build_messages

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSIONS = ("v1", "v2", "v3")
MODEL = "fast"
FIELDS = (
    "case_id", "version", "attempt", "recorded_at_utc", "model", "model_version",
    "thinking_level", "system_sha256", "input_sha256", "schema_sha256",
    "status", "http_status", "retry_after_s", "elapsed_ms", "input_tokens",
    "output_tokens", "thinking_tokens", "cached_input_tokens", "total_tokens",
    "provider_response", "validated_output",
)
RETRYABLE = GENERATE_RETRY_CODES - {"invalid_output"}


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def development_inputs():
    manifest = {row["complaint_id"]: row for row in rows(HERE.parent / "evaluation_manifest.csv")
                if row["split"] == "development"}
    cohort = rows(HERE / "development_cohort.csv")
    ids = {row["case_id"] for row in cohort}
    if len(cohort) != 18 or len(ids) != 18 or not ids <= manifest.keys():
        raise ValueError("The pinned cohort must contain 18 unique development cases.")
    complaints = {row["complaint_id"]: row["complaint_text"]
                  for row in rows(ROOT / "data" / "raw_grievances.csv") if row["complaint_id"] in ids}
    if complaints.keys() != ids:
        raise ValueError("A pinned complaint is missing.")
    return [(row["case_id"], complaints[row["case_id"]]) for row in cohort]


async def run():
    cases = development_inputs()
    orders = list(permutations(VERSIONS))
    raw_file = HERE / "raw_results.csv"
    history = {}
    if raw_file.exists():
        for row in rows(raw_file):
            history.setdefault((row["case_id"], row["version"]), []).append(row)
    with raw_file.open("a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, FIELDS)
        if file.tell() == 0:
            writer.writeheader()
        async with GeminiClient(interval_s=5, timeout_s=45) as client:
            for index, (case_id, complaint) in enumerate(cases):
                for version in orders[index % len(orders)]:
                    prior = history.get((case_id, version), [])
                    payload = {"case_id": case_id, "complaint_text": complaint}
                    bundle = build_messages("main", payload, version=version)
                    system, user = (message["content"] for message in bundle["messages"])
                    if f"· {case_id}" in system:
                        raise ValueError(f"Case {case_id} is a prompt demonstration.")
                    schema = bundle["output_schema"]
                    Draft202012Validator(bundle["input_schema"]).validate(payload)
                    hashes = {"system_sha256": digest(system), "input_sha256": digest(user),
                              "schema_sha256": digest(json.dumps(schema, sort_keys=True))}
                    if any(saved[key] != value for saved in prior for key, value in hashes.items()):
                        raise ValueError(f"Cannot resume {version}/{case_id} after a prompt or input change.")
                    if prior and prior[-1]["status"] not in RETRYABLE:
                        continue
                    for number in range(len(prior) + 1, 3):
                        raw = []
                        result = await client.generate(MODEL, system, user, schema,
                                                       max_attempts=1, on_response=raw.append)
                        attempt = result.attempts[0]
                        writer.writerow({
                            "case_id": case_id, "version": version, "attempt": number,
                            "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "model": result.model, "model_version": result.model_version,
                            "thinking_level": MODELS[MODEL].thinking_level, **hashes,
                            "status": attempt.status, "http_status": attempt.http_status,
                            "retry_after_s": attempt.retry_after_s, "elapsed_ms": attempt.elapsed_ms,
                            **asdict(attempt.usage), "provider_response": raw[0] if raw else "",
                            "validated_output": json.dumps(result.output, ensure_ascii=False)
                            if result.output is not None else "",
                        })
                        file.flush()
                        os.fsync(file.fileno())
                        print(f"{index + 1:02}/18 {case_id} {version} attempt {number} "
                              f"{attempt.status} {attempt.elapsed_ms} ms", flush=True)
                        if attempt.status in {"http_400", "http_401", "http_403", "http_404", "unexpected_model"}:
                            raise SystemExit("Provider configuration error. Results saved before stopping.")
                        if attempt.status == "rate_limited" and (number == 2 or (attempt.retry_after_s or 0) > 120):
                            raise SystemExit("Provider quota pause. Results saved before stopping.")
                        if attempt.status not in RETRYABLE:
                            break


if __name__ == "__main__":
    asyncio.run(run())
