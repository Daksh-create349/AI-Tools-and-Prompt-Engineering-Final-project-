"""Retest and repair unreviewed legacy draft-recovery queues, preserving run evidence."""
from backend.database import Store, audit, current_routes, get_case, touch
from backend.triage import DUTY, TRIAGE, URGENCY
from backend.workflow import proposed_queue
from evaluation.validation.audit import ROOT, BASE_REFERENCE, indexed, main_observations, write


def main():
    refs = indexed(BASE_REFERENCE)
    historical = main_observations(refs)
    actual_store = Store(ROOT / "data/workflow_qa.sqlite3")
    records = []
    with actual_store.session(write=True) as db:
        for key, case in historical.items():
            if case["ticket"]["status"] != "awaiting_review" or case["values"]["routing"] != TRIAGE:
                continue
            if not case["routes"] or any(route["current_queue"] == TRIAGE for route in case["routes"]):
                continue
            if not db.execute("SELECT 1 FROM audit_events WHERE case_id=? AND event='draft_reprocessing_started'",
                              (key,)).fetchone():
                continue
            ticket = get_case(db, key)
            routes = current_routes(db, ticket)
            primary = max(routes, key=lambda route: URGENCY.index(route["input"]["urgency"]))
            restored = DUTY if ticket["priority_alert"] else proposed_queue(
                [route["decision"] for route in routes], primary["issue_id"])
            acts = db.execute("SELECT 1 FROM officer_actions WHERE case_id=?", (key,)).fetchone()
            if ticket["status"] == "awaiting_review" and not acts and ticket["current_queue"] == TRIAGE:
                touch(db, key, current_queue=restored)
                audit(db, key, "legacy_recovered_queue_restored", {
                    "previous_queue": TRIAGE, "restored_queue": restored, "route_revision": ticket["route_revision"],
                })
                outcome = "restored and read back"
            elif ticket["current_queue"] == restored:
                outcome = "already restored"
            else:
                outcome = "left for officer because live case changed"
            current = get_case(db, key)
            records.append({"case_id": key, "historical_active_queue": TRIAGE,
                            "expected_saved_route_queue": restored, "verified_live_queue": current["current_queue"],
                            "live_status": current["status"], "result": outcome,
                            "officer_decision_recorded_by_repair": "no"})
    if records:
        write("queue_retest.csv", records)
    print(f"Retested {len(records)} legacy recovered queues.")


if __name__ == "__main__":
    main()
