"""Create blank, answer-free manual evaluation CSVs from raw text and split metadata."""

import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
ROOT = DIRECTORY.parents[1]
IDENTITY = ["complaint_id", "complaint_text"]
ANNOTATION = [
    "category_code", "issue_evidence", "location_status", "location_evidence", "ward",
    "urgency", "urgency_reason", "urgency_evidence", "sensitive", "sensitivity_evidence",
    "proposed_department", "current_queue", "review_notes",
]
BASELINE = ["citizen_reply", "transparency_line", "started_at_utc", "completed_at_utc",
            "active_ms", "interruptions"]


def read(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write(path, columns, rows):
    # Exclusive creation protects the operator's files from accidental regeneration.
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def cohorts(manifest):
    heldout = [row for row in manifest if row["split"] == "held_out"]
    timed = [row for row in heldout if row["detailed_validation"] == "true"]
    cells = defaultdict(list)
    for row in heldout:
        if row["detailed_validation"] == "false":
            cells[row["language"], row["synthetic_ward"]].append(row)
    expected_groups = {row["scenario_group_id"] for row in heldout}
    rng = random.Random(137)
    for _ in range(2000):
        blind = [row for key in sorted(cells) for row in rng.sample(
            sorted(cells[key], key=lambda item: item["complaint_id"]), 5
        )]
        if {row["scenario_group_id"] for row in blind} == expected_groups:
            rng.shuffle(blind)
            timed.sort(key=lambda row: row["complaint_id"])
            rng.shuffle(timed)
            return blind, timed
    raise ValueError("Could not prepare a balanced reference cohort across the held-out scenarios.")


def main():
    manifest = read("evaluation/evaluation_manifest.csv")
    raw = {row["complaint_id"]: row["complaint_text"] for row in read("data/raw_grievances.csv")}
    blind, timed = cohorts(manifest)
    blind_ids = [row["complaint_id"] for row in blind]
    timed_ids = [row["complaint_id"] for row in timed]
    if (len(set(blind_ids)) != 60 or len(set(timed_ids)) != 30 or set(blind_ids) & set(timed_ids)
            or Counter(row["language"] for row in timed) != dict.fromkeys(("english", "hindi", "hinglish"), 10)):
        raise ValueError("Cohort sizes, split isolation or language coverage changed.")
    specs = [
        ("blind_reference_60.csv", IDENTITY + ANNOTATION, blind_ids),
        ("manual_baseline_30.csv", IDENTITY + ANNOTATION + BASELINE, timed_ids),
    ]
    if any((DIRECTORY / filename).exists() for filename, _, _ in specs):
        raise SystemExit("A review template already exists. Move it before regenerating.")
    for filename, columns, ids in specs:
        write(DIRECTORY / filename, columns, [
            {"complaint_id": case_id, "complaint_text": raw[case_id]} for case_id in ids
        ])


if __name__ == "__main__":
    main()
