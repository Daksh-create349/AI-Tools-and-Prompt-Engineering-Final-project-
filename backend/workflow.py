"""Run the split prompt chain and persist officer-controlled ticket revisions."""

import asyncio
import json
import logging
import time
from dataclasses import asdict
from datetime import UTC, datetime

from prompts.render_prompt import build_messages

from .database import action, audit, check_version, current_draft, current_routes, disclosed_reply, follow_ups, get_case, public_reply, save_draft, save_routes, touch
from .model_client import ConfigurationError, GENERATE_RETRY_CODES, GeminiClient
from .triage import (
    CATALOG, DUTY, NOTICES, PRIORITY_CUE, RESTRICTED, TRIAGE, URGENCY, Conflict, GateError,
    classification_gate, contract, extraction_gate, fairness_gate, merge_assessment,
    reply_gate, require, sensitivity_gate, validate,
)

LOGGER = logging.getLogger(__name__)


def elapsed(started):
    return round((time.monotonic() - started) * 1000)


def active_case(db, case_id):
    row = get_case(db, case_id)
    if row["status"] != "processing":
        raise Conflict("processing_superseded")
    return row


class StageFailure(Exception):
    def __init__(self, code, retry_after=None):
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


def proposed_queue(decisions, summary_issue_id):
    queues = {decision["current_queue"] for decision in decisions}
    return next((candidate for candidate in (DUTY, RESTRICTED, TRIAGE) if candidate in queues),
                next(decision["current_queue"] for decision in decisions
                     if decision["issue_id"] == summary_issue_id))


def case_payload(row):
    return {key: row[key] for key in ("case_id", "complaint_text")}


class Workflow:
    def __init__(self, store, rules, client_factory=GeminiClient, *, interval_s=5):
        self.store = store
        self.rules = rules
        self.client_factory = client_factory
        self.provider_lock = asyncio.Lock()
        self.interval_s = interval_s
        self.next_request = 0.0
        self.quota_until = 0.0

    async def process(self, case_id, actor, *, retry_draft=False):
        if retry_draft:
            with self.store.session(write=True) as db:
                row = get_case(db, case_id)
                routes = current_routes(db, row)
                already_retried = db.execute(
                    "SELECT 1 FROM audit_events WHERE case_id=? AND event='draft_reprocessing_started'",
                    (case_id,)).fetchone()
                if (row["status"] != "manual_review" or row["failure_code"] != "unsupported_reply_wording"
                        or not routes or row["draft_revision"] or already_retried):
                    raise Conflict("draft_reprocessing_unavailable")
                touch(db, case_id, status="processing")
                audit(db, case_id, "draft_reprocessing_started", {"route_revision": row["route_revision"]}, actor)
        else:
            row = self.store.claim(case_id, actor)
        previous_ms = (row["processing_ms"] or 0) if retry_draft else 0
        started = time.monotonic() - previous_ms / 1000
        try:
            if not retry_draft and PRIORITY_CUE.search(row["complaint_text"]):
                self.store.alert(case_id, DUTY, priority=True, restricted=True)
            async with self.client_factory() as client:
                runner = CaseRun(self, client, row)
                if retry_draft:
                    runner.retry_available = False
                    await runner.draft(
                        bool(row["priority_alert"]),
                        any(route["input"]["location_status"] != "dispatchable" for route in routes))
                else:
                    await runner.execute()
            with self.store.session(write=True) as db:
                current = active_case(db, case_id)
                fields = {}
                if retry_draft:
                    summary = max(routes, key=lambda route: URGENCY.index(route["input"]["urgency"]))
                    queue = DUTY if current["priority_alert"] else proposed_queue(
                        [route["decision"] for route in routes], summary["issue_id"])
                    fields["current_queue"] = queue
                touch(db, case_id, status="awaiting_review", processing_ms=elapsed(started),
                      failure_code=None, **fields)
                audit(db, case_id, "ready_for_officer", fields)
            return None
        except (GateError, StageFailure, ConfigurationError) as error:
            code = "model_configuration" if isinstance(error, ConfigurationError) else str(error)
            self.hold(case_id, code, started)
            return error.retry_after if isinstance(error, StageFailure) else None
        except Conflict:
            return None
        except asyncio.CancelledError:
            self.hold(case_id, "processing_interrupted", started)
            raise
        except Exception as error:
            # Raw exceptions may include request data. Keep diagnostics to safe type information.
            LOGGER.error("Unexpected workflow failure type=%s", type(error).__name__)
            self.hold(case_id, "unexpected_processing_error", started)
            return None

    def hold(self, case_id, code, started):
        with self.store.session(write=True) as db:
            row = get_case(db, case_id)
            if row["status"] != "processing":
                return
            queue = row["current_queue"] if row["priority_alert"] or row["restricted"] else TRIAGE
            touch(db, case_id, status="manual_review", current_queue=queue or TRIAGE,
                  failure_code=code, processing_ms=elapsed(started))
            audit(db, case_id, "held_for_officer", {"code": code, "queue": queue or TRIAGE})

    def routed(self, assessment, sensitivity, *, fairness_review_required=False):
        routed = []
        for issue, flag in zip(assessment["issues"], sensitivity["issues"], strict=True):
            inputs = {key: issue[key] for key in
                      ("issue_id", "category_code", "urgency", "urgency_reason", "urgency_evidence")}
            inputs.update(case_id=assessment["case_id"], sensitive=flag["sensitive"],
                          location_status=issue["location"]["status"],
                          validation_failed=False, fairness_review_required=fairness_review_required)
            routed.append((inputs, self.rules.decide(inputs)))
        return routed

    def save_assessment(self, db, row, assessment, routed, *, manual=False):
        summary_id = assessment["summary_issue_id"]
        summary = next(issue for issue in assessment["issues"] if issue["issue_id"] == summary_id)
        revision = save_routes(db, row, routed, self.rules.version)
        queues = {decision["current_queue"] for _, decision in routed}
        priority = DUTY in queues or (not manual and row["priority_alert"])
        restricted = any(decision["restricted_access"] for _, decision in routed) or (
            not manual and row["restricted"])
        queue = proposed_queue([decision for _, decision in routed], summary_id)
        touch(db, row["case_id"], route_revision=revision, current_queue=DUTY if priority else queue,
              priority_alert=int(bool(priority)), restricted=int(bool(restricted)),
              urgency=summary["urgency"], urgency_reason=summary["urgency_reason"], ward=summary["location"]["ward"],
              handoff_ready=0)
        audit(db, row["case_id"], "route_proposed", {"revision": revision, "rules": self.rules.version})

    def manual_assessment(self, case_id, payload, actor):
        with self.store.session(write=True) as db:
            row = get_case(db, case_id)
            check_version(row, payload.expected_version)
            stale = (row["status"] == "processing" and
                     (datetime.now(UTC) - datetime.fromisoformat(row["updated_at"])).total_seconds() >= 900)
            if row["status"] not in {"manual_review", "returned", "awaiting_review"} and not stale:
                raise Conflict("manual_assessment_not_available")
            case = case_payload(row)
            resident_text = [item["message"] for item in follow_ups(db, case_id) if item["sender"] == "resident"]
            case["complaint_text"] = "\n\n".join([case["complaint_text"], *resident_text])
            classified = contract("classification_output", payload.classification)
            classification_gate(case, classified)
            extracted = contract("extraction_output", payload.extraction)
            extraction_gate(case, classified, extracted)
            sensitivity = contract("sensitivity_output", payload.sensitivity)
            sensitivity_gate(case, classified, sensitivity)
            assessment = merge_assessment(classified, extracted)
            routes = self.routed(assessment, sensitivity)
            self.save_assessment(db, row, assessment, routes, manual=True)
            touch(db, case_id, status="manual_review", failure_code=None)
            action(db, case_id, actor, "assess", payload.reason,
                   {"route_revision": row["route_revision"] + 1, "assessment": assessment,
                    "sensitivity": sensitivity})

    def edit(self, case_id, payload, actor):
        with self.store.session(write=True) as db:
            row = get_case(db, case_id)
            check_version(row, payload.expected_version)
            if row["status"] not in {"manual_review", "awaiting_review", "returned"} or not row["route_revision"]:
                raise Conflict("draft_edit_unavailable")
            previous = current_draft(db, row)
            if (previous and previous["route_revision"] == row["route_revision"]
                    and previous["reply"]["message"].strip() == payload.message.strip()):
                raise Conflict("draft_wording_unchanged")
            disclosure = next(item["then"]["properties"]["transparency_line"]["const"]
                              for item in CATALOG["$defs"]["reply_output"]["allOf"]
                              if item["if"]["properties"]["reply_language"]["const"] == row["language"])
            draft = contract("reply_output", {
                "case_id": case_id, "reply_language": row["language"], "status": "draft_only",
                "message": payload.message, "transparency_line": disclosure,
            })
            reply_gate({"case_id": case_id, "reply_language": row["language"]}, draft,
                       self.rules.departments, automated=False)
            revision = save_draft(db, row, draft, actor)
            touch(db, case_id, draft_revision=revision, status="awaiting_review", handoff_ready=0, failure_code=None)
            action(db, case_id, actor, "edit", payload.reason, {"draft_revision": revision})

    def decide(self, case_id, payload, actor):
        with self.store.session(write=True) as db:
            row = get_case(db, case_id)
            check_version(row, payload.expected_version)
            if row["status"] not in {"awaiting_review", "manual_review", "returned"}:
                raise Conflict("officer_decision_unavailable")
            draft = current_draft(db, row)
            current = draft and draft["route_revision"] == row["route_revision"]
            if payload.decision == "approved" and (row["status"] != "awaiting_review" or not current):
                raise Conflict("current_draft_required")
            if current:
                if (payload.route_revision, payload.draft_revision, payload.draft_sha256) != (
                        draft["route_revision"], draft["revision"], draft["digest"]):
                    raise Conflict("stale_draft_or_route")
                routes = current_routes(db, row)
                contract("officer_review_input", {
                    "case_id": case_id, "route_revision": draft["route_revision"],
                    "draft_revision": draft["revision"], "draft_sha256": draft["digest"],
                    "routing_decisions": [route["decision"] for route in routes], "draft": draft["reply"],
                })
                record = contract("officer_decision", {
                    "case_id": case_id, "route_revision": draft["route_revision"],
                    "draft_revision": draft["revision"], "draft_sha256": draft["digest"],
                    "officer_id": actor, "decision": payload.decision, "decision_reason": payload.reason,
                })
                handoff = payload.decision == "approved" and not row["failure_code"] and all(
                    route["input"]["location_status"] == "dispatchable"
                    and route["input"]["category_code"] != "unclassified" for route in routes)
            else:
                if any(value is not None for value in (payload.route_revision, payload.draft_revision, payload.draft_sha256)):
                    raise Conflict("no_current_draft")
                record = {"case_id": case_id, "decision": payload.decision, "without_draft": True}
                handoff = False
            if payload.decision == "approved":
                record["released_transparency_line"] = public_reply(draft).get("transparency_line")
                record["reply_provenance"] = disclosed_reply(draft)["transparency_line"]
            touch(db, case_id, status=payload.decision, handoff_ready=int(handoff))
            action(db, case_id, actor, payload.decision, payload.reason, record)


class CaseRun:
    def __init__(self, workflow, client, row):
        self.workflow = workflow
        self.client = client
        self.row = row
        self.case = case_payload(row)
        self.retry_available = True

    async def prompt(self, stage, payload, gate, instruction="", *, fixed_reply=None):
        request = build_messages(stage, payload)
        if fixed_reply is not None:
            # Constrain decoding to the same approved wording verified by the local gate.
            request["output_schema"]["$defs"]["reply_output"]["properties"]["message"]["const"] = fixed_reply
        started = time.monotonic()
        try:
            validate(request["input_schema"], payload)
        except GateError as error:
            self.workflow.store.stage(self.case["case_id"], stage, "failed", str(error), elapsed(started),
                                      {"boundary": "input"})
            raise
        system, user = (message["content"] for message in request["messages"])
        attempt = 1
        while True:
            async with self.workflow.provider_lock:
                now = time.monotonic()
                if self.workflow.quota_until > now:
                    self.workflow.store.stage(self.case["case_id"], stage, "failed", "rate_limit_pause", 0, {})
                    raise StageFailure("rate_limit_pause", self.workflow.quota_until - now)
                await asyncio.sleep(max(0, self.workflow.next_request - now))
                self.workflow.next_request = time.monotonic() + self.workflow.interval_s
                correction = ("\nThe previous result failed validation. Follow the contract and evidence rules."
                              if attempt == 2 else "")
                rejection_body = []
                result = await self.client.generate(self.row["model"], system + instruction + correction,
                                                    user, request["output_schema"], max_attempts=1,
                                                    on_response=rejection_body.append)
                if result.status == "rate_limited":
                    self.workflow.quota_until = time.monotonic() + max(
                        5, result.quota_retry_after_s)
            code = result.status
            if code == "ok":
                try:
                    validate(request["output_schema"], result.output)
                    gate(result.output)
                except GateError as error:
                    code = str(error)
            with self.workflow.store.session() as db:
                active_case(db, self.case["case_id"])
            status = ("review" if stage == "fairness" and code == "ok" and result.output["status"] == "review"
                      else "passed" if code == "ok" else "failed")
            logged_code = "fairness_review_required" if status == "review" else code
            self.workflow.store.stage(self.case["case_id"], stage, status, logged_code, result.elapsed_ms, {
                "attempt": attempt, "model": result.model, "provider": result.provider,
                "model_version": result.model_version, "prompt_version": request["version"],
                "rules_sha256": request["category_policy_sha256"],
                **({"reply_wording_contract": "exact_message"} if fixed_reply is not None else {}),
                "transport": [asdict(item) for item in result.attempts],
                "prediction": result.output if code == "ok" else None,
                **({"rejected_prediction": result.output} if code != "ok" and result.status == "ok" else {}),
                **({"rejected_provider_response": rejection_body[0][:20000],
                    "rejected_body_truncated": len(rejection_body[0]) > 20000}
                   if result.status == "invalid_output" and rejection_body else {}),
            })
            if code == "ok":
                return result.output
            if code == "rate_limited":
                raise StageFailure(code, max(5, result.quota_retry_after_s))
            if not self.retry_available or (result.status != "ok" and code not in GENERATE_RETRY_CODES):
                raise StageFailure(code)
            self.retry_available = False
            attempt += 1

    async def execute(self):
        case_id = self.case["case_id"]
        classified = await self.prompt("classification", self.case, lambda data: classification_gate(self.case, data))
        classified_case = {"case": self.case, "classification": classified}
        extracted = await self.prompt("location_urgency", classified_case,
                                      lambda data: extraction_gate(self.case, classified, data))
        assessment = merge_assessment(classified, extracted)
        top = next(i for i in assessment["issues"] if i["issue_id"] == assessment["summary_issue_id"])
        with self.workflow.store.session(write=True) as db:
            active_case(db, case_id)
            touch(db, case_id, urgency=top["urgency"], urgency_reason=top["urgency_reason"],
                  ward=top["location"]["ward"])
        if top["urgency"] in {"high", "critical"}:
            self.workflow.store.alert(case_id, DUTY, priority=True)
        try:
            sensitivity = await self.prompt("sensitive_case", classified_case,
                                            lambda data: sensitivity_gate(self.case, classified, data))
        except StageFailure as error:
            if error.code in {"rate_limited", "rate_limit_pause"}:
                raise
            has_cue = bool(PRIORITY_CUE.search(self.case["complaint_text"]))
            sensitivity = {"case_id": case_id, "issues": [
                {"issue_id": i["issue_id"], "sensitive": has_cue, "triggers": []} for i in assessment["issues"]
            ]}
        if any(issue["sensitive"] for issue in sensitivity["issues"]):
            self.workflow.store.alert(case_id, RESTRICTED, restricted=True)
        try:
            fairness = await self.prompt("fairness", {"mode": "individual", "candidates": [{
                "case": self.case, "triage": assessment, "sensitivity": sensitivity,
            }]}, lambda data: fairness_gate(assessment, data))
            fairness_review_required = fairness["status"] == "review"
        except StageFailure as error:
            if error.code in {"rate_limited", "rate_limit_pause"}:
                raise
            fairness_review_required = True
        started = time.monotonic()
        try:
            routes = self.workflow.routed(assessment, sensitivity, fairness_review_required=fairness_review_required)
            with self.workflow.store.session(write=True) as db:
                self.workflow.save_assessment(db, active_case(db, case_id), assessment, routes)
        except GateError as error:
            self.workflow.store.stage(case_id, "routing", "failed", str(error), elapsed(started), {})
            raise
        self.workflow.store.stage(case_id, "routing", "passed", "ok", elapsed(started),
                                  {"rules_sha256": self.workflow.rules.version})
        priority = top["urgency"] in {"high", "critical"} or bool(PRIORITY_CUE.search(self.case["complaint_text"]))
        missing = any(issue["location"]["status"] != "dispatchable" for issue in assessment["issues"])
        await self.draft(priority, missing)

    async def draft(self, priority, missing):
        case_id = self.case["case_id"]
        step = ("priority_officer_review" if priority else "request_public_landmark" if missing
                else "pending_officer_review")
        context = {"case_id": case_id, "reply_language": self.row["language"], "safe_facts": [], "next_step": step}
        notice = NOTICES[context["reply_language"]][step]
        draft = await self.prompt("reply", context,
                                  lambda data: reply_gate(context, data, self.workflow.rules.departments, automated=True),
                                  "\nFor this pilot, return this exact approved wording for message: " +
                                  json.dumps(notice, ensure_ascii=False), fixed_reply=notice)
        with self.workflow.store.session(write=True) as db:
            revision = save_draft(db, active_case(db, case_id), draft)
            touch(db, case_id, draft_revision=revision)
            audit(db, case_id, "draft_saved", {"draft_revision": revision})
