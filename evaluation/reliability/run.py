"""Run ten fixed frozen-prompt passes. Record each request once, with no retries."""
import asyncio
import csv
import fcntl
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from backend.model_client import GeminiClient, MODELS
from evaluation.benchmark.run import (
    FREEZE, HERE as BENCHMARK, MANIFEST, REFERENCE_FREEZE, BATCH_INTERVAL_S, OUTPUT_LIMIT,
    TIMEOUT, digest, file_hash, prepare, rows, save_csv, uncached_system,
)

HERE = Path(__file__).resolve().parent
REF = BENCHMARK / "approved_reference_60.csv"
RAW = HERE / "raw_outputs.csv"
PLAN = HERE / "run_plan.csv"
COHORT = HERE / "fixed_inputs.csv"
VERSION = "v2"
PROFILE = "fast"
PASSES = 10
# Frozen before inference using cohort metadata and labels, without selecting on predictions.
CASES = ("CCG-0163", "CCG-0121", "CCG-0244", "CCG-0228", "CCG-0259",
         "CCG-0329", "CCG-0305", "CCG-0307", "CCG-0112")
CACHE_NAMESPACE = "citycare-main-v2-reliability-20261204-v1"
FIELDS = ("run", "ordinal", "case_id", "model", "provider_model_version", "prompt_version",
          "thinking_level", "started_at_utc", "request_system_sha256", "user_sha256",
          "status", "http_status", "retry_after_s", "elapsed_ms", "input_tokens", "output_tokens",
          "thinking_tokens", "cached_input_tokens", "total_tokens", "provider_response", "validated_output")


def setup():
    prepared = prepare(REF)
    freeze, = rows(FREEZE)
    selection, = rows(BENCHMARK / "model_selection.csv")
    approval, = rows(REFERENCE_FREEZE)
    model = MODELS[PROFILE]
    if (freeze["version"], selection["profile"], selection["model"], selection["thinking_level"]) != (
            VERSION, PROFILE, model.identifier, model.thinking_level):
        raise ValueError("The stored final prompt or selected model differs from the experiment.")
    manifest = {row["complaint_id"]: row for row in rows(MANIFEST)}
    refs = {row["complaint_id"]: row for row in rows(REF)}
    cohort = [{"order": index, "case_id": key, "language": manifest[key]["language"],
               "synthetic_ward": manifest[key]["synthetic_ward"], "scenario_group": manifest[key]["scenario_group_id"],
               "reference_category": refs[key]["category_code"], "reference_urgency": refs[key]["urgency"],
               "reference_location_status": refs[key]["location_status"],
               "reference_sensitive": refs[key]["sensitive"],
               "user_sha256": digest(prepared[key]["messages"][1]["content"])}
              for index, key in enumerate(CASES, 1)]
    if COHORT.exists():
        if [{**r, "order": int(r["order"])} for r in rows(COHORT)] != cohort:
            raise ValueError("Fixed input definition changed after selection.")
    else:
        save_csv(COHORT, cohort, mode="x")
    plan = {"passes": str(PASSES), "cases_per_pass": str(len(CASES)), "prompt_version": VERSION,
            "profile": PROFILE, "model": model.identifier, "thinking_level": model.thinking_level,
            "sampling": "provider_default", "response_mode": "application/json",
            "output_limit": str(OUTPUT_LIMIT), "deadline_seconds": str(TIMEOUT),
            "interval_seconds": str(BATCH_INTERVAL_S), "store": "false", "max_attempts_per_slot": "1",
            "system_sha256": freeze["system_sha256"], "schema_sha256": freeze["schema_sha256"],
            "reference_sha256": file_hash(REF), "cohort_sha256": file_hash(COHORT),
            "reference_provenance": approval["approval_basis"], "cache_namespace": CACHE_NAMESPACE}
    if PLAN.exists():
        if rows(PLAN) != [plan]:
            raise ValueError("Frozen experiment settings changed.")
    else:
        save_csv(PLAN, [plan], mode="x")
    return {key: prepared[key] for key in CASES}


def schedule():
    return [(str(run), str(ordinal), key) for run in range(1, PASSES + 1)
            for ordinal, key in enumerate(CASES, 1)]


def record(writer, file, slot, bundle, tagged, result, body, started):
    attempt, = result.attempts
    writer.writerow({
        "run": slot[0], "ordinal": slot[1], "case_id": slot[2], "model": result.model,
        "provider_model_version": result.model_version, "prompt_version": VERSION,
        "thinking_level": MODELS[PROFILE].thinking_level, "started_at_utc": started,
        "request_system_sha256": digest(tagged), "user_sha256": digest(bundle["messages"][1]["content"]),
        "status": attempt.status, "http_status": attempt.http_status, "retry_after_s": attempt.retry_after_s,
        "elapsed_ms": attempt.elapsed_ms, **asdict(attempt.usage),
        "provider_response": body or "", "validated_output": json.dumps(result.output, ensure_ascii=False)
        if result.output is not None else "",
    })
    file.flush()
    os.fsync(file.fileno())


async def run():
    with (HERE / ".run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prepared = setup()
        slots = schedule()
        prior = rows(RAW) if RAW.exists() else []
        if [(r["run"], r["ordinal"], r["case_id"]) for r in prior] != slots[:len(prior)]:
            raise ValueError("Raw evidence is not a prefix of the fixed schedule.")
        for row in prior:
            bundle = prepared[row["case_id"]]
            tagged = uncached_system(bundle["messages"][0]["content"], row["case_id"], int(row["run"]),
                                     namespace=CACHE_NAMESPACE)
            if (row["request_system_sha256"] != digest(tagged)
                    or row["user_sha256"] != digest(bundle["messages"][1]["content"])):
                raise ValueError("Existing evidence differs from the fixed request.")
        if len(prior) == len(slots):
            print("All fixed requests are already recorded.")
            return
        if prior and prior[-1]["status"] == "rate_limited":
            last = prior[-1]
            not_before = datetime.fromisoformat(last["started_at_utc"]).timestamp() + (
                float(last["retry_after_s"] or 60) + int(last["elapsed_ms"]) / 1000)
            seconds = not_before - datetime.now(timezone.utc).timestamp()
            if seconds > 0:
                print(f"Provider cooldown active for {seconds:.0f} seconds. No requests sent.", flush=True)
                return
        with RAW.open("a", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, FIELDS)
            if file.tell() == 0:
                writer.writeheader()
            async with GeminiClient(interval_s=BATCH_INTERVAL_S, timeout_s=TIMEOUT,
                                    output_limit=OUTPUT_LIMIT) as client:
                for run_number, ordinal, key in slots[len(prior):]:
                    bundle = prepared[key]
                    tagged = uncached_system(bundle["messages"][0]["content"], key, int(run_number),
                                             namespace=CACHE_NAMESPACE)
                    started = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                    bodies = []
                    result = await client.generate(
                        PROFILE, tagged, bundle["messages"][1]["content"], bundle["output_schema"],
                        max_attempts=1, on_response=bodies.append,
                    )
                    record(writer, file, (run_number, ordinal, key), bundle, tagged, result,
                           bodies[0] if bodies else None, started)
                    print(f"Pass {run_number}/10 · case {ordinal}/{len(CASES)} · {result.status}", flush=True)
                    if result.status in {"http_400", "http_401", "http_403", "http_404", "unexpected_model"}:
                        print("Provider configuration failed. Further requests stopped.", flush=True)
                        return
                    if result.status == "rate_limited" and result.quota_retry_after_s > 120:
                        print("Long provider cooldown. Checkpoint saved before the next slot.", flush=True)
                        return


if __name__ == "__main__":
    asyncio.run(run())
