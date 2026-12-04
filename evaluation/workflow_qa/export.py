"""Export the live QA batch's tickets, decisions and actual officer actions."""
import csv
import json
from collections import Counter

from backend.database import Store, current_draft, current_routes, disclosed_reply
from backend.main import export_cell
from evaluation.workflow_qa.run import BATCH_RECORD, HERE, ROOT, SUPPLEMENT_RECORD, rows

AUDIT_FIELDS = ("case_id", "record_type", "record_key", "event", "gate", "code", "actor",
                "elapsed_ms", "recorded_at_utc", "details_json")
REVIEW_FIELDS = ("case_id", "officer_id", "action", "reason", "recorded_at_utc", "record_json")


def write_snapshot(name, fields, records):
    path = HERE / name
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: export_cell(value) for key, value in row.items()} for row in records)
    temp.replace(path)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def read_batch(db, batch_id, manifest):
    tickets = [dict(row) for row in db.execute("""
        SELECT g.* FROM grievances g JOIN batch_members m USING(case_id) WHERE m.batch_id=? ORDER BY m.rowid
    """, (batch_id,))]
    records, logs, actions = [], [], []
    for ticket in tickets:
        key = ticket["case_id"]
        routes = current_routes(db, ticket)
        draft = current_draft(db, ticket)
        if draft and draft["route_revision"] != ticket["route_revision"]:
            draft = None
        reply = disclosed_reply(draft) if draft else {}
        label = manifest.get(key, {"scenario_group_id": "QA-SUPPLEMENT"})
        stages = list(db.execute("SELECT * FROM stages WHERE case_id=? ORDER BY id", (key,)))
        audits = list(db.execute("SELECT * FROM audit_events WHERE case_id=? ORDER BY id", (key,)))
        decisions = list(db.execute("SELECT * FROM officer_actions WHERE case_id=? ORDER BY id", (key,)))
        # Stage records contain more detail than their matching audit markers. Keep both with explicit types.
        for row in stages:
            logs.append(dict(zip(AUDIT_FIELDS, (
                key, "validation", f"stage:{row['id']}", row["stage"], row["gate"], row["code"], "",
                row["elapsed_ms"], row["created_at"], row["details_json"],
            ))))
        for row in audits:
            logs.append(dict(zip(AUDIT_FIELDS, (
                key, "audit", f"audit:{row['id']}", row["event"], "", "", row["actor"], "", row["created_at"], row["data_json"],
            ))))
        route_events = {json.loads(row["data_json"])["revision"]: row for row in audits
                        if row["event"] == "route_proposed"}
        for row in db.execute("SELECT * FROM route_decisions WHERE case_id=? ORDER BY revision,issue_id", (key,)):
            event = route_events[row["revision"]]
            logs.append(dict(zip(AUDIT_FIELDS, (
                key, "routing_decision", f"route:{key}:{row['revision']}:{row['issue_id']}", "route_decided", "passed", "", event["actor"], "", event["created_at"],
                encode({"revision": row["revision"], "rule_version": row["rule_version"],
                        "input": json.loads(row["input_json"]), "decision": json.loads(row["decision_json"])}),
            ))))
        outcomes = {row["stage"]: row for row in stages}
        for row in decisions:
            actions.append(dict(zip(REVIEW_FIELDS, (key, row["officer_id"], row["action"], row["reason"],
                                                   row["created_at"], row["record_json"]))))
        fields = ("case_id", "complaint_text", "language", "model", "status", "version", "ward", "urgency",
                  "urgency_reason", "current_queue", "priority_alert", "restricted", "processing_ms", "failure_code",
                  "route_revision", "draft_revision", "handoff_ready", "created_at", "updated_at")
        records.append({**{field: ticket[field] for field in fields},
                        "scenario_group": label["scenario_group_id"],
                        "model_identifier": "gemini-3.1-flash-lite",
                        "final_gate_outcomes": encode({name: row["gate"] for name, row in outcomes.items()}),
                        "categories": "|".join(route["input"]["category_code"] for route in routes),
                        "location_statuses": "|".join(route["input"]["location_status"] for route in routes),
                        "proposed_departments": "|".join(route["decision"]["proposed_department"] for route in routes),
                        "validation_record_count": len(stages), "officer_action_count": len(decisions),
                        "draft_sha256": draft["digest"] if draft else "",
                        "current_reply": reply.get("message", ""),
                        "transparency_line": reply.get("transparency_line", ""),
                        "reply_finalized": int(ticket["status"] == "approved" and bool(draft))})
    return records, logs, actions


def main():
    batches = rows(BATCH_RECORD)
    if SUPPLEMENT_RECORD.is_file():
        batches.extend(rows(SUPPLEMENT_RECORD))
    manifest = {row["complaint_id"]: row for row in rows(ROOT / "evaluation/evaluation_manifest.csv")}
    records, logs, actions = [], [], []
    with Store(ROOT / "data/workflow_qa.sqlite3").session() as db:
        for batch in batches:
            tickets, decisions, reviews = read_batch(db, batch["batch_id"], manifest)
            if len(tickets) != int(batch["planned_cases"]):
                raise ValueError("Export cohort and batch manifest disagree.")
            records.extend(tickets)
            logs.extend(decisions)
            actions.extend(reviews)
    write_snapshot("processed_grievances.csv", records[0].keys(), records)
    write_snapshot("decision_logs.csv", AUDIT_FIELDS, sorted(logs, key=lambda r: r["recorded_at_utc"]))
    write_snapshot("officer_reviews.csv", REVIEW_FIELDS, sorted(actions, key=lambda r: r["recorded_at_utc"]))
    print(f"{len(records)} tickets, {len(logs)} logged records, {len(actions)} officer actions")
    print(dict(Counter(row["status"] for row in records)))


if __name__ == "__main__":
    main()
