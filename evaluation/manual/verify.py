"""Verify complete human-work CSVs without loading reference answers or predictions."""

import argparse
import csv
import re
from datetime import datetime
from pathlib import Path

if __package__:
    from .prepare import ANNOTATION, BASELINE, DIRECTORY, IDENTITY, read
else:
    from prepare import ANNOTATION, BASELINE, DIRECTORY, IDENTITY, read

REASON = re.compile(r"(?=\S)[^.!?।！？\r\n\u0085\u2028\u2029]+[.!?।！？]")
OPTIONAL = {"location_evidence", "sensitivity_evidence", "review_notes"}


def load(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != fields:
            raise ValueError(f"{path.name}: unexpected CSV columns.")
        rows = {}
        for row in reader:
            case_id = row["complaint_id"]
            if None in row or any(value is None for value in row.values()) or case_id in rows:
                raise ValueError(f"{path.name}: duplicate ID or malformed row.")
            rows[case_id] = row
        return rows


def checked(call, message):
    if not call:
        raise ValueError(message)


def verify(path, timed):
    fields = IDENTITY + ANNOTATION + (BASELINE if timed else [])
    template = DIRECTORY / ("manual_baseline_30.csv" if timed else "blind_reference_60.csv")
    expected = load(template, fields)
    actual = load(path, fields)
    rules = read("data/routing_rules.csv")
    categories = {row["category_code"] for row in rules}
    departments = {row["proposed_department"] for row in rules}
    queues = departments | {"Sanitation Duty Officer", "Restricted Officer Review Queue"}
    checked(actual.keys() == expected.keys(), f"{path.name}: case IDs differ from the frozen cohort.")
    for case_id, row in actual.items():
        complaint = row["complaint_text"]
        checked(complaint == expected[case_id]["complaint_text"], f"{case_id}: complaint text changed.")
        for name in fields[2:]:
            checked(name in OPTIONAL or row[name].strip(), f"{case_id}: {name} is blank.")
        checked(row["category_code"] in categories and row["proposed_department"] in departments and
                row["current_queue"] in queues, f"{case_id}: use a valid category, department and queue.")
        checked(row["urgency"] in {"low", "medium", "high", "critical"} and REASON.fullmatch(row["urgency_reason"]),
                f"{case_id}: use one valid urgency level and a one-sentence reason.")
        checked(row["sensitive"] in {"yes", "no"} and
                (row["sensitive"] != "yes" or row["sensitivity_evidence"].strip()),
                f"{case_id}: record the sensitivity decision and trigger when flagged.")
        checked(row["ward"] in {"unknown", "CW-01", "CW-02", "CW-03", "CW-04"}, f"{case_id}: invalid ward field.")
        location = row["location_status"]
        checked(location in {"dispatchable", "ward_only", "unknown", "conflicting"} and
                (location != "ward_only" or row["ward"] != "unknown") and
                (bool(row["location_evidence"].strip()) if location != "unknown"
                 else not row["location_evidence"].strip() and row["ward"] == "unknown"),
                f"{case_id}: location status, ward and evidence are inconsistent.")
        for key in ("issue_evidence", "urgency_evidence", "location_evidence"):
            checked(not row[key] or row[key] in complaint, f"{case_id}: {key} must match a complaint excerpt.")
        if timed:
            try:
                start, end = [datetime.fromisoformat(row[key]) for key in ("started_at_utc", "completed_at_utc")]
                active, interruptions = int(row["active_ms"]), int(row["interruptions"])
                wall_ms = (end - start).total_seconds() * 1000
            except (ValueError, TypeError) as error:
                raise ValueError(f"{case_id}: invalid stopwatch record.") from error
            checked(start.utcoffset() is not None and end.utcoffset() is not None
                    and start.utcoffset().total_seconds() == 0 and end.utcoffset().total_seconds() == 0
                    and wall_ms > 0 and 0 < active <= wall_ms + 1000 and interruptions >= 0
                    and (not interruptions or bool(row["review_notes"].strip())),
                    f"{case_id}: elapsed time, UTC timestamps or interruption notes are inconsistent.")
    return len(actual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("reference", "baseline"))
    parser.add_argument("completed_csv", type=Path)
    args = parser.parse_args()
    try:
        count = verify(args.completed_csv, args.mode == "baseline")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified completeness and format of {count} {args.mode} cases. Human correctness and timing provenance remain for the reviewer.")


if __name__ == "__main__":
    main()
