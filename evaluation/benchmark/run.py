"""Run the frozen held-out benchmark after manual references are complete."""
import argparse
import asyncio
import csv
import hashlib
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from backend.model_client import GeminiClient, GENERATE_RETRY_CODES, MODELS
from backend.triage import input_gate
from evaluation.manual.verify import ANNOTATION, IDENTITY, load, verify
from evaluation.model_batch import BATCH_INTERVAL_S, CONFIG_ERRORS, checkpoint
from evaluation.prompt_optimization.run import HERE as DEVELOPMENT, ROOT, digest, rows
from prompts.render_prompt import build_messages

HERE = Path(__file__).resolve().parent
FREEZE = ROOT / "prompts/frozen_selection.csv"
REFERENCE_FREEZE = HERE / "reference_freeze.csv"
MANIFEST = ROOT / "evaluation/evaluation_manifest.csv"
COHORT = ROOT / "evaluation/manual/blind_reference_60.csv"
AI_REVIEW = ROOT / "evaluation/manual/ai_policy_review_60.csv"
RUN_ID = "heldout-main-v2-paired"
RETRYABLE = GENERATE_RETRY_CODES - {"invalid_output", "rate_limited"}
TIMEOUT = 90
OUTPUT_LIMIT = 4096
CACHE_NAMESPACE = "citycare-holdout-20261204"


def uncached_system(system, key, attempt, *, namespace=CACHE_NAMESPACE):
    # Place unique inert request metadata before the shared prompt prefix.
    marker = digest(f"{namespace}:{key}:{attempt}")[:24]
    return f"{marker} (benchmark transport identifier only)\n\n{system}"


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_csv(path, records, mode="w"):
    with path.open(mode, encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def verified_cohort(reference):
    if verify(reference, False) < 60:
        raise ValueError("At least 60 completed human references are required.")
    case_ids = [item["complaint_id"] for item in rows(COHORT)]
    manifest = {row["complaint_id"]: row for row in rows(MANIFEST)}
    raw = {row["complaint_id"]: row["complaint_text"] for row in rows(ROOT / "data/raw_grievances.csv")}
    fixed = {row["complaint_id"]: row["complaint_text"] for row in rows(COHORT)}
    if len(set(case_ids)) != 60 or any(
            manifest[key]["split"] != "held_out" or fixed[key] != raw[key] for key in case_ids):
        raise ValueError("The benchmark cohort differs from the pinned raw held-out dataset.")
    return case_ids, manifest, raw


def reference_stamp(reference):
    return {
        "human_reference_sha256": file_hash(reference),
        "cohort_sha256": file_hash(COHORT),
        "manifest_sha256": file_hash(MANIFEST),
        "main_freeze_sha256": file_hash(FREEZE),
    }


def sign_off(reference, *, owner_approved_ai_review=False):
    verified_cohort(reference)
    basis = "independent_human_review"
    if owner_approved_ai_review:
        reviewed = rows(AI_REVIEW)
        exported = rows(reference)
        if (any(row["human_signoff"] != "approved" for row in reviewed)
                or [{name: row[name] for name in IDENTITY + ANNOTATION} for row in reviewed] != exported):
            raise ValueError("The approved AI review and the benchmark reference export differ.")
        basis = "owner_approved_ai_assisted"
    stamp = {**reference_stamp(reference), "confirmed_human_verified": "yes",
             "approval_basis": basis,
             "ai_review_sha256": file_hash(AI_REVIEW) if owner_approved_ai_review else "",
             "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save_csv(REFERENCE_FREEZE, [stamp], mode="x")
    print(f"Froze 60 reference rows with approval basis {basis}.")


def prepare(reference):
    case_ids, _, raw = verified_cohort(reference)
    stamps = rows(REFERENCE_FREEZE) if REFERENCE_FREEZE.is_file() else []
    if len(stamps) != 1 or stamps[0]["confirmed_human_verified"] != "yes" or any(
            stamps[0][key] != value for key, value in reference_stamp(reference).items()):
        raise ValueError("Human verification and reproducible reference freeze are required before inference.")
    if (stamps[0].get("approval_basis") == "owner_approved_ai_assisted"
            and stamps[0]["ai_review_sha256"] != file_hash(AI_REVIEW)):
        raise ValueError("The owner-approved AI review changed after reference freeze.")
    record, = rows(FREEZE)
    pins = {
        "template_sha256": ROOT / "prompts" / record["version"] / "main.md",
        "routing_csv_sha256": ROOT / "data/routing_rules.csv",
        "development_cohort_sha256": DEVELOPMENT / "development_cohort.csv",
        "raw_results_sha256": DEVELOPMENT / "raw_results.csv",
        "improvement_log_sha256": DEVELOPMENT / "improvement_log.csv",
    }
    if record["stage"] != "main" or record["version"] != "v2" or any(
            record[key] != file_hash(path) for key, path in pins.items()):
        raise ValueError("The development prompt freeze failed its integrity check.")
    prepared = {}
    for key in case_ids:
        payload = {"case_id": key, "complaint_text": raw[key]}
        input_gate(payload)
        request = build_messages("main", payload, version=record["version"])
        system = request["messages"][0]["content"]
        schema = request["output_schema"]
        if (digest(system) != record["system_sha256"]
                or digest(json.dumps(schema, sort_keys=True)) != record["schema_sha256"]):
            raise ValueError("The rendered template or contract does not match the freeze.")
        prepared[key] = request
    return prepared


def sequence(prepared):
    return [
        f"{model}:{key}" for index, key in enumerate(prepared)
        for model in (tuple(MODELS) if index % 2 == 0 else tuple(reversed(MODELS)))
    ]


def signature(prepared):
    return digest(json.dumps({
        "reference_freeze": file_hash(REFERENCE_FREEZE), "requests": prepared, "schedule": sequence(prepared),
        "models": {key: asdict(model) for key, model in MODELS.items()},
        "timeout": TIMEOUT, "output_limit": OUTPUT_LIMIT, "interval": BATCH_INTERVAL_S,
        "cache_namespace": CACHE_NAMESPACE, "cache_wrapper_sha256": digest(uncached_system("", "", 0)),
    }, ensure_ascii=False, sort_keys=True))


def record_request(db, pair, result, bodies, allowance_retry, request_hash):
    attempt = asdict(result.attempts[0])
    usage = attempt.pop("usage")
    if (usage["cached_input_tokens"] or 0) > 0:
        end_state, status = "pending", "cached_excluded"
    elif result.status in CONFIG_ERRORS or result.status == "rate_limited":
        end_state, status = "pending", result.status
    elif result.status in RETRYABLE and allowance_retry:
        end_state, status = "pending", result.status
    else:
        end_state, status = ("completed" if result.status == "ok" else "failed"), result.status
    case = {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": result.model, "model_version": result.model_version, "system_sha256": request_hash,
        **attempt, **usage, "provider_response": bodies[0] if bodies else "",
    }
    ready_at = time.time() + max(attempt["retry_after_s"] or 0, BATCH_INTERVAL_S) if status == "rate_limited" else None
    with db:
        db.execute("INSERT INTO attempts (case_id,attempt_json) VALUES (?,?)", (pair, json.dumps(case)))
        db.execute("""UPDATE cases SET state=?, status=?, ready_at=?, elapsed_ms=?, model_version=?,
                   response_json=? WHERE case_id=?""", (
            end_state, status, ready_at, attempt["elapsed_ms"], result.model_version,
            json.dumps(result.output, ensure_ascii=False) if end_state == "completed" else None, pair))
    return end_state, status


async def benchmark(prepared, db, *, requeue):
    if db.execute("SELECT 1 FROM cases WHERE state='running'").fetchone():
        if not requeue:
            raise ValueError("A prior in-flight request has an unknown outcome. Explicitly use --requeue-interrupted to resend.")
        with db:
            db.execute("UPDATE cases SET state='pending' WHERE state='running'")
    remaining = db.execute("SELECT case_id,ready_at FROM cases WHERE state='pending' ORDER BY rowid").fetchall()
    if not remaining:
        return
    async with GeminiClient(timeout_s=TIMEOUT, output_limit=OUTPUT_LIMIT, interval_s=BATCH_INTERVAL_S) as client:
        for pair, ready_at in remaining:
            if ready_at and time.time() < ready_at:
                print("Provider quota pause is still active. Checkpoint is saved.")
                return
            profile, key = pair.split(":")
            bundle = prepared[key]
            system, user = (message["content"] for message in bundle["messages"])
            previous = [json.loads(row[0])["status"] for row in db.execute(
                "SELECT attempt_json FROM attempts WHERE case_id=? ORDER BY seq", (pair,))]
            retried = any(status in RETRYABLE for status in previous)
            number = len(previous)
            while True:
                number += 1
                tagged_system = uncached_system(system, key, number)
                bodies = []
                with db:
                    db.execute("UPDATE cases SET state='running', ready_at=NULL WHERE case_id=?", (pair,))
                result = await client.generate(profile, tagged_system, user, bundle["output_schema"],
                                               max_attempts=1, on_response=bodies.append)
                state, status = record_request(db, pair, result, bodies, not retried, digest(tagged_system))
                print(f"{key} {profile} {status}", flush=True)
                if status == "cached_excluded" or status in CONFIG_ERRORS or status == "rate_limited":
                    print("Benchmark paused. Check saved attempts before resuming.")
                    return
                if state != "pending":
                    break
                retried = True


def export_checkpoint(db):
    records = []
    counts = {}
    for seq, pair, raw in db.execute("SELECT seq,case_id,attempt_json FROM attempts ORDER BY seq"):
        profile, key = pair.split(":")
        counts[pair] = counts.get(pair, 0) + 1
        records.append({"sequence": seq, "case_id": key, "profile": profile, "attempt": counts[pair],
                        "thinking_level": MODELS[profile].thinking_level, **json.loads(raw)})
    if records:
        save_csv(HERE / "heldout_attempts.csv", records)
    result = []
    for pair, state, status, ms, output in db.execute(
            "SELECT case_id,state,status,elapsed_ms,response_json FROM cases ORDER BY rowid"):
        profile, key = pair.split(":")
        result.append({"case_id": key, "profile": profile, "state": state, "status": status,
                       "final_request_ms": ms, "attempts": counts.get(pair, 0), "validated_output": output})
    save_csv(HERE / "heldout_results.csv", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("check", "freeze-reference", "run", "score"):
        command = sub.add_parser(name)
        command.add_argument("reference", type=Path)
        if name == "freeze-reference":
            attestation = command.add_mutually_exclusive_group(required=True)
            attestation.add_argument("--confirm-human-verified", action="store_true")
            attestation.add_argument("--confirm-owner-approved-ai-review", action="store_true")
        if name == "run":
            command.add_argument("--requeue-interrupted", action="store_true")
        if name == "score":
            command.add_argument("--plots", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "check":
            print(f"Format verified for {len(verified_cohort(args.reference)[0])} references. Human sign-off is separate.")
        elif args.action == "freeze-reference":
            sign_off(args.reference, owner_approved_ai_review=args.confirm_owner_approved_ai_review)
        else:
            prepared = prepare(args.reference)
            with checkpoint(RUN_ID, signature(prepared), sequence(prepared), "paired", "held_out") as db:
                if args.action == "run":
                    try:
                        asyncio.run(benchmark(prepared, db, requeue=args.requeue_interrupted))
                    finally:
                        export_checkpoint(db)
                else:
                    from evaluation.benchmark.score import score
                    if db.execute("SELECT 1 FROM cases WHERE state IN ('pending', 'running') OR status='cached_excluded'").fetchone():
                        raise ValueError("A complete uncached paired checkpoint is required before scoring.")
                    export_checkpoint(db)
                    score(load(args.reference, IDENTITY + ANNOTATION), prepared, args.plots)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
