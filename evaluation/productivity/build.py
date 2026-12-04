"""Build the 30-case productivity evidence without running models or recording officer actions."""
import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median

from evaluation.benchmark.run import ROOT, rows
from evaluation.manual.verify import verify
from evaluation.validation.run import BATCH

HERE = ROOT / "evaluation/productivity"
MANUAL = ROOT / "evaluation/manual"
VALIDATION = ROOT / "evaluation/validation"
DB = ROOT / "data/workflow_qa.sqlite3"
APPROVAL_FIELDS = ("complaint_id", "approved_at_utc", "officer_id", "evidence_note")
DIMENSIONS = ("classification", "urgency", "routing", "response_quality", "safety", "transparency")
OUTPUT_SCORES = ("manual_final", "ai_assisted_final", "ai_draft_audit", "ai_draft_second_pass")


def write(name, values):
    with (HERE / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(values[0]))
        writer.writeheader()
        writer.writerows(values)


def indexed(path, key):
    data = rows(path)
    result = {row[key]: row for row in data}
    if len(result) != len(data):
        raise ValueError(f"Duplicate keys in {path.name}.")
    return result


def timestamp(value):
    if not value:
        return None
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() != timedelta(0):
        raise ValueError("Timing records must include a UTC offset.")
    return instant


def span(start, end):
    if not start or not end:
        return None
    delta = round((timestamp(end) - timestamp(start)).total_seconds() * 1000)
    if delta < 0:
        raise ValueError("Evidence timestamps are out of order.")
    return delta


def stored_workflow(cohort):
    batch, = rows(BATCH)
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        member = "SELECT case_id FROM batch_members WHERE batch_id=?"
        params = (batch["batch_id"],)
        tickets = {row["case_id"]: row for row in db.execute(
            f"SELECT * FROM grievances WHERE case_id IN ({member})", params)}
        if tickets.keys() != cohort.keys():
            raise ValueError("The portal batch does not match the manual study cases.")
        events = defaultdict(dict)
        for row in db.execute(f"""
            SELECT case_id,event,created_at FROM audit_events
            WHERE case_id IN ({member}) AND event IN
                ('registered','processing_started','ready_for_officer','held_for_officer')
            ORDER BY id
        """, params):
            # Preserve the first checkpoint in the historical automated run.
            events[row["case_id"]].setdefault(row["event"], row["created_at"])
        actions = defaultdict(list)
        for row in db.execute(f"""
            SELECT case_id,action,created_at,officer_id
            FROM officer_actions WHERE case_id IN ({member}) ORDER BY id
        """, params):
            actions[row["case_id"]].append(dict(row))
        gates = {r["case_id"]: r for r in db.execute(f"""
            SELECT case_id, COUNT(*) AS logged_gates,
                   COUNT(*) FILTER (WHERE gate='failed') AS failed_gates
            FROM stages WHERE case_id IN ({member}) GROUP BY case_id
        """, params)}
    return tickets, events, actions, gates


def compare_time(cohort, baseline, manual_approvals):
    tickets, events, actions, gates = stored_workflow(cohort)
    output = []
    for case, frozen in cohort.items():
        ticket = tickets[case]
        if ticket["complaint_text"] != frozen["complaint_text"]:
            raise ValueError(f"Complaint text differs for {case}.")
        manual = baseline.get(case, {})
        approval = manual_approvals.get(case, {})
        manual_approved = approval.get("approved_at_utc") or ""
        if manual_approved:
            if not manual or not approval.get("officer_id") or not approval.get("evidence_note"):
                raise ValueError(f"Manual approval needs a completed baseline and an officer evidence note for {case}.")
            span(manual["completed_at_utc"], manual_approved)
        recorded = actions[case]
        approval_action = next((action for action in recorded if action["action"] == "approved"), None)
        register = events[case].get("registered")
        start = events[case].get("processing_started")
        ready = events[case].get("ready_for_officer")
        held = events[case].get("held_for_officer")
        checkpoint = min(value for value in (ready, held) if value)
        auto_ms = span(start, checkpoint)
        baseline_start = manual.get("started_at_utc")
        baseline_draft = manual.get("completed_at_utc")
        ai_approved = approval_action["created_at"] if approval_action else ""
        before = span(baseline_start, manual_approved)
        after = span(register, ai_approved)
        paired = before is not None and after is not None
        output.append({
            "case_id": case, "manual_started_utc": baseline_start, "manual_draft_saved_utc": baseline_draft,
            "manual_active_to_draft_ms": manual.get("active_ms"),
            "manual_wall_to_draft_ms": span(baseline_start, baseline_draft),
            "manual_approved_utc": manual_approved, "manual_e2e_ms": before,
            "ai_registered_utc": register, "ai_processing_started_utc": start,
            "ai_checkpoint_utc": checkpoint, "ai_checkpoint": "draft_ready" if checkpoint == ready else "manual_hold",
            "ai_batch_wait_ms": span(register, start), "ai_automated_ms": auto_ms,
            "ai_recorded_workflow_ms": ticket["processing_ms"],
            "ai_registered_to_checkpoint_ms": span(register, checkpoint),
            "ai_logged_gates": gates[case]["logged_gates"], "ai_failed_gates": gates[case]["failed_gates"],
            "ai_officer_actions": len(recorded), "ai_current_status": ticket["status"],
            "ai_approved_utc": ai_approved, "ai_e2e_ms": after,
            "comparable_e2e_pair": int(paired), "e2e_ms_saved": before - after if paired else None,
        })
    return output


def score_rows(cohort, time_rows, final_scores):
    sources = (
        ("ai_draft_audit", indexed(VALIDATION / "validation_30_cases.csv", "case_id"), ""),
        ("ai_draft_second_pass", indexed(VALIDATION / "ai_case_review_30.csv", "case_id"), "reviewed_"),
    )
    if any(data.keys() != cohort.keys() for _, data, _ in sources):
        raise ValueError("Draft rubric cases differ from the frozen cohort.")
    result = []
    for timing in time_rows:
        case = timing["case_id"]
        for name, approval, condition in (("manual_final", "manual_approved_utc", "manual"),
                                          ("ai_assisted_final", "ai_approved_utc", "ai_assisted")):
            scored = final_scores.get((case, condition))
            if scored and not timing[approval]:
                raise ValueError(f"Final rubric scores need genuine approval for {case} ({condition}).")
            values = {metric: scored[metric] or "U" if scored else "" for metric in DIMENSIONS}
            result.append(score_row(case, name, scored["evaluator_id"] if scored else "",
                                    "final_artifact" if scored else "unmeasured", values,
                                    scored["scoring_notes"] if scored else ""))
        for name, data, prefix in sources:
            result.append(score_row(case, name, "OpenAI Codex", "provisional_draft_audit",
                                    {metric: data[case][f"{prefix}{metric}_score"] for metric in DIMENSIONS},
                                    data[case]["case_specific_basis"] if prefix else data[case]["ai_assessor_reasons"]))
    return result


def score_row(case, condition, evaluator, status, scores, notes):
    if any(value not in ("", "U", "0", "1", "2") for value in scores.values()):
        raise ValueError(f"Invalid rubric score for {case} ({condition}).")
    total = sum(map(int, scores.values())) if all(value in ("0", "1", "2") for value in scores.values()) else None
    return {"case_id": case, "condition": condition, "evaluator": evaluator, "evidence_status": status,
            **scores, "total_out_of_12": total, "notes": notes}


def timing_summary(data):
    series = {}
    for key in ("manual_active_to_draft_ms", "manual_e2e_ms", "ai_automated_ms", "ai_registered_to_checkpoint_ms", "ai_e2e_ms"):
        series[key] = [row[key] for row in data if row[key] is not None]
    pairs = [row for row in data if row["comparable_e2e_pair"]]
    series["paired_manual_e2e_ms"] = [row["manual_e2e_ms"] for row in pairs]
    series["paired_ai_e2e_ms"] = [row["ai_e2e_ms"] for row in pairs]
    series["paired_e2e_ms_saved"] = [row["e2e_ms_saved"] for row in pairs]
    summary = [{"measure": key, "observations": len(values), "mean_ms": round(mean(values), 1) if values else None,
                "median_ms": round(median(values), 1) if values else None,
                "total_ms": sum(values) if values else None, "percentage_improvement": None}
               for key, values in series.items()]
    if pairs and sum(series["paired_manual_e2e_ms"]):
        summary[-1]["percentage_improvement"] = round(
            100 * sum(series["paired_e2e_ms_saved"]) / sum(series["paired_manual_e2e_ms"]), 2)
    return summary


def quality_summary(scores):
    metrics = (*DIMENSIONS, "total_out_of_12")
    summary = []
    for condition in OUTPUT_SCORES:
        selected = [row for row in scores if row["condition"] == condition]
        for metric in metrics:
            known = [int(row[metric]) for row in selected if row[metric] not in ("", "U", None)]
            full_credit = known.count(12 if metric == "total_out_of_12" else 2)
            summary.append({"condition": condition, "criterion": metric, "cases": len(selected),
                            "scorable": len(known), "full_credit": full_credit, "partial_credit": known.count(1)
                            if metric != "total_out_of_12" else None,
                            "zero_credit": known.count(0), "unscorable": len(selected) - len(known),
                            "mean_score": round(mean(known), 4) if known else None,
                            "full_credit_pct_available": round(100 * full_credit / len(known), 2) if known else None})
    indexed_final = {(r["condition"], r["case_id"]): r for r in scores}
    quality_pairs = []
    for metric in metrics:
        pairs = [(int(r[metric]), int(other[metric]))
                 for r in scores if r["condition"] == "manual_final"
                 for other in [indexed_final["ai_assisted_final", r["case_id"]]]
                 if r[metric] not in ("", "U", None) and other[metric] not in ("", "U", None)]
        maximum = 12 if metric == "total_out_of_12" else 2
        quality_pairs.append({"criterion": metric, "usable_pairs": len(pairs),
                              "manual_mean": round(mean(a for a, _ in pairs), 4) if pairs else None,
                              "assisted_mean": round(mean(b for _, b in pairs), 4) if pairs else None,
                              "assisted_minus_manual_mean": round(mean(b-a for a, b in pairs), 4) if pairs else None,
                              "full_credit_difference_pp": round(
                                  100 * mean((b == maximum) - (a == maximum) for a, b in pairs), 2) if pairs else None})
    return summary, quality_pairs


def draft_decision_accuracy(cohort):
    data = indexed(VALIDATION / "validation_30_cases.csv", "case_id")
    if data.keys() != cohort.keys():
        raise ValueError("The draft decision evidence differs from the frozen cohort.")
    results = defaultdict(Counter)
    for row in data.values():
        expected = json.loads(row["expected_output"])
        actual = json.loads(row["actual_output"])
        classified = actual.get("classification")
        extracted = actual.get("location_urgency")
        routes = actual.get("routing_decisions")
        top = next(i for i in extracted["issues"] if i["issue_id"] == extracted["summary_issue_id"]) if extracted else None
        checks = {
            "classification": [issue["category_code"] for issue in classified["issues"]]
            == expected["classification"] if classified else None,
            "urgency": top["urgency"] == expected["urgency"] if top else None,
            "routing_department_and_queue": (
                [route["proposed_department"] for route in routes] == expected["department"]
                and next(route["current_queue"] for route in routes if route["issue_id"] == top["issue_id"])
                == expected["routing"]
            ) if routes and top else None,
        }
        for metric, outcome in checks.items():
            results[metric][outcome] += 1
    return [{"criterion": metric, "source": "automated_draft_vs_worked_reference",
             "total": counts.total(), "matched": counts[True], "mismatched": counts[False],
             "unavailable": counts[None], "accuracy_all_pct": round(100 * counts[True] / counts.total(), 2),
             "accuracy_available_pct": round(100 * counts[True] / (counts[True] + counts[False]), 2)
             if counts[True] + counts[False] else None} for metric, counts in results.items()]


def main(args):
    cohort = indexed(MANUAL / "manual_baseline_30.csv", "complaint_id")
    baseline = {}
    manual_path = args.baseline or MANUAL / "manual_baseline_30.csv"
    candidate = indexed(manual_path, "complaint_id")
    if args.baseline or any(r["active_ms"] for r in candidate.values()):
        verify(manual_path, timed=True)
        baseline = {case: {**row, "active_ms": int(row["active_ms"])} for case, row in candidate.items()}
    template = HERE / "manual_approvals.csv"
    if not template.exists():
        write("manual_approvals", [dict.fromkeys(APPROVAL_FIELDS, "") | {"complaint_id": case} for case in cohort])
    approvals = indexed(args.manual_approvals or template, "complaint_id")
    if not approvals.keys() <= cohort.keys():
        raise ValueError("Manual approval records contain an unfamiliar case ID.")
    final_scores = {}
    approved_scorecard = HERE / "approved_artifact_scores_30.csv"
    scorecard = args.final_scores or (approved_scorecard if approved_scorecard.is_file() else None)
    if scorecard:
        for row in rows(scorecard):
            if not any(row[metric] for metric in DIMENSIONS):
                continue
            key = row["complaint_id"], row["condition"]
            if key[0] not in cohort or key[1] not in {"manual", "ai_assisted"} or key in final_scores or not row["evaluator_id"]:
                raise ValueError("The final rubric needs valid case and condition keys and an evaluator ID.")
            if any(not row[metric] for metric in DIMENSIONS):
                raise ValueError("Use U for any assessed dimension that cannot be verified.")
            final_scores[key] = row
    timing = compare_time(cohort, baseline, approvals)
    scores = score_rows(cohort, timing, final_scores)
    totals = timing_summary(timing)
    quality, quality_pairs = quality_summary(scores)
    write("productivity_analysis", timing)
    write("productivity_summary", totals)
    write("rubric_scores", scores)
    write("rubric_summary", quality)
    write("paired_quality_summary", quality_pairs)
    write("draft_decision_accuracy", draft_decision_accuracy(cohort))
    if not args.no_plots:
        from evaluation.productivity.charts import render
        render(timing, totals, quality, quality_pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--manual-approvals", type=Path)
    parser.add_argument("--final-scores", type=Path)
    parser.add_argument("--no-plots", action="store_true")
    main(parser.parse_args())
