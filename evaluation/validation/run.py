"""Process the designated 30 cases through the real portal without officer decisions."""
import argparse
import time
from pathlib import Path

import httpx2

from backend.main import officer_configuration
from evaluation.benchmark.run import ROOT, rows, save_csv
from evaluation.workflow_qa.run import BASE_URL, request

HERE = Path(__file__).resolve().parent
BATCH = HERE / "detailed_batch.csv"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fallback-during-gemini-pause", action="store_true",
                        help="Allow a configured alternative while the saved Gemini wait is honored.")
    options = parser.parse_args()
    raw = {row["complaint_id"]: row for row in rows(ROOT / "data/raw_grievances.csv")}
    cases = [row for row in rows(ROOT / "evaluation/evaluation_manifest.csv")
             if row["split"] == "held_out" and row["detailed_validation"] == "true"]
    ids = {row["complaint_id"] for row in cases}
    if len(cases) != 30 or len(ids) != 30:
        raise ValueError("The designated manifest must contain 30 unique holdout cases.")
    officers = officer_configuration()
    if not officers:
        raise ValueError("No configured officer is available to register the QA batch.")
    with httpx2.Client(base_url=BASE_URL, timeout=295, trust_env=False,
                       headers={"Authorization": f"Bearer {next(iter(officers.values()))}"}) as client:
        if BATCH.exists():
            record, = rows(BATCH)
            batch_id = record["batch_id"]
        else:
            batch = request(client, "POST", "/api/batches", json={"grievances": [
                {"case_id": row["complaint_id"], "complaint_text": raw[row["complaint_id"]]["complaint_text"],
                 "language": row["language"], "synthetic": True, "model": "fast"} for row in cases
            ]})
            batch_id = batch["batch_id"]
            save_csv(BATCH, [{"batch_id": batch_id, "cases": len(cases), "model": "gemini-3.1-flash-lite"}], mode="x")
        path = f"/api/batches/{batch_id}"
        while True:
            batch = request(client, "GET", path)
            if {item["case_id"] for item in batch["cases"]} != ids:
                raise ValueError("The persisted batch membership differs from the designated manifest.")
            queued = sum(item["status"] == "queued" for item in batch["cases"])
            in_flight = any(item["status"] == "processing" for item in batch["cases"])
            if not queued and not in_flight:
                return 0
            cooldown = (batch["pause_until"] or 0) - time.time()
            if cooldown > 180 and not options.fallback_during_gemini_pause:
                print(f"Provider requested a {cooldown:.0f}s cooldown. Batch saved.", flush=True)
                return 3
            if in_flight or (cooldown > 0 and not options.fallback_during_gemini_pause):
                time.sleep(min(30, max(cooldown + .5, 3)))
                continue
            final = request(client, "POST", path + "/process", params={
                "limit": 1, "use_fallback_during_gemini_pause": options.fallback_during_gemini_pause,
            })
            remaining = sum(item["status"] == "queued" for item in final["cases"])
            if remaining == queued and cooldown > 0:
                print("No configured fallback is ready. Batch remains paused.", flush=True)
                return 3
            print(f"Designated workflow cases attempted: {30 - remaining}/30", flush=True)
            if any(item["failure_code"] in {"model_configuration", "http_401", "http_402", "http_403"}
                   for item in final["cases"]):
                return 3


if __name__ == "__main__":
    raise SystemExit(main())
