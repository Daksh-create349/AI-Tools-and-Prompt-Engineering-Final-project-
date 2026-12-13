"""Software-only workflow tests. All model results are test doubles."""

import csv
import io
import json
import unittest
from unittest.mock import patch

import httpx2
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from backend.database import OFFICER_DISCLOSURES, Store
from backend.main import create_app
from backend.model_client import Attempt, GeminiClient, ModelResult, ROOT, Usage
from backend.triage import DUTY, NOTICES, RESTRICTED, TRIAGE, GateError, RoutingRules, contract


def issue_outputs(case_id):
    return {
        "classification": {"case_id": case_id, "issues": [{
            "issue_id": "I1", "category_code": "storm_drain_blockage", "issue_evidence": "A clogged storm drain",
        }]},
        "location_urgency": {"case_id": case_id, "summary_issue_id": "I1", "issues": [{
            "issue_id": "I1", "location": {"status": "dispatchable", "ward": "CW-01",
                                         "evidence": ["mock site CC-06 in pilot ward CW-01"]},
            "urgency": "medium", "urgency_reason": "The complaint reports shallow ponding along the verge.",
            "urgency_evidence": "shallow ponding along the verge",
        }]},
        "sensitive_case": {"case_id": case_id, "issues": [{"issue_id": "I1", "sensitive": False, "triggers": []}]},
        "fairness": {"case_ids": [case_id], "status": "pass", "findings": []},
    }


STAGES = {
    "# Complaint classification v1": "classification",
    "# Location and urgency extraction v1": "location_urgency",
    "# Sensitive-case detection v1": "sensitive_case",
    "# Fairness check v1": "fairness",
    "# Citizen reply drafting v1": "reply",
}


class ModelDouble:
    def __init__(self):
        self.calls = []
        self.overrides = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def generate(self, _model, system, user, _schema, *, max_attempts, on_response=None):
        assert max_attempts == 1
        payload = json.loads(user)
        stage = STAGES[system.splitlines()[0]]
        case_id = payload.get("case_id") or (payload.get("case") or payload["candidates"][0]["case"])["case_id"]
        self.calls.append(stage)
        out = issue_outputs(case_id)
        if stage == "reply":
            notice = NOTICES["english"][payload["next_step"]]
            assert _schema["$defs"]["reply_output"]["properties"]["message"]["const"] == notice
            out["reply"] = {"case_id": case_id, "reply_language": "english", "status": "draft_only",
                            "message": NOTICES["english"][payload["next_step"]],
                            "transparency_line": "This reply was prepared by the CityCare grievance desk for officer review."}
        code = "ok"
        if stage in self.overrides:
            code, out[stage] = self.overrides[stage](out[stage])
        attempt = Attempt(code, 2, 429 if code == "rate_limited" else 200,
                          30 if code == "rate_limited" else None, Usage(input_tokens=12))
        return ModelResult("local-test-double", 3, (attempt,), out[stage])


def grievance(case_id="CCG-9101"):
    return {"case_id": case_id, "complaint_text":
            "A clogged storm drain at mock site CC-06 in pilot ward CW-01 causes shallow ponding along the verge.",
            "language": "english", "synthetic": True}


class RoutingAndContractTests(unittest.TestCase):
    def test_csv_precedence(self):
        rules = RoutingRules(ROOT / "data/routing_rules.csv")
        base = {
            "case_id": "CCG-9101", "issue_id": "I1", "category_code": "storm_drain_blockage",
            "urgency": "medium", "urgency_reason": "Shallow ponding is reported.",
            "urgency_evidence": "shallow ponding", "sensitive": False, "location_status": "dispatchable",
            "validation_failed": False, "fairness_review_required": False,
        }
        self.assertEqual(rules.decide(base)["routing_rule_id"], "SAN-04")
        self.assertEqual(rules.decide(base)["current_queue"], "Stormwater Drainage Unit")
        self.assertEqual(rules.decide(base | {"location_status": "ward_only"})["current_queue"], TRIAGE)
        self.assertEqual(rules.decide(base | {"fairness_review_required": True})["current_queue"], TRIAGE)
        self.assertEqual(rules.decide(base | {"sensitive": True, "validation_failed": True})["current_queue"], RESTRICTED)
        priority = rules.decide(base | {"sensitive": True, "location_status": "unknown", "urgency": "high"})
        self.assertEqual(priority["current_queue"], DUTY)
        self.assertTrue(priority["restricted_access"])
        self.assertEqual(priority["release_status"], "held_for_officer")

    def test_extra_properties_and_multiline_urgency_are_rejected(self):
        extraction = issue_outputs("CCG-9101")["location_urgency"]
        contract("extraction_output", extraction)
        with self.assertRaises(GateError):
            contract("extraction_output", extraction | {"extra": True})
        extraction["issues"][0]["urgency_reason"] = "Reason one.\nReason two."
        with self.assertRaises(GateError):
            contract("extraction_output", extraction)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.double = ModelDouble()
        self.database = Path(directory) / "test.sqlite3"
        self.client = self.enterContext(TestClient(create_app(
            self.database, client_factory=lambda: self.double, interval_s=0,
            officer_tokens={"officer-one": "local-software-test-officer-token"},
        )))
        self.headers = {"Authorization": "Bearer local-software-test-officer-token"}

    def submit(self, case_id="CCG-9101"):
        response = self.client.post("/api/grievances", headers=self.headers, json=grievance(case_id))
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def decide(self, ticket, decision, overrides=None):
        draft = ticket["draft"]
        data = {"expected_version": ticket["version"], "decision": decision, "reason": "Reviewed synthetic case."}
        if draft:
            data.update(route_revision=draft["route_revision"], draft_revision=draft["revision"],
                        draft_sha256=draft["digest"])
        return self.client.post(f'/api/grievances/{ticket["case_id"]}/decision',
                                headers=self.headers, json=data | (overrides or {}))

    def test_full_chain_approval_and_versioned_edits(self):
        ticket = self.submit()
        self.assertEqual(self.double.calls,
                         ["classification", "location_urgency", "sensitive_case", "fairness", "reply"])
        self.assertEqual([stage["stage"] for stage in ticket["stages"]],
                         ["input_validation", "classification", "location_urgency",
                          "sensitive_case", "fairness", "routing", "reply"])
        self.assertEqual(ticket["status"], "awaiting_review")
        self.assertEqual(ticket["assessment_issues"][0]["issue_evidence"], "A clogged storm drain")
        self.assertEqual(ticket["assessment_issues"][0]["location"]["evidence"],
                         ["mock site CC-06 in pilot ward CW-01"])
        self.assertNotIn("approved_reply", ticket)
        self.assertFalse(ticket["handoff_ready"])
        stale = self.decide(ticket, "approved", {"draft_sha256": "a" * 64})
        self.assertEqual(stale.status_code, 409)
        returned = self.decide(ticket, "returned")
        self.assertEqual(returned.status_code, 200)
        self.assertEqual(returned.json()["status"], "returned")
        edited = self.client.put("/api/grievances/CCG-9101/draft", headers=self.headers, json={
            "expected_version": returned.json()["version"], "reason": "Clarify the acknowledgment.",
            "message": "Thank you for reporting the standing water. Your report is awaiting officer review.",
        }).json()
        self.assertEqual(edited["draft"]["revision"], 2)
        self.assertEqual(self.decide(ticket, "approved").status_code, 409)
        approved = self.decide(edited, "approved")
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "approved")
        self.assertTrue(approved.json()["handoff_ready"])
        self.assertEqual(approved.json()["approved_reply"]["transparency_line"], OFFICER_DISCLOSURES["english"])
        self.assertEqual(edited["draft"]["reply"]["transparency_line"], OFFICER_DISCLOSURES["english"])
        self.assertEqual(self.decide(edited, "approved").status_code, 409)
        audits = self.client.get("/api/grievances/CCG-9101/audit", headers=self.headers).json()
        self.assertTrue(any(event["event"] == "officer_approved" and event["actor"] == "officer-one"
                            for event in audits))
        analytics = self.client.get("/api/analytics", headers=self.headers).json()
        self.assertEqual(analytics["counts"]["status"], {"approved": 1})
        csv_body = self.client.get("/api/exports/stages.csv", headers=self.headers).text
        stages = list(csv.DictReader(io.StringIO(csv_body)))
        self.assertIn('"input_tokens":12', stages[1]["details_json"])

    def test_rejection_holds_handoff_and_cannot_approve_that_version(self):
        ticket = self.submit()
        rejected = self.decide(ticket, "rejected").json()
        self.assertEqual(rejected["status"], "rejected")
        self.assertFalse(rejected["handoff_ready"])
        self.assertNotIn("approved_reply", rejected)
        self.assertEqual(self.decide(rejected, "approved").status_code, 409)

    def test_one_retry_for_the_entire_chain_and_manual_reroute(self):
        def first_invalid(data):
            if self.double.calls.count("classification") == 1:
                data["issues"][0]["issue_evidence"] = "fabricated evidence"
            return "ok", data

        self.double.overrides["classification"] = first_invalid
        self.double.overrides["location_urgency"] = lambda _: ("timeout", None)
        ticket = self.submit()
        self.assertEqual(self.double.calls, ["classification", "classification", "location_urgency"])
        self.assertEqual(ticket["status"], "manual_review")
        self.assertEqual(ticket["current_queue"], TRIAGE)
        self.assertEqual(ticket["failure_code"], "timeout")
        self.assertEqual(self.decide(ticket, "approved").status_code, 409)
        outputs = issue_outputs("CCG-9101")
        response = self.client.put("/api/grievances/CCG-9101/assessment", headers=self.headers, json={
            "classification": outputs["classification"], "extraction": outputs["location_urgency"],
            "sensitivity": outputs["sensitive_case"], "expected_version": ticket["version"],
            "reason": "Checked each observation against the complaint.",
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["routes"][0]["decision"]["routing_rule_id"], "SAN-04")
        self.assertIsNone(response.json()["draft"])
        self.assertEqual(response.json()["assessment_issues"][0]["urgency_evidence"],
                         "shallow ponding along the verge")
        self.assertEqual(response.json()["status"], "manual_review")

    def test_fairness_review_stops_automated_routing_and_drafting(self):
        self.double.overrides["fairness"] = lambda data: ("ok", data | {"status": "review", "findings": [{
            "case_id": "CCG-9101", "issue_id": "I1", "code": "inconsistent_urgency",
            "reason": "Review the urgency before routing.",
        }]})
        ticket = self.submit()
        self.assertEqual(self.double.calls[-1], "reply")
        self.assertEqual(ticket["status"], "awaiting_review")
        self.assertEqual(ticket["current_queue"], TRIAGE)
        self.assertIsNotNone(ticket["draft"])

    def test_batch_pause_on_rate_limit(self):
        self.double.overrides["classification"] = lambda _: ("rate_limited", None)
        batch = self.client.post("/api/batches", headers=self.headers,
                                 json={"grievances": [grievance(), grievance("CCG-9102")]}).json()
        path = f'/api/batches/{batch["batch_id"]}/process'
        first = self.client.post(path, headers=self.headers).json()
        self.assertEqual([ticket["status"] for ticket in first["cases"]], ["manual_review", "queued"])
        self.client.post(path, headers=self.headers)
        self.assertEqual(self.double.calls, ["classification"])

    def test_priority_alert_survives_provider_outage(self):
        self.double.overrides["classification"] = lambda _: ("timeout", None)
        payload = grievance() | {"complaint_text": "A person is trapped in an open sewer manhole."}
        response = self.client.post("/api/grievances", headers=self.headers, json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        ticket = response.json()
        self.assertEqual(ticket["current_queue"], DUTY)
        self.assertTrue(ticket["priority_alert"])
        self.assertEqual(ticket["status"], "manual_review")
        self.assertIsNone(ticket["urgency"])
        self.assertIsNone(ticket["draft"])

    def test_recovered_receipt_resolves_collision_without_sharing_access(self):
        payload = grievance()
        payload.pop("case_id")
        first = self.client.post("/api/public/grievances", json=payload).json()
        second = self.client.post("/api/public/grievances", json=payload).json()
        with Store(self.database).session(write=True) as db:
            db.execute("INSERT INTO public_receipt_aliases VALUES (?,?)",
                       (first["case_id"], second["case_id"]))

        def lookup(case_id, key):
            return self.client.get(f"/api/public/grievances/{case_id}", headers={"X-Tracking-Key": key})

        for receipt in (first, second):
            result = lookup(first["case_id"], receipt["tracking_key"])
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["case_id"], receipt["case_id"])
        self.assertEqual(lookup(second["case_id"], first["tracking_key"]).status_code, 404)
        self.assertEqual(lookup(first["case_id"], "x" * 32).status_code, 404)

    def test_follow_up_thread_remains_private_and_requires_fresh_approval(self):
        payload = grievance()
        payload.pop("case_id")
        receipt = self.client.post("/api/public/grievances", json=payload).json()
        case_id = receipt["case_id"]
        public_url = f"/api/public/grievances/{case_id}"
        officer_url = f"/api/grievances/{case_id}"
        tracking = {"X-Tracking-Key": receipt["tracking_key"]}
        before = self.client.post(f"{officer_url}/process", headers=self.headers).json()
        message = {
            "message": "Correction: the public site is CC-08 in pilot ward CW-02.",
            "request_id": "00000000-0000-4000-8000-000000000001",
        }
        self.assertEqual(self.client.post(f"{public_url}/follow-ups", json=message).status_code, 404)
        blocked = self.client.post(f"{public_url}/follow-ups", headers=tracking,
                                   json=message | {"message": "Email name@example.com."})
        self.assertEqual(blocked.status_code, 422)
        for _ in range(2):
            sent = self.client.post(f"{public_url}/follow-ups", headers=tracking, json=message)
            self.assertEqual(sent.status_code, 201, sent.text)
            self.assertEqual(len(sent.json()["follow_ups"]), 1)
        self.assertEqual(self.decide(before, "approved").status_code, 409)
        listed = self.client.get("/api/grievances?follow_up_pending=true", headers=self.headers).json()
        self.assertEqual([(row["case_id"], row["pending_follow_ups"]) for row in listed], [(case_id, 1)])
        detail = self.client.get(officer_url, headers=self.headers).json()
        item = detail["follow_ups"][0]
        self.assertEqual(detail["complaint_text"], payload["complaint_text"])
        self.assertIsNone(item["reviewed_at"])
        self.assertNotIn("reviewed_at", sent.json()["follow_ups"][0])
        response = self.client.post(f"{officer_url}/follow-ups", headers=self.headers, json={
            "request_id": "00000000-0000-4000-8000-000000000002",
            "message": "Thank you for confirming the public landmark.",
        })
        self.assertEqual(response.status_code, 201, response.text)
        read = self.client.post(f"{officer_url}/follow-ups/review", headers=self.headers, json={"through_id": item["id"]})
        self.assertEqual(read.status_code, 200, read.text)
        self.assertTrue(read.json()["follow_ups"][0]["reviewed_at"])
        self.assertEqual(self.client.get("/api/grievances?follow_up_pending=true", headers=self.headers).json(), [])
        tracked = self.client.get(public_url, headers=tracking).json()
        self.assertEqual([item["sender"] for item in tracked["follow_ups"]], ["resident", "officer"])
        self.assertNotIn("approved_reply", tracked)
        self.assertEqual(self.decide(read.json(), "approved").status_code, 200)
        later = self.client.post(f"{public_url}/follow-ups", headers=tracking, json={
            "request_id": "00000000-0000-4000-8000-000000000003",
            "message": "I can still see standing water near the entrance.",
        }).json()
        self.assertEqual(later["status"], "approved")
        self.assertIn("approved_reply", later)
        self.assertEqual(len(later["follow_ups"]), 3)

    def test_public_receipt_gates_access_and_only_releases_approved_reply(self):
        payload = grievance()
        payload.pop("case_id")
        receipt_response = self.client.post("/api/public/grievances", json=payload)
        self.assertEqual(receipt_response.status_code, 201, receipt_response.text)
        receipt = receipt_response.json()
        case_id = receipt["case_id"]
        url = f"/api/public/grievances/{case_id}"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(url, headers={"X-Tracking-Key": "x" * 32}).status_code, 404)
        receipt_headers = {"X-Tracking-Key": receipt["tracking_key"]}
        public = self.client.get(url, headers=receipt_headers).json()
        self.assertEqual(public["status"], "queued")
        self.assertNotIn("complaint_text", public)
        self.assertNotIn("tracking_key", public)
        self.assertEqual(self.double.calls, [])
        officer = self.client.post(f"/api/grievances/{case_id}/process", headers=self.headers).json()
        self.assertNotIn("approved_reply", self.client.get(url, headers=receipt_headers).json())
        self.assertEqual(self.decide(officer, "approved").status_code, 200)
        released = self.client.get(url, headers=receipt_headers).json()
        self.assertEqual(released["status"], "approved")
        self.assertEqual(released["approved_reply"]["transparency_line"], "This reply was prepared by the CityCare grievance desk for officer review.")
        self.assertNotIn("routes", released)
        self.assertEqual(self.client.get("/api/decision-log").status_code, 401)

    def test_routed_wording_hold_can_reprocess_only_the_draft_once(self):
        # Reproduce a previously saved wording hold from before constrained decoding.
        with patch("backend.workflow.reply_gate", side_effect=GateError("unsupported_reply_wording")):
            ticket = self.submit()
        self.assertEqual(ticket["status"], "manual_review")
        self.assertEqual(ticket["failure_code"], "unsupported_reply_wording")
        self.assertEqual(ticket["current_queue"], TRIAGE)
        self.assertEqual(len(ticket["routes"]), 1)
        route = "/api/grievances/CCG-9101/retry-draft"
        self.assertEqual(self.client.post(route).status_code, 401)
        updated = self.client.post(route, headers=self.headers).json()
        self.assertEqual(updated["status"], "awaiting_review")
        self.assertEqual(updated["current_queue"], "Stormwater Drainage Unit")
        self.assertEqual(self.double.calls.count("classification"), 1)
        self.assertEqual(self.double.calls.count("reply"), 3)
        self.assertNotIn("approved_reply", updated)
        self.assertEqual(self.client.post(route, headers=self.headers).status_code, 409)

    def test_missing_location_stays_in_triage_and_does_not_release_field_handoff(self):
        def missing(data):
            data["issues"][0]["location"] = {"status": "unknown", "ward": None, "evidence": []}
            return "ok", data

        self.double.overrides["location_urgency"] = missing
        response = self.client.post("/api/grievances", headers=self.headers, json=grievance() | {
            "complaint_text": "A clogged storm drain causes shallow ponding along the verge.",
        })
        self.assertEqual(response.status_code, 201)
        ticket = response.json()
        self.assertEqual(ticket["status"], "awaiting_review")
        self.assertEqual(ticket["current_queue"], TRIAGE)
        self.assertIsNone(ticket["ward"])
        self.assertEqual(ticket["draft"]["reply"]["message"], NOTICES["english"]["request_public_landmark"])
        approved = self.decide(ticket, "approved").json()
        self.assertIn("approved_reply", approved)
        self.assertFalse(approved["handoff_ready"])

    def test_editing_ai_wording_changes_public_disclosure(self):
        payload = grievance()
        payload.pop("case_id")
        receipt = self.client.post("/api/public/grievances", json=payload).json()
        path = f'/api/grievances/{receipt["case_id"]}'
        ticket = self.client.post(f"{path}/process", headers=self.headers).json()
        original = ticket["draft"]["reply"]["message"]
        edit = {"expected_version": ticket["version"], "reason": "Reviewed the wording."}
        unchanged = self.client.put(f"{path}/draft", headers=self.headers, json=edit | {"message": original})
        self.assertEqual(unchanged.status_code, 409)
        self.assertEqual(unchanged.json()["detail"], "draft_wording_unchanged")
        wording = "Thank you for reporting the blocked drain."
        edited = self.client.put(f"{path}/draft", headers=self.headers, json=edit | {"message": wording}).json()
        self.assertEqual(self.decide(edited, "approved").status_code, 200)
        released = self.client.get(path.replace("/api/", "/api/public/"),
                                   headers={"X-Tracking-Key": receipt["tracking_key"]}).json()
        self.assertEqual(released["approved_reply"], {"message": wording})

    def test_officer_only_draft_retains_truthful_provenance_on_release(self):
        # Route successfully, then exhaust reply attempts and author the first draft manually.
        self.double.overrides["reply"] = lambda _: ("http_503", None)
        payload = grievance()
        payload.pop("case_id")
        receipt = self.client.post("/api/public/grievances", json=payload).json()
        key = receipt["case_id"]
        ticket = self.client.post(f"/api/grievances/{key}/process", headers=self.headers).json()
        self.assertEqual(ticket["status"], "manual_review")
        self.assertIsNone(ticket["draft"])
        edited = self.client.put(f"/api/grievances/{key}/draft", headers=self.headers, json={
            "expected_version": ticket["version"], "reason": "The model could not draft a reply.",
            "message": "Thank you for reporting this issue. We have received your report.",
        }).json()
        disclosure = OFFICER_DISCLOSURES["english"]
        self.assertEqual(edited["draft"]["reply"]["transparency_line"], disclosure)
        public_headers = {"X-Tracking-Key": receipt["tracking_key"]}
        public_url = f"/api/public/grievances/{key}"
        self.assertNotIn("approved_reply", self.client.get(public_url, headers=public_headers).json())
        self.assertEqual(self.decide(edited, "approved").status_code, 200)
        self.assertNotIn("transparency_line", self.client.get(public_url, headers=public_headers).json()["approved_reply"])
        audit = self.client.get(f"/api/grievances/{key}/audit", headers=self.headers).json()
        self.assertIsNone(audit[-1]["data"]["released_transparency_line"])
        self.assertEqual(audit[-1]["data"]["reply_provenance"], disclosure)

    def test_malformed_provider_json_and_503_exhaust_shared_retry(self):
        seen = []

        def transport(request):
            seen.append(json.loads(request.content))
            if len(seen) == 1:
                return httpx2.Response(200, json={"candidates": [{"finishReason": "STOP",
                    "content": {"parts": [{"text": "{malformed JSON"}]}}]})
            return httpx2.Response(503, json={"error": {"message": "Test outage"}})

        scratch = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict("os.environ", {"GEMINI_API_KEY": "workflow-test-key",
                                                    "CITYCARE_GEMINI_FREE_TIER_CONFIRMED": "yes"}))
        with TestClient(create_app(Path(scratch) / "transport.sqlite3", interval_s=0,
                                  client_factory=lambda: GeminiClient(transport=httpx2.MockTransport(transport)),
                                  officer_tokens={"officer-one": "local-software-test-officer-token"})) as client:
            ticket = client.post("/api/grievances", headers=self.headers, json=grievance()).json()
            self.assertEqual(ticket["status"], "manual_review")
            self.assertIsNone(ticket["draft"])
            self.assertEqual([(s["stage"], s["code"]) for s in ticket["stages"]],
                             [("input_validation", "ok"), ("classification", "invalid_output"),
                              ("classification", "http_503")])
            self.assertEqual(len(seen), 2)

    def test_requires_officer_and_does_not_store_suspect_input(self):
        self.assertEqual(self.client.get("/api/grievances").status_code, 401)
        unsafe = grievance() | {"complaint_text": "Reply to private@example.com about this."}
        response = self.client.post("/api/grievances", headers=self.headers, json=unsafe)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("private@example.com", response.text)
        self.assertEqual(self.client.get("/api/grievances/CCG-9101", headers=self.headers).status_code, 404)
        self.assertEqual(self.double.calls, [])


if __name__ == "__main__":
    unittest.main()
