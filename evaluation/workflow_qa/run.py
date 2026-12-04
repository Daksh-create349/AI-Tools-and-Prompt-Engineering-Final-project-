"""Register the fixed QA cohort and advance it through the live officer API."""
import argparse
import json
import time
from pathlib import Path

import httpx2

from backend.main import officer_configuration
from evaluation.benchmark.run import ROOT, rows, save_csv

HERE = Path(__file__).resolve().parent
BASE_URL = "http://127.0.0.1:8000"
BATCH_RECORD = HERE / "batch.csv"
SUPPLEMENT_RECORD = HERE / "supplement_batch.csv"


def request(client, method, path, **kwargs):
    reply = client.request(method, path, **kwargs)
    reply.raise_for_status()
    return reply.json()


def retry_draft_holds(client, batch_id):
    batch = request(client, "GET", f"/api/batches/{batch_id}")
    if any(row["status"] in {"queued", "processing"} for row in batch["cases"]):
        raise ValueError("Finish the initial QA batch before retrying draft wording holds.")
    recoverable = [row for row in batch["cases"] if row["status"] == "manual_review"
                   and row["failure_code"] == "unsupported_reply_wording"]
    for row in recoverable:
        key = row["case_id"]
        result = client.post(f"/api/grievances/{key}/retry-draft")
        if result.status_code == 409:
            print(f"{key} is no longer eligible for a draft retry.", flush=True)
            continue
        result.raise_for_status()
        ticket = result.json()
        print(f"{key} draft recovery {ticket['status']} {ticket.get('failure_code') or ''}", flush=True)
        if ticket.get("failure_code") in {"rate_limited", "rate_limit_pause", "model_configuration",
                                          "http_401", "http_402", "http_403"}:
            return 3
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--retry-draft-holds", action="store_true")
    mode.add_argument("--supplement", action="store_true")
    args = parser.parse_args()
    manifest = {r["complaint_id"]: r for r in rows(ROOT / "evaluation/evaluation_manifest.csv")}
    source = {r["complaint_id"]: r["complaint_text"] for r in rows(ROOT / "data/raw_grievances.csv")}
    ids = [r["complaint_id"] for r in rows(ROOT / "evaluation/manual/blind_reference_60.csv")]
    if len(ids) != 60 or len(set(ids)) != 60 or any(manifest[key]["split"] != "held_out" for key in ids):
        raise ValueError("Expected the fixed 60-case synthetic cohort.")
    if args.supplement:
        extras = rows(HERE / "supplement.csv")
        cases = [row | {"synthetic": True, "model": "fast"} for row in extras]
        ids = [row["case_id"] for row in extras]
        if len(ids) != 6 or len(set(ids)) != 6 or any(key in manifest for key in ids):
            raise ValueError("Unexpected supplemental QA cohort.")
        batch_record = SUPPLEMENT_RECORD
    else:
        cases = [{"case_id": key, "complaint_text": source[key], "language": manifest[key]["language"],
                  "synthetic": True, "model": "fast"} for key in ids]
        batch_record = BATCH_RECORD
    officers = officer_configuration()
    if not officers:
        raise ValueError("The local officer credential is missing.")
    with httpx2.Client(base_url=BASE_URL, timeout=175, trust_env=False, headers={
            "Authorization": f"Bearer {next(iter(officers.values()))}"}) as client:
        if args.supplement:
            primary, = rows(BATCH_RECORD)
            initial = request(client, "GET", f"/api/batches/{primary['batch_id']}")
            if any(row["status"] in {"queued", "processing"} for row in initial["cases"]):
                raise ValueError("Finish the primary batch before adding supplemental cases.")
            if (initial["pause_until"] or 0) > time.time():
                raise ValueError("The provider cooldown is still active.")
        if batch_record.is_file():
            record, = rows(batch_record)
            batch_id = record["batch_id"]
        else:
            batch = request(client, "POST", "/api/batches", json={"grievances": cases})
            batch_id = batch["batch_id"]
            save_csv(batch_record, [{"batch_id": batch_id, "model": "gemini-3.1-flash-lite",
                                     "planned_cases": len(cases)}], mode="x")
        if args.retry_draft_holds:
            return retry_draft_holds(client, batch_id)
        failures = 0
        while True:
            try:
                batch = request(client, "GET", f"/api/batches/{batch_id}")
                statuses = {r["case_id"]: r["status"] for r in batch["cases"]}
                if set(statuses) != set(ids):
                    raise ValueError("The review queue does not contain the fixed QA cohort.")
                counts = {s: list(statuses.values()).count(s) for s in sorted(set(statuses.values()))}
                print(json.dumps(counts), flush=True)
                if counts.get("processing"):
                    time.sleep(4)
                    continue
                if not counts.get("queued"):
                    return
                pause = (batch["pause_until"] or 0) - time.time()
                if pause > 0:
                    if pause > 180:
                        print(f"Provider pause of {pause:.0f}s. The remaining tickets stay queued.", flush=True)
                        return
                    time.sleep(min(pause + .5, 30))
                    continue
                after = request(client, "POST", f"/api/batches/{batch_id}/process?limit=1")
                touched = [r for r in after["cases"] if statuses[r["case_id"]] != r["status"]]
                if touched:
                    key = touched[0]["case_id"]
                    ticket = request(client, "GET", f"/api/grievances/{key}")
                    print(f"{key} {ticket['status']} {ticket.get('failure_code') or ''}", flush=True)
                    if ticket.get("failure_code") in {"model_configuration", "http_401", "http_402", "http_403"}:
                        return
                failures = 0
            except httpx2.RequestError as error:
                failures += 1
                if failures > 3:
                    raise
                print(f"Local API retry {failures}: {type(error).__name__}.", flush=True)
                time.sleep(4)


if __name__ == "__main__":
    raise SystemExit(main())
