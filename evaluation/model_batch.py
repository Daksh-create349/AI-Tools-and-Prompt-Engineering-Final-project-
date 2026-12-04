"""Smoke-test Gemini models or run a resumable CityCare triage batch."""

import argparse
import asyncio
import csv
import fcntl
import hashlib
import json
import logging
import re
import sqlite3
import sys
import time
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path

from jsonschema import Draft202012Validator

from backend.model_client import ConfigurationError, GeminiClient, MODELS, ROOT
from evaluation.dataset_tools import read_rows
from prompts.render_prompt import build_messages

RUNS = ROOT / ".citycare-runs"
BATCH_INTERVAL_S = 5
SMOKE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["probe"],
    "properties": {"probe": {"type": "string", "enum": ["citycare_connectivity"]}},
}
URGENCY_ORDER = ("low", "medium", "high", "critical")
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|(?:https?://|\bwww\.)|\b(?:\d[ -]?){10,}\b")
CONFIG_ERRORS = {"http_400", "http_401", "http_402", "http_403", "http_404", "unexpected_model"}


class BatchError(ValueError):
    pass


async def smoke():
    failed = False
    try:
        for alias, model in MODELS.items():
            async with GeminiClient(output_limit=1024) as client:
                result = await client.generate(
                    alias, "Return the connectivity probe as the required JSON object.",
                    "Set probe to citycare_connectivity.", SMOKE_SCHEMA, max_attempts=1,
                )
                failed |= result.status != "ok"
                print(json.dumps({"model": model.identifier, "status": result.status,
                                  "elapsed_ms": result.elapsed_ms,
                                  "attempts": [asdict(attempt) for attempt in result.attempts]}))
    except ConfigurationError as error:
        for model in MODELS.values():
            print(json.dumps({"model": model.identifier, "status": "blocked", "reason": str(error)}))
        return 2
    return int(failed)


def prepare_cases(split):
    raw = read_rows("data/raw_grievances.csv")
    manifest = read_rows("evaluation/evaluation_manifest.csv")
    raw_by_id = {row["complaint_id"]: row for row in raw}
    manifest_by_id = {row["complaint_id"]: row for row in manifest}
    if (len(raw_by_id) != len(raw) or len(manifest_by_id) != len(manifest)
            or raw_by_id.keys() != manifest_by_id.keys()):
        raise BatchError("Dataset IDs do not join one-to-one.")
    prepared = {}
    for case_id, meta in manifest_by_id.items():
        if meta["split"] == split:
            complaint = raw_by_id[case_id]["complaint_text"]
            if CONTACT.search(complaint):
                raise BatchError("Unexpected contact-like content held at intake.")
            payload = {"case_id": case_id, "complaint_text": complaint}
            request = build_messages("main", payload)
            if not Draft202012Validator(request["input_schema"]).is_valid(payload):
                raise BatchError("Invalid synthetic input held at intake.")
            prepared[case_id] = request
    if not prepared:
        raise BatchError("This split has no prepared cases.")
    return prepared


def main_grounding(output, case):
    if output["case_id"] != case["case_id"]:
        return False
    issues = output["issues"]
    if [issue["issue_id"] for issue in issues] != [f"I{i}" for i in range(1, len(issues) + 1)]:
        return False
    primary = max(issues, key=lambda issue: URGENCY_ORDER.index(issue["urgency"]))
    if output["summary_issue_id"] != primary["issue_id"]:
        return False

    complaint = case["complaint_text"]
    for issue in issues:
        location = issue["location"]
        excerpts = [issue["issue_evidence"], issue["urgency_evidence"], *location["evidence"]]
        if not all(excerpt in complaint for excerpt in excerpts):
            return False
        ward = location["ward"]
        if ward is not None and set(re.findall(r"\bCW-0[1-4]\b", " ".join(location["evidence"]))) != {ward}:
            return False
    return True


def run_path(run_name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", run_name):
        raise BatchError("Use only letters, digits, underscores or hyphens in a run name.")
    return RUNS / f"{run_name}.sqlite3"


@contextmanager
def checkpoint(name, signature, case_ids, model, split):
    path = run_path(name)
    path.parent.mkdir(exist_ok=True, mode=0o700)
    with path.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BatchError("This run is already active.") from None
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS run (
                    id INTEGER PRIMARY KEY CHECK(id=1), signature TEXT NOT NULL,
                    model TEXT NOT NULL, split TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY, state TEXT NOT NULL, status TEXT,
                    ready_at REAL, elapsed_ms INTEGER, model_version TEXT, response_json TEXT
                );
                CREATE TABLE IF NOT EXISTS attempts (
                    seq INTEGER PRIMARY KEY, case_id TEXT NOT NULL, attempt_json TEXT NOT NULL
                );
            """)
            stored = db.execute("SELECT signature FROM run WHERE id=1").fetchone()
            if stored and stored[0] != signature:
                raise BatchError("Run settings or inputs changed. Start a new run name.")
            if not stored:
                with db:
                    db.execute("INSERT INTO run VALUES (1,?,?,?)", (signature, model, split))
                    db.executemany("INSERT INTO cases (case_id,state) VALUES (?,'pending')",
                                   ((key,) for key in case_ids))
            yield db


def record_attempt(db, case_id, attempt):
    with db:
        db.execute("INSERT INTO attempts (case_id,attempt_json) VALUES (?,?)",
                   (case_id, json.dumps(asdict(attempt))))


async def batch(args):
    prepared = prepare_cases(args.split)
    signature = hashlib.sha256(json.dumps({
        "model": asdict(MODELS[args.model]), "split": args.split,
        "output_limit": args.output_limit, "requests": prepared,
    }, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    with checkpoint(args.run, signature, prepared, MODELS[args.model].identifier, args.split) as db:
        if args.requeue_interrupted:
            with db:
                db.execute("UPDATE cases SET state='pending', status=NULL WHERE state='running'")
        elif db.execute("SELECT 1 FROM cases WHERE state='running'").fetchone():
            raise BatchError("An interrupted case has an unknown outcome. Use --requeue-interrupted to resend it.")

        ready_at = db.execute("SELECT MAX(ready_at) FROM cases WHERE state='pending'").fetchone()[0]
        if ready_at and ready_at > time.time():
            print(f"Quota pause remains active for {max(1, round(ready_at - time.time()))} seconds.")
            return 3

        keys = db.execute("SELECT case_id FROM cases WHERE state='pending' ORDER BY rowid LIMIT ?",
                          (args.max_cases,)).fetchall()
        if not keys:
            print("No pending cases in this run. Use export for saved results.")
            return 0

        async with GeminiClient(interval_s=BATCH_INTERVAL_S, output_limit=args.output_limit) as client:
            for (case_id,) in keys:
                request = prepared[case_id]
                system, user = (message["content"] for message in request["messages"])
                case = json.loads(user)
                with db:
                    db.execute("UPDATE cases SET state='running', ready_at=NULL WHERE case_id=?", (case_id,))

                result = await client.generate(
                    args.model, system, user, request["output_schema"],
                    semantic_check=lambda output: main_grounding(output, case),
                    on_attempt=lambda attempt: record_attempt(db, case_id, attempt),
                )
                state = "completed" if result.status == "ok" else "failed"
                ready_at = None
                if result.status == "rate_limited":
                    state = "pending"
                    ready_at = time.time() + max(result.attempts[-1].retry_after_s or 0, BATCH_INTERVAL_S)
                if result.status in CONFIG_ERRORS:
                    state = "pending"

                with db:
                    db.execute("""
                        UPDATE cases SET state=?, status=?, ready_at=?, elapsed_ms=?, model_version=?,
                                         response_json=? WHERE case_id=?
                    """, (state, result.status, ready_at, result.elapsed_ms, result.model_version,
                          json.dumps(result.output, ensure_ascii=False) if result.output is not None else None,
                          case_id))
                print(f"{case_id} {result.model} {result.status} {result.elapsed_ms} ms", flush=True)
                if state == "pending":
                    print("Batch paused. Saved cases will be skipped when the same run resumes.")
                    return 3
        counts = dict(db.execute("SELECT state, COUNT(*) FROM cases GROUP BY state"))
        print(json.dumps(counts))
        return int(bool(counts.get("failed")))


def export(args):
    path = run_path(args.run)
    if not path.is_file():
        raise BatchError("Run checkpoint does not exist.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        model, split = db.execute("SELECT model,split FROM run WHERE id=1").fetchone()
        writer = csv.writer(sys.stdout, lineterminator="\n")
        if args.attempts:
            writer.writerow(["case_id", "model", "split", "sequence", "status", "elapsed_ms", "http_status", "retry_after_s",
                             "input_tokens", "output_tokens", "thinking_tokens", "cached_input_tokens", "total_tokens"])
            for seq, case_id, raw in db.execute("SELECT seq,case_id,attempt_json FROM attempts ORDER BY seq"):
                attempt = json.loads(raw)
                usage = attempt["usage"]
                writer.writerow([case_id, model, split, seq, attempt["status"], attempt["elapsed_ms"],
                                 attempt["http_status"], attempt["retry_after_s"],
                                 usage["input_tokens"], usage["output_tokens"], usage["thinking_tokens"],
                                 usage["cached_input_tokens"], usage["total_tokens"]])
        else:
            writer.writerow(["case_id", "model", "split", "state", "status", "elapsed_ms",
                             "model_version", "response_json"])
            writer.writerows(db.execute("""
                SELECT case_id,?,?,state,status,elapsed_ms,model_version,response_json FROM cases ORDER BY rowid
            """, (model, split)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("smoke")
    run = commands.add_parser("run")
    run.add_argument("--run", required=True)
    run.add_argument("--split", choices=("development", "held_out"), default="development")
    run.add_argument("--model", choices=MODELS, required=True)
    run.add_argument("--max-cases", type=int, default=5)
    run.add_argument("--output-limit", type=int, default=4096)
    run.add_argument("--requeue-interrupted", action="store_true")
    report = commands.add_parser("export")
    report.add_argument("--run", required=True)
    report.add_argument("--attempts", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    try:
        if args.command == "smoke":
            return asyncio.run(smoke())
        if args.command == "run":
            if args.max_cases < 1 or not 32 <= args.output_limit <= 65536:
                parser.error("Set --max-cases to at least 1 and --output-limit from 32 to 65536.")
            return asyncio.run(batch(args))
        export(args)
        return 0
    except (BatchError, ConfigurationError) as error:
        print(str(error), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Run interrupted. Saved results remain in the local checkpoint.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
