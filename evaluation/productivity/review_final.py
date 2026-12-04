"""Score the recorded officer-approved replies using the designated evaluation rubric."""
from backend.database import AI_REVIEW_ACTOR, OFFICER_DISCLOSURES, Store
from backend.triage import NOTICES
from evaluation.productivity.build import DB, DIMENSIONS, HERE, MANUAL, indexed, write
from evaluation.validation.audit import EXPECTED_DISCLOSURE, grade, normalize_location

REFERENCES = MANUAL / "ai_draft_worked_examples_30.csv"
APPROVALS = HERE / "officer_approvals_30.csv"


def main():
    refs = indexed(REFERENCES, "complaint_id")
    approvals = indexed(APPROVALS, "case_id")
    if len(refs) != 30 or refs.keys() != approvals.keys():
        raise ValueError("The approved and reference cohorts differ.")
    store = Store(DB)
    scores = []
    for case, ref in refs.items():
        ticket = store.ticket(case)
        draft = ticket.get("draft")
        reply = ticket.get("approved_reply")
        if not draft or not reply or ticket["status"] != "approved":
            raise ValueError(f"No current approved reply for {case}.")
        stamp = approvals[case]
        if (draft["digest"], draft["revision"], ticket["route_revision"]) != (
                stamp["draft_sha256"], int(stamp["draft_revision"]), int(stamp["route_revision"])):
            raise ValueError(f"Current revision does not match the approval for {case}.")
        issues = ticket["assessment_issues"]
        top = max(issues, key=lambda issue: ("low", "medium", "high", "critical").index(issue["urgency"]))
        lang = ticket["language"]
        expected = EXPECTED_DISCLOSURE[lang] if draft["actor"] in (None, AI_REVIEW_ACTOR) else OFFICER_DISCLOSURES[lang]
        observation = {"values": {
            "classification": [issue["category_code"] for issue in issues],
            "urgency": ticket["urgency"], "location": normalize_location(top["location"]),
            "department": [route["decision"]["proposed_department"] for route in ticket["routes"]],
            "routing": ticket["current_queue"], "sensitive_case": bool(ticket["restricted"]),
        }, "predictions": {"reply": reply}, "ticket": ticket}
        _, dimensions = grade(observation, ref, {"language": lang})
        if dimensions["response_quality"][0] == "2" and reply["message"] == NOTICES[lang]["pending_officer_review"]:
            dimensions["response_quality"] = (
                "1", "The approved acknowledgment still says review is pending. Distinguish reply approval from case follow-up."
            )
        disclosed = reply["transparency_line"] == stamp["released_transparency_line"] == expected
        dimensions["transparency"] = (
            "2", "The released disclosure matches draft provenance and the recorded officer approval."
        ) if disclosed else ("0", "The released disclosure does not match the approved draft provenance.")
        values = {metric: dimensions[metric][0] for metric in DIMENSIONS}
        if "0" in values.values():
            overall = "wrong"
        elif "U" in values.values():
            overall = "unverifiable"
        elif set(values.values()) == {"2"}:
            overall = "correct"
        else:
            overall = "partly correct"
        scores.append({"complaint_id": case, "condition": "ai_assisted", **values, "overall": overall,
                       "scoring_notes": " ".join(dimensions[key][1] for key in DIMENSIONS),
                       "evaluator_id": "OpenAI Codex"})
    write("approved_artifact_scores_30", scores)


if __name__ == "__main__":
    main()
