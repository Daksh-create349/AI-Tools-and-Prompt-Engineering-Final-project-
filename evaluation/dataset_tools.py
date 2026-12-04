"""Audit the CityCare CSVs or export input-only and blind-review files locally."""

import argparse
import csv
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ("english", "hindi", "hinglish")
WARDS = ("CW-01", "CW-02", "CW-03", "CW-04")
URGENCY_LEVELS = {"low", "medium", "high", "critical"}
RAW_FIELDS = ("complaint_id", "city", "complaint_text")
EXPECTED_COUNTS = {"development": 72, "held_out": 288}
ID_FIELD = "complaint_id"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_rows(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def index(rows, name):
    require(all(None not in row and all(value and value.strip() for value in row.values())
                for row in rows), f"{name} has a malformed row or blank field")
    indexed = {row[ID_FIELD]: row for row in rows}
    require(len(indexed) == len(rows), f"{name} contains duplicate IDs")
    return indexed


def expected_queue(label):
    if label["urgency"] in {"critical", "high"}:
        return "Sanitation Duty Officer"
    if label["sensitive"] == "true":
        return "Restricted Officer Review Queue"
    if label["location_status"] == "ward_only" or label["category_code"] == "unclassified":
        return "Central Sanitation Triage Desk"
    return label["proposed_department"]


def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def audit(raw, manifest, labels):
    require(all(tuple(row) == RAW_FIELDS for row in raw.values()), "Raw columns changed")
    require(raw.keys() == manifest.keys() == labels.keys(), "IDs do not join one-to-one")
    require(Counter(row["split"] for row in manifest.values()) == EXPECTED_COUNTS,
            "Wrong split sizes")

    rules = {row["category_code"]: row for row in read_rows("data/routing_rules.csv")}
    pairs = set(product(LANGUAGES, WARDS))
    groups = defaultdict(list)
    # Check duplicates with and without ward tokens to identify accidental reuse.
    unique_text = set()
    ward_normalized_groups = {}
    detailed = []
    for complaint_id, meta in manifest.items():
        label = labels[complaint_id]
        row = raw[complaint_id]
        text = row["complaint_text"]
        key = canonical(text)
        group = meta["scenario_group_id"]
        context = f"{complaint_id} ({group})"
        require(key not in unique_text, f"Duplicate text: {context}")
        unique_text.add(key)
        ward_key = re.sub(r"\bcw-0[1-4]\b", "<ward>", key)
        site_key = re.sub(r"\bcc-\d{2}\b", "<site>", ward_key)
        original_group = ward_normalized_groups.setdefault(site_key, group)
        require(original_group == group, f"Text shared across scenario groups: {context}")

        pair = (meta["language"], meta["synthetic_ward"])
        require(pair in pairs and row["city"] == "Indore", f"Invalid metadata: {context}")
        require(re.findall(r"\bCW-0[1-4]\b", text) == [pair[1]], f"Ward mismatch: {context}")
        devanagari = bool(re.search(r"[\u0900-\u097f]", text))
        require(devanagari == (pair[0] == "hindi"), f"Script mismatch: {context}")
        require(not re.search(
            r"[\w.+-]+@[\w.-]+\.\w+|(?:https?://|\bwww\.)|\b(?:\d[ -]?){10,}\b",
            text,
        ), f"Possible contact information: {context}")

        rule = rules.get(label["category_code"])
        require(rule is not None and rule["rule_id"] == label["routing_rule_id"]
                and rule["proposed_department"] == label["proposed_department"],
                f"Category/department mismatch: {context}")
        require(label["urgency"] in URGENCY_LEVELS
                and label["label_status"] == "provisional", f"Invalid label: {context}")
        require(re.fullmatch(r"[^.!?\r\n]+[.!?]", label["urgency_reason"]),
                f"Urgency reason must be one sentence on one line: {context}")
        require(label["location_status"] in {"ward_only", "dispatchable"}
                and label["location_evidence"] in text
                and (label["location_status"] == "dispatchable") == bool(re.search(r"\bCC-\d{2}\b", text)),
                f"Location mismatch: {context}")
        require(label["sensitive"] == str(label["sensitivity_triggers"] != "none").lower()
                and label["expected_queue"] == expected_queue(label), f"Queue mismatch: {context}")
        require(meta["detailed_validation"] in {"true", "false"}
                and meta["has_spelling_variation"] in {"true", "false"}, f"Invalid flags: {context}")
        if meta["detailed_validation"] == "true":
            require(meta["split"] == "held_out", f"Detailed case outside holdout: {context}")
            detailed.append(complaint_id)
        groups[group].append((meta, label))

    require(len(groups) == 30, "Expected 30 scenario groups")
    for group, members in groups.items():
        cell_counts = Counter((meta["language"], meta["synthetic_ward"]) for meta, _ in members)
        require(cell_counts == dict.fromkeys(pairs, 1), f"Unmatched language-ward cells: {group}")
        require(len({meta["split"] for meta, _ in members}) == 1, f"Group crosses splits: {group}")
        outcomes = {tuple((key, value) for key, value in label.items()
                          if key not in {ID_FIELD, "location_evidence"}) for _, label in members}
        require(len(outcomes) == 1, f"Matched labels disagree: {group}")
        for language in LANGUAGES:
            variants = {re.sub(r"\bCW-0[1-4]\b", "<ward>", raw[label[ID_FIELD]]["complaint_text"])
                        for meta, label in members if meta["language"] == language}
            require(len(variants) == 1, f"Ward pair changes other wording: {group}/{language}")

    for split, total in EXPECTED_COUNTS.items():
        cells = Counter((m["language"], m["synthetic_ward"]) for m in manifest.values()
                        if m["split"] == split)
        require(cells == dict.fromkeys(pairs, total // len(pairs)), f"Unbalanced split: {split}")
    held_out = [labels[key] for key, meta in manifest.items() if meta["split"] == "held_out"]
    require({row["category_code"] for row in held_out} == rules.keys(), "Holdout category missing")
    require({row["urgency"] for row in held_out} == URGENCY_LEVELS, "Holdout urgency missing")
    require(Counter(manifest[key]["language"] for key in detailed) == dict.fromkeys(LANGUAGES, 10),
            "Detail cases must have ten per language")
    require(sorted(Counter(manifest[key]["synthetic_ward"] for key in detailed).values()) == [7, 7, 8, 8],
            "Incorrect detailed ward coverage")
    require({labels[key]["category_code"] for key in detailed} == rules.keys()
            and {labels[key]["urgency"] for key in detailed} == URGENCY_LEVELS,
            "Detailed category or urgency coverage is incomplete")
    print("Audit passed: 360 unique complaints, 30 intact matched groups, and 30 held-out detailed cases.")
    print("Category codes, location evidence, urgency format, sensitivity flags and queue rules agree.")
    print("Semantic grounding and expected labels still require independent human verification.")


def export(raw, manifest, selection, review):
    columns = [ID_FIELD, "complaint_text"]
    review_columns = [
        "reviewed_category_code", "reviewed_urgency", "reviewed_urgency_reason",
        "reviewed_location_status", "reviewed_location_evidence", "reviewed_sensitive",
        "reviewed_sensitivity_triggers", "reviewed_department", "reviewed_queue", "review_notes",
    ] if review else []
    writer = csv.DictWriter(sys.stdout, fieldnames=columns + review_columns, lineterminator="\n")
    writer.writeheader()
    for complaint_id, meta in manifest.items():
        chosen = (meta["detailed_validation"] == "true" if selection == "detailed"
                  else meta["split"] == selection)
        if chosen:
            row = raw[complaint_id]
            writer.writerow({field: row[field] for field in columns})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("audit", "model-input", "blind-review"))
    parser.add_argument("--selection", choices=("development", "held_out", "detailed"))
    args = parser.parse_args()
    raw = index(read_rows("data/raw_grievances.csv"), "raw")
    manifest = index(read_rows("evaluation/evaluation_manifest.csv"), "manifest")
    if args.action == "audit":
        labels = index(read_rows("evaluation/provisional_reference_labels.csv"), "references")
        audit(raw, manifest, labels)
    else:
        if args.selection is None:
            parser.error("exports require --selection")
        require(raw.keys() == manifest.keys(), "Raw and manifest IDs do not match")
        export(raw, manifest, args.selection, review=args.action == "blind-review")


if __name__ == "__main__":
    main()
