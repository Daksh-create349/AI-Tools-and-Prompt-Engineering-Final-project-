"""Freeze the winning development prompt after validating the paired run."""
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from backend.model_client import strict_json
from evaluation.prompt_optimization.run import HERE, ROOT, VERSIONS, development_inputs, digest, rows
from evaluation.prompt_optimization.score import score
from prompts.render_prompt import build_messages

OUTPUT = ROOT / "prompts" / "frozen_selection.csv"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    measured, scores = score()
    if any(row["http_status"] != "200" for row in measured):
        raise ValueError("Freeze requires a complete paired cohort of provider responses.")
    # max retains the earlier version on a complete tie because scores are in version order.
    chosen = max(scores, key=lambda row: (
        row["urgency_correct"], row["classification_correct"], row["json_compliant"],
        sum(case["quality_points_of_4"] for case in measured if case["version"] == row["version"]),
    ))["version"]
    provider = rows(HERE / "raw_results.csv")
    payloads = dict(development_inputs())
    systems = {}
    input_hashes = {}
    schemas = set()
    models = set()
    thinking = set()
    fingerprints = set()
    seen = Counter()
    for row in provider:
        version = row["version"]
        case_id = row["case_id"]
        if version not in VERSIONS or case_id not in payloads:
            raise ValueError("Raw evidence has an out-of-cohort attempt.")
        fingerprint = row["provider_response"]
        if row["http_status"] == "200":
            if not fingerprint or fingerprint in fingerprints:
                raise ValueError("An HTTP 200 result is missing its unique saved provider response.")
            fingerprints.add(fingerprint)
            if row["status"] == "ok":
                candidate, = strict_json(fingerprint)["candidates"]
                parts = candidate["content"]["parts"]
                generated = strict_json("".join(part["text"] for part in parts if not part.get("thought")))
                if generated != strict_json(row["validated_output"]):
                    raise ValueError("The recorded structured output differs from the provider candidate.")
        seen[(case_id, version)] += 1
        if int(row["attempt"]) != seen[(case_id, version)] or int(row["attempt"]) > 2:
            raise ValueError("Attempt history is out of order or exceeds the bound.")
        bundle = build_messages("main", {"case_id": case_id, "complaint_text": payloads[case_id]},
                                version=version)
        systems.setdefault(version, digest(bundle["messages"][0]["content"]))
        input_hashes.setdefault(case_id, digest(bundle["messages"][1]["content"]))
        schema_hash = digest(json.dumps(bundle["output_schema"], sort_keys=True))
        if (row["system_sha256"] != systems[version] or row["input_sha256"] != input_hashes[case_id]
                or row["schema_sha256"] != schema_hash):
            raise ValueError("Raw evidence does not match the pinned input, template and contract.")
        schemas.add(schema_hash)
        models.add(row["model"])
        thinking.add(row["thinking_level"])
    provider_versions = {json.loads(row["provider_response"]).get("modelVersion")
                         for row in provider if row["http_status"] == "200"}
    if (len(models) != 1 or len(thinking) != 1 or len(schemas) != 1 or len(provider_versions) != 1
            or None in provider_versions or set(systems) != set(VERSIONS)):
        raise ValueError("The controlled model, template or schema condition changed.")
    record = {
        "stage": "main", "version": chosen, "model": next(iter(models)),
        "provider_model_version": next(iter(provider_versions)), "thinking_level": next(iter(thinking)),
        "system_sha256": systems[chosen], "schema_sha256": next(iter(schemas)),
        "template_sha256": sha256(ROOT / "prompts" / chosen / "main.md"),
        "routing_csv_sha256": sha256(ROOT / "data" / "routing_rules.csv"),
        "development_cohort_sha256": sha256(HERE / "development_cohort.csv"),
        "raw_results_sha256": sha256(HERE / "raw_results.csv"),
        "improvement_log_sha256": sha256(HERE / "improvement_log.csv"),
        "selected_at_ist": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds"),
    }
    if OUTPUT.exists():
        previous, = rows(OUTPUT)
        if any(previous[key] != value for key, value in record.items() if key != "selected_at_ist"):
            raise ValueError("The existing freeze record differs from the current experiment.")
    else:
        with OUTPUT.open("x", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, record.keys())
            writer.writeheader()
            writer.writerow(record)
    print(f"Frozen {chosen} on development data. Evidence file: {OUTPUT.name}.")


if __name__ == "__main__":
    freeze()
