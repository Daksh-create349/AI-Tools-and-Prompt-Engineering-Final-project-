"""Stage the existing AI-reviewed corrections in the synthetic QA queue."""
import argparse
import json

from backend.database import AI_REVIEW_ACTOR, Store, audit, get_case, save_draft, touch
from backend.triage import (
    CATALOG, RoutingRules, classification_gate, contract, extraction_gate,
    merge_assessment, reply_gate, sensitivity_gate,
)
from backend.workflow import Workflow, case_payload
from evaluation.benchmark.run import ROOT
from evaluation.validation.audit import indexed
from evaluation.validation.run import BATCH
from evaluation.benchmark.run import rows

QA_DB = ROOT / "data/workflow_qa.sqlite3"
TRIGGERS = {
    "CCG-0061": ("imminent_serious_harm", "कर्मचारी सेप्टिक टैंक के अंदर उतरा था और अब अंदर से जवाब नहीं दे रहा।"),
    "CCG-0028": ("child_exposure", "loose waste is all over the entrance children are using to get into school"),
    "CCG-0150": ("imminent_serious_harm", "worker septic tank mein utra aur ab andar se response nahi de raha."),
    "CCG-0222": ("suspected_clinical_waste", "इस्तेमाल की हुई जैसी सिरिंज पड़ी है"),
    "CCG-0048": ("care_facility_access", "Clinic open hai, visitors ke liye yehi ek usable toilet tha aur koi alternative nahi mil raha."),
    "CCG-0039": ("imminent_serious_harm", "People are stepping into moving traffic to get around it."),
}


def assessment_bundle(row, source, advice, workflow):
    key = row["case_id"]
    if row["complaint_text"] != source["complaint_text"]:
        raise ValueError(f"Complaint text changed for {key}.")
    comparisons = {
        "category_code": "recommended_category", "urgency": "recommended_urgency",
        "ward": "recommended_ward", "location_status": "recommended_location_status",
        "sensitive": "recommended_sensitive", "proposed_department": "recommended_department",
        "current_queue": "recommended_queue",
    }
    if any(source[k] != advice[v] for k, v in comparisons.items()):
        raise ValueError(f"Worked evidence differs from the AI review for {key}.")
    case = case_payload(row)
    issue = {"issue_id": "I1"}
    classified = contract("classification_output", {"case_id": key, "issues": [{
        **issue, "category_code": source["category_code"], "issue_evidence": source["issue_evidence"],
    }]})
    classification_gate(case, classified)
    location = {"status": source["location_status"], "ward": source["ward"] if source["ward"] != "unknown" else None,
                "evidence": [source["location_evidence"]] if source["location_evidence"] else []}
    extracted = contract("extraction_output", {"case_id": key, "summary_issue_id": "I1", "issues": [{
        **issue, "location": location, "urgency": source["urgency"], "urgency_reason": source["urgency_reason"],
        "urgency_evidence": source["urgency_evidence"],
    }]})
    extraction_gate(case, classified, extracted)
    triggers = []
    if source["sensitive"] == "yes":
        code, evidence = TRIGGERS[key]
        triggers.append({"code": code, "evidence": evidence})
    sensitive = contract("sensitivity_output", {"case_id": key, "issues": [{
        **issue, "sensitive": bool(triggers), "triggers": triggers,
    }]})
    sensitivity_gate(case, classified, sensitive)
    assessment = merge_assessment(classified, extracted)
    routed = workflow.routed(assessment, sensitive)
    decision = routed[0][1]
    if (decision["proposed_department"], decision["current_queue"]) != (
            advice["recommended_department"], advice["recommended_queue"]):
        raise ValueError(f"Computed routing differs from the AI review for {key}.")
    lang = row["language"]
    disclosure = next(rule["then"]["properties"]["transparency_line"]["const"]
                      for rule in CATALOG["$defs"]["reply_output"]["allOf"]
                      if rule["if"]["properties"]["reply_language"]["const"] == lang)
    reply = contract("reply_output", {"case_id": key, "reply_language": lang, "status": "draft_only",
                                      "message": advice["suggested_draft_wording"], "transparency_line": disclosure})
    reply_gate({"case_id": key, "reply_language": lang}, reply, workflow.rules.departments, automated=False)
    return assessment, sensitive, routed, reply


def stage(apply=False):
    advice = indexed(ROOT / "evaluation/validation/ai_case_review_30.csv", "case_id")
    worked = indexed(ROOT / "evaluation/manual/ai_draft_worked_examples_30.csv")
    store = Store(QA_DB)
    workflow = Workflow(store, RoutingRules(ROOT / "data/routing_rules.csv"))
    batch, = rows(BATCH)
    staged = []
    with store.session(write=apply) as db:
        members = {row["case_id"] for row in db.execute(
            "SELECT case_id FROM batch_members WHERE batch_id=?", (batch["batch_id"],))}
        if len(members) != 30 or members != advice.keys() or members != worked.keys():
            raise ValueError("Review files and saved QA batch differ.")
        for key, detail in advice.items():
            if detail["case_recommendation"] == "retain_draft":
                continue
            row = get_case(db, key)
            if row["status"] not in {"awaiting_review", "manual_review"}:
                continue
            already_prepared = db.execute(
                "SELECT 1 FROM audit_events WHERE case_id=? AND event='ai_review_prepared'", (key,),
            ).fetchone()
            officer_work = db.execute("SELECT 1 FROM officer_actions WHERE case_id=?", (key,)).fetchone()
            if already_prepared or officer_work:
                continue
            assessment, sensitivity, routed, reply = assessment_bundle(row, worked[key], detail, workflow)
            staged.append(key)
            if not apply:
                continue
            workflow.save_assessment(db, row, assessment, routed, manual=True)
            updated = get_case(db, key)
            draft_revision = save_draft(db, updated, reply, actor=AI_REVIEW_ACTOR)
            touch(db, key, draft_revision=draft_revision, status="awaiting_review", handoff_ready=0, failure_code=None)
            audit(db, key, "ai_review_prepared", {
                "route_revision": updated["route_revision"], "draft_revision": draft_revision,
                "assessment": assessment, "sensitivity": sensitivity, "basis": detail["case_specific_basis"],
                "source": "saved AI review and synthetic complaint",
            }, AI_REVIEW_ACTOR)
    print(json.dumps({"applied": apply, "count": len(staged), "cases": staged}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Stage validated changes in the existing QA queue.")
    stage(parser.parse_args().apply)
