"""SQLite connections and CityCare persistence."""

import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .triage import Conflict, Missing

DATABASE_PATH = Path(__file__).resolve().parent.parent / "data" / "citycare.sqlite3"

def configured_database_path() -> Path:
    path = Path(os.environ.get("CITYCARE_DATABASE_PATH", DATABASE_PATH))
    if not path.is_absolute():
        raise RuntimeError("CITYCARE_DATABASE_PATH must be an absolute path.")
    return path


def resolve_public_receipt(db, case_id, tracking_key):
    if not tracking_key or len(tracking_key) != 32:
        return None
    digest = hashlib.sha256(tracking_key.encode()).hexdigest()
    candidates = db.execute("""
        SELECT case_id, tracking_digest FROM public_receipts WHERE case_id=?
        UNION ALL
        SELECT r.case_id, r.tracking_digest FROM public_receipt_aliases a
        JOIN public_receipts r USING(case_id) WHERE a.original_case_id=?
    """, (case_id, case_id))
    return next((candidate for candidate, expected in candidates
                 if secrets.compare_digest(expected, digest)), None)


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def connect(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def check_database(path: Path) -> None:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("SELECT case_id FROM grievances LIMIT 0")


def audit(db, case_id, event, data, actor=None):
    db.execute(
        "INSERT INTO audit_events(case_id,event,actor,data_json,created_at) VALUES (?,?,?,?,?)",
        (case_id, event, actor, encode(data), now()),
    )


def action(db, case_id, officer, name, reason, record):
    db.execute("""INSERT INTO officer_actions(case_id,officer_id,action,reason,record_json,created_at)
                  VALUES (?,?,?,?,?,?)""", (case_id, officer, name, reason, encode(record), now()))
    audit(db, case_id, f"officer_{name}", record, officer)


def get_case(db, case_id):
    row = db.execute("SELECT * FROM grievances WHERE case_id=?", (case_id,)).fetchone()
    if row is None:
        raise Missing("grievance_not_found")
    return dict(row)


ALLOWED_TOUCH_FIELDS = frozenset({
    "status", "current_queue", "priority_alert", "restricted", "urgency",
    "urgency_reason", "ward", "processing_ms", "failure_code",
    "route_revision", "draft_revision", "handoff_ready",
})


def touch(db, case_id, **fields):
    if not fields or not set(fields).issubset(ALLOWED_TOUCH_FIELDS):
        raise ValueError("Invalid grievance update field")
    assignments = ", ".join(f"{name}=?" for name in fields)
    db.execute(f"UPDATE grievances SET {assignments}, updated_at=?, version=version+1 WHERE case_id=?",
               (*fields.values(), now(), case_id))


def check_version(row, expected):
    if row["version"] != expected:
        raise Conflict("stale_ticket_version")


def current_routes(db, row):
    return [{"issue_id": route["issue_id"], "rule_version": route["rule_version"],
        "input": json.loads(route["input_json"]),
        "decision": json.loads(route["decision_json"]),
    } for route in db.execute("""SELECT issue_id,rule_version,input_json,decision_json FROM route_decisions
                    WHERE case_id=? AND revision=? ORDER BY CAST(substr(issue_id, 2) AS INTEGER)""",
                              (row["case_id"], row["route_revision"]))]


def current_draft(db, row):
    draft = db.execute("""SELECT revision,route_revision,digest,draft_json,actor FROM drafts
                          WHERE case_id=? AND revision=?""",
                       (row["case_id"], row["draft_revision"])).fetchone()
    if draft is None:
        return None
    data = dict(draft)
    data["reply"] = json.loads(data.pop("draft_json"))
    return data


OFFICER_DISCLOSURES = {
    "english": "A CityCare officer entered this reply. AI may have assisted earlier processing.",
    "hindi": "यह उत्तर CityCare अधिकारी ने दर्ज किया है। पिछली प्रक्रिया में AI की सहायता ली गई हो सकती है।",
    "hinglish": "Yeh reply CityCare officer ne darj kiya hai. Pehle ki processing mein AI ki madad li gayi ho sakti hai.",
}
AI_REVIEW_ACTOR = "codex-ai-preparation"


def disclosed_reply(draft):
    """Resolve provenance from the immutable draft actor, including older revisions."""
    reply = draft["reply"]
    if draft["actor"] in (None, AI_REVIEW_ACTOR):
        return reply
    return reply | {"transparency_line": OFFICER_DISCLOSURES[reply["reply_language"]]}


def public_reply(draft):
    reply = draft["reply"]
    result = {"message": reply["message"]}
    if draft["actor"] in (None, AI_REVIEW_ACTOR):
        result["transparency_line"] = reply["transparency_line"]
    return result


def follow_ups(db, case_id, *, officer=False):
    columns = "id,sender,message,created_at" + (",reviewed_at" if officer else "")
    return [dict(row) for row in db.execute(
        f"SELECT {columns} FROM follow_up_messages WHERE case_id=? ORDER BY id", (case_id,),
    )]


def add_follow_up(db, case_id, sender, message, request_id, actor=None):
    previous = db.execute("""
        SELECT message FROM follow_up_messages WHERE case_id=? AND sender=? AND request_id=?
    """, (case_id, sender, request_id)).fetchone()
    if previous:
        if previous["message"] != message:
            raise Conflict("follow_up_request_already_used")
        return
    stamp = now()
    cursor = db.execute("""
        INSERT INTO follow_up_messages(case_id,sender,message,created_at,request_id)
        VALUES (?,?,?,?,?)
    """, (case_id, sender, message, stamp, request_id))
    if sender == "resident":
        # Invalidate an open assessment or approval so it cannot miss new evidence.
        db.execute("UPDATE grievances SET updated_at=?,version=version+1 WHERE case_id=?", (stamp, case_id))
    else:
        db.execute("UPDATE grievances SET updated_at=? WHERE case_id=?", (stamp, case_id))
    audit(db, case_id, f"{sender}_follow_up", {"message_id": cursor.lastrowid}, actor)


def review_evidence(stages, officer_actions, route_revision, ai_preparation=None):
    recorded = next((json.loads(row["record_json"]) for row in reversed(officer_actions)
                     if row["action"] == "assess"), None)
    if ai_preparation and ai_preparation["route_revision"] == route_revision:
        recorded = ai_preparation
    if recorded:
        classified = extracted = recorded["assessment"]
        sensitivity = recorded["sensitivity"]
    else:
        predictions = {row["stage"]: json.loads(row["details_json"]).get("prediction")
                       for row in stages if row["gate"] == "passed"}
        classified = predictions.get("classification")
        extracted = predictions.get("location_urgency")
        sensitivity = predictions.get("sensitive_case")
    if not classified:
        return []
    extracted_by_issue = {issue["issue_id"]: issue for issue in (extracted or {}).get("issues", [])}
    triggers_by_issue = {issue["issue_id"]: issue["triggers"] for issue in (sensitivity or {}).get("issues", [])}
    return [issue | extracted_by_issue.get(issue["issue_id"], {}) |
            {"triggers": triggers_by_issue.get(issue["issue_id"], [])} for issue in classified["issues"]]


def save_routes(db, row, routed, rule_version):
    revision = row["route_revision"] + 1
    db.executemany("""INSERT INTO route_decisions
                       (case_id,revision,issue_id,rule_version,input_json,decision_json) VALUES (?,?,?,?,?,?)""",
                   ((row["case_id"], revision, inputs["issue_id"], rule_version,
                     encode(inputs), encode(decision)) for inputs, decision in routed))
    return revision


def save_draft(db, row, reply, actor=None):
    revision = row["draft_revision"] + 1
    exact = encode(reply)
    digest = hashlib.sha256(exact.encode()).hexdigest()
    db.execute("""INSERT INTO drafts(case_id,revision,route_revision,digest,draft_json,actor)
                  VALUES (?,?,?,?,?,?)""", (row["case_id"], revision, row["route_revision"], digest, exact, actor))
    return revision


class Store:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(connect(self.path)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    @contextmanager
    def session(self, *, write=False):
        with closing(connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def add(self, cases, actor, *, batch=False):
        batch_id = uuid4().hex if batch else None
        with self.session(write=True) as db:
            if batch:
                db.execute("INSERT INTO batches(batch_id,created_at) VALUES (?,?)", (batch_id, now()))
            for case in cases:
                case_id = case["case_id"]
                existing = db.execute("SELECT complaint_text,language,model FROM grievances WHERE case_id=?",
                                      (case_id,)).fetchone()
                values = (case["complaint_text"], case["language"], case["model"])
                if existing is not None and tuple(existing) != values:
                    raise Conflict("case_id_already_used")
                if existing is None:
                    stamp = now()
                    db.execute("""INSERT INTO grievances(case_id,complaint_text,language,model,created_at,updated_at)
                                  VALUES (?,?,?,?,?,?)""", (case_id, *values, stamp, stamp))
                    self._stage(db, case_id, "input_validation", "passed", "ok", case["intake_ms"], {})
                    audit(db, case_id, "registered", {"synthetic": True}, actor)
                if batch:
                    db.execute("INSERT INTO batch_members(batch_id,case_id) VALUES (?,?)", (batch_id, case_id))
                    audit(db, case_id, "batch_member", {"batch_id": batch_id}, actor)
        return batch_id

    def claim(self, case_id, actor):
        with self.session(write=True) as db:
            row = get_case(db, case_id)
            if row["status"] != "queued":
                raise Conflict("case_not_queued")
            touch(db, case_id, status="processing")
            audit(db, case_id, "processing_started", {}, actor)
            return get_case(db, case_id)

    def stage(self, case_id, name, gate, code, elapsed_ms, details):
        with self.session(write=True) as db:
            self._stage(db, case_id, name, gate, code, elapsed_ms, details)

    @staticmethod
    def _stage(db, case_id, name, gate, code, elapsed_ms, details):
        db.execute("""INSERT INTO stages(case_id,stage,gate,code,elapsed_ms,details_json,created_at)
                      VALUES (?,?,?,?,?,?,?)""", (case_id, name, gate, code, elapsed_ms, encode(details), now()))
        # Keep the audit trail even when the prediction body is not retained.
        audit(db, case_id, "stage_gate", {"stage": name, "gate": gate, "code": code})

    def alert(self, case_id, queue, *, restricted=False, priority=False):
        with self.session(write=True) as db:
            row = get_case(db, case_id)
            if row["status"] != "processing":
                raise Conflict("processing_superseded")
            if row["priority_alert"] and not priority:
                queue = row["current_queue"]
            next_priority = int(priority or row["priority_alert"])
            next_restricted = int(restricted or row["restricted"])
            if (queue, next_priority, next_restricted) != (row["current_queue"], row["priority_alert"], row["restricted"]):
                touch(db, case_id, current_queue=queue, priority_alert=next_priority, restricted=next_restricted)
                audit(db, case_id, "escalated", {"queue": queue, "priority": next_priority, "restricted": next_restricted})

    def ticket(self, case_id):
        with self.session() as db:
            row = get_case(db, case_id)
            row["follow_ups"] = follow_ups(db, case_id, officer=True)
            row["has_public_receipt"] = db.execute(
                "SELECT 1 FROM public_receipts WHERE case_id=?", (case_id,),
            ).fetchone() is not None
            row["routes"] = current_routes(db, row)
            draft = current_draft(db, row)
            # A superseded draft remains in the history, but is not the current reply.
            row["draft"] = draft if draft and draft["route_revision"] == row["route_revision"] else None
            if row["draft"]:
                row["draft"] = draft | {"reply": disclosed_reply(draft)}
            stages = [dict(stage) for stage in db.execute(
                "SELECT stage,gate,code,elapsed_ms,created_at,details_json FROM stages WHERE case_id=? ORDER BY id",
                (case_id,))]
            actions = [dict(item) for item in db.execute(
                "SELECT officer_id,action,reason,created_at,record_json FROM officer_actions WHERE case_id=? ORDER BY id",
                (case_id,))]
            prepared = db.execute("""
                SELECT data_json FROM audit_events WHERE case_id=? AND event='ai_review_prepared'
                ORDER BY id DESC LIMIT 1
            """, (case_id,)).fetchone()
            row["assessment_issues"] = review_evidence(
                stages, actions, row["route_revision"], json.loads(prepared["data_json"]) if prepared else None,
            )
            row["stages"] = [{k: v for k, v in stage.items() if k != "details_json"} for stage in stages]
            row["officer_actions"] = [{k: v for k, v in item.items() if k != "record_json"} for item in actions]
            if row["status"] == "approved" and row["draft"]:
                row["approved_reply"] = row["draft"]["reply"] | {"status": "approved"}
            return row

    def batch_info(self, batch_id):
        with self.session() as db:
            batch = db.execute("SELECT * FROM batches WHERE batch_id=?", (batch_id,)).fetchone()
            if not batch:
                raise Missing("batch_not_found")
            rows = [dict(item) for item in db.execute("""SELECT g.case_id,g.status,g.current_queue,g.failure_code
                FROM batch_members b JOIN grievances g USING(case_id) WHERE b.batch_id=? ORDER BY b.rowid""", (batch_id,))]
            return dict(batch) | {"cases": rows}
