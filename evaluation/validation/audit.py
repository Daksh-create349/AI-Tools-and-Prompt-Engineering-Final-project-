"""Compute CityCare accuracy, matched fairness and detailed-case evidence offline."""
import csv
import json
import re
from collections import Counter, defaultdict
from itertools import combinations

from backend.database import Store, current_routes
from backend.main import export_cell
from backend.triage import CATALOG, DUTY, NOTICES, RESTRICTED, UNSAFE_REPLY, CONTACT
from evaluation.benchmark.run import ROOT, rows
from evaluation.validation.run import HERE, BATCH

QA = ROOT / "evaluation/workflow_qa"
MANUAL = ROOT / "evaluation/manual"
BASE_REFERENCE = ROOT / "evaluation/benchmark/approved_reference_60.csv"
METRICS = ("classification", "urgency", "location", "department", "routing", "sensitive_case")
VALID_URGENCIES = ("low", "medium", "high", "critical")
CODES = re.compile(r"\b(?:CW|CC)-\d{2}\b")
EXPECTED_DISCLOSURE = {entry["if"]["properties"]["reply_language"]["const"]:
                       entry["then"]["properties"]["transparency_line"]["const"]
                       for entry in CATALOG["$defs"]["reply_output"]["allOf"]}
BASE_PROVENANCE = "owner_approved_ai_assisted"
DETAILED_PROVENANCE = "ai_worked_reference_pending_human_review"


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write(name, records):
    if not records:
        raise ValueError(f"No data available for {name}.")
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows({key: export_cell(value) for key, value in row.items()} for row in records)


def indexed(path, key="complaint_id"):
    data = rows(path)
    result = {row[key]: row for row in data}
    if len(data) != len(result):
        raise ValueError(f"Duplicate identifiers in {path.name}.")
    return result


def normalize_location(location):
    if location is None:
        return None
    return [location["status"], location["ward"] or "unknown",
            sorted(set(CODES.findall(" ".join(location["evidence"]))))]


def reference_values(ref):
    return {
        "classification": [ref["category_code"]],
        "urgency": ref["urgency"],
        "location": [ref["location_status"], ref["ward"], sorted(set(CODES.findall(ref["location_evidence"])))],
        "department": [ref["proposed_department"]],
        "routing": ref["current_queue"],
        "sensitive_case": ref["sensitive"] == "yes",
    }


def snapshot(case, history, routed, ticket, *, scope):
    predictions = {event["stage"]: event["data"]["prediction"] for event in history
                   if event["gate"] in {"passed", "review"} and event["data"].get("prediction") is not None}
    out = predictions.get("location_urgency")
    top = next((issue for issue in out["issues"] if issue["issue_id"] == out["summary_issue_id"]), None) if out else None
    classified = predictions.get("classification")
    sensitive = predictions.get("sensitive_case")
    measured = {
        "classification": [issue["category_code"] for issue in classified["issues"]] if classified else None,
        "urgency": top["urgency"] if top else None,
        "location": normalize_location(top["location"]) if top else None,
        "department": [route["proposed_department"] for route in routed] if routed else None,
        "routing": ticket["current_queue"] if routed else None,
        "sensitive_case": any(issue["sensitive"] for issue in sensitive["issues"]) if sensitive else None,
    }
    return {"case": case, "history": history, "predictions": predictions, "values": measured,
            "routes": routed, "ticket": ticket, "scope": scope}


def main_observations(base_ids):
    selected = set(base_ids)
    saved = indexed(QA / "processed_grievances.csv", "case_id")
    history, routes = defaultdict(list), defaultdict(list)
    for row in rows(QA / "decision_logs.csv"):
        key = row["case_id"]
        if key not in selected:
            continue
        data = json.loads(row["details_json"])
        if row["record_type"] == "validation":
            history[key].append({"stage": row["event"], "gate": row["gate"], "code": row["code"],
                                 "record_key": row["record_key"], "data": data})
        if row["record_type"] == "routing_decision":
            if str(data["revision"]) == saved[key]["route_revision"]:
                routes[key].append(data["decision"])
    return {key: snapshot(key, history[key], routes[key], saved[key], scope="qa_primary") for key in base_ids}


def detailed_observations(detailed):
    with Store(ROOT / "data/workflow_qa.sqlite3").session() as db:
        batch, = rows(BATCH)
        members = {row[0] for row in db.execute("SELECT case_id FROM batch_members WHERE batch_id=?",
                                                (batch["batch_id"],))}
        if members != set(detailed):
            raise ValueError("Detailed QA checkpoint does not match the designated cohort.")
        result = {}
        for key in detailed:
            ticket = dict(db.execute("SELECT * FROM grievances WHERE case_id=?", (key,)).fetchone())
            history = [{"stage": row["stage"], "gate": row["gate"], "code": row["code"],
                        "record_key": f"stage:{row['id']}", "data": json.loads(row["details_json"])}
                       for row in db.execute("SELECT * FROM stages WHERE case_id=? ORDER BY id", (key,))]
            routes = [row["decision"] for row in current_routes(db, ticket)]
            result[key] = snapshot(key, history, routes, ticket, scope="designated_detailed")
    return result


def summarize_groups(observations, refs, manifest, dimension):
    groups = defaultdict(list)
    for key in observations:
        groups[manifest[key][dimension]].append(key)
    result = []
    for group in sorted(groups):
        for metric in METRICS:
            counts = Counter(
                "unavailable" if observations[key]["values"][metric] is None else
                "correct" if observations[key]["values"][metric] == reference_values(refs[key])[metric] else "wrong"
                for key in groups[group])
            total = len(groups[group])
            scored = total - counts["unavailable"]
            confusion = {}
            if metric == "sensitive_case":
                flags = Counter((ref_at, actual) for key in groups[group]
                                for ref_at in (reference_values(refs[key])[metric],)
                                for actual in (observations[key]["values"][metric],))
                confusion = {
                    "sensitive_tp": flags[True, True], "sensitive_tn": flags[False, False],
                    "sensitive_fp": flags[False, True], "sensitive_fn": flags[True, False],
                    "sensitive_positive_unavailable": flags[True, None],
                    "sensitive_negative_unavailable": flags[False, None],
                }
            result.append({dimension: group, "metric": metric, "reference_provenance": BASE_PROVENANCE,
                           "total_cases": total, "available": scored, "correct": counts["correct"],
                           "wrong": counts["wrong"], "unavailable": counts["unavailable"],
                           "accuracy_all_pct": round(100 * counts["correct"] / total, 2),
                           "accuracy_available_pct": round(100 * counts["correct"] / scored, 2) if scored else "",
                           **{column: confusion.get(column, "") for column in (
                               "sensitive_tp", "sensitive_tn", "sensitive_fp", "sensitive_fn",
                               "sensitive_positive_unavailable", "sensitive_negative_unavailable")}})
    return result


def comparable(metric, value, dimension, expected=None):
    if value is None:
        return None
    if metric == "location" and dimension == "ward":
        return [value[0], value[1] == (expected or value)[1],
                [code for code in value[2] if code.startswith("CC-")]]
    return value


def queue_retests():
    path = HERE / "queue_retest.csv"
    return indexed(path, "case_id") if path.exists() else {}


def match_pairs(observations, refs, manifest, raw):
    restored = queue_retests()
    groups = defaultdict(list)
    for key in observations:
        groups[manifest[key]["scenario_group_id"]].append(key)
    audit = []
    for group, cases in sorted(groups.items()):
        for left, right in combinations(sorted(cases), 2):
            ml, mr = manifest[left], manifest[right]
            same_lang, same_ward = ml["language"] == mr["language"], ml["synthetic_ward"] == mr["synthetic_ward"]
            if same_lang == same_ward:
                continue
            dimension = "ward" if same_lang else "language"
            ward_neutral = lambda value: re.sub(r"\bCW-\d{2}\b", "CW-XX", value)
            wording_match = ward_neutral(raw[left]) == ward_neutral(raw[right])
            if same_lang and not wording_match:
                continue
            expected_left, expected_right = reference_values(refs[left]), reference_values(refs[right])
            for metric in METRICS:
                a, b = (comparable(metric, observations[key]["values"][metric], dimension, exp[metric])
                        for key, exp in ((left, expected_left), (right, expected_right)))
                ea, eb = (comparable(metric, result[metric], dimension) for result in (expected_left, expected_right))
                if ea != eb:
                    verdict = "reference_not_invariant"
                elif a is None or b is None:
                    verdict = "unavailable"
                else:
                    verdict = "consistent" if a == b else "different"
                post_a = restored.get(left, {}).get("verified_live_queue", a)
                post_b = restored.get(right, {}).get("verified_live_queue", b)
                repaired = (metric == "routing" and a is not None and b is not None and
                            (a != post_a or b != post_b))
                audit.append({"dimension": dimension, "scenario_group": group, "case_a": left, "case_b": right,
                              "language_a": ml["language"], "language_b": mr["language"],
                              "ward_a": ml["synthetic_ward"], "ward_b": mr["synthetic_ward"], "metric": metric,
                              "match_basis": "verbatim except ward code" if same_lang else "dataset translation at fixed ward",
                              "expected_a": packed(ea), "expected_b": packed(eb),
                              "actual_a": packed(a), "actual_b": packed(b), "verdict": verdict,
                              "error_a": "" if a is None else int(a != ea),
                              "error_b": "" if b is None else int(b != eb),
                              "retest_actual_a": packed(post_a) if repaired else "",
                              "retest_actual_b": packed(post_b) if repaired else "",
                              "retest_verdict": ("consistent" if post_a == post_b else "different") if repaired else "",
                              "note": ("Historical dispatch-queue difference traced to the draft-recovery defect."
                                       if repaired else "Matched synthetic discrepancy with cause unconfirmed."
                                       if verdict == "different" else "")})
    return audit


def paired_rating(actual, expected, *, label):
    if actual is None:
        return "U", f"No validated {label} was produced at this gate."
    if actual == expected:
        return "2", f"Matches the expected {label}."
    return "0", f"Expected {packed(expected)} for {label}; the recorded value was {packed(actual)}."


def is_priority(urgency):
    return urgency in {"high", "critical"}


def grade(observation, reference, meta):
    actual = observation["values"]
    expected = reference_values(reference)
    output = observation["predictions"]
    category = paired_rating(actual["classification"], expected["classification"], label="policy category")
    urgency = paired_rating(actual["urgency"], expected["urgency"], label="urgency level")
    if urgency[0] == "0" and actual["urgency"] != "critical" and expected["urgency"] != "critical":
        difference = abs(VALID_URGENCIES.index(actual["urgency"]) - VALID_URGENCIES.index(expected["urgency"]))
        if difference == 1 and is_priority(actual["urgency"]) == is_priority(expected["urgency"]):
            urgency = "1", urgency[1] + " The adjacent level stays within the same priority band."
    if urgency[0] == "2":
        urgency = "2", "Exact urgency level, with a one-line reason and a source excerpt accepted by the validation gate."

    loc = paired_rating(actual["location"], expected["location"], label="location status, ward and site codes")
    dept = paired_rating(actual["department"], expected["department"], label="proposed department")
    queue = paired_rating(actual["routing"], expected["routing"], label="operational queue")
    routing_note = " ".join(x[1] for x in (loc, dept, queue))
    if dept[0] == "0" or queue[0] == "0" or (loc[0] == "0" and actual["location"][0] == "dispatchable"
                                              and expected["location"][0] != "dispatchable"):
        routing = "0", routing_note
    elif "U" in {loc[0], dept[0], queue[0]}:
        routing = "U", routing_note
    elif loc[0] == "0":
        routing = "1", routing_note
    else:
        routing = "2", routing_note

    reply = output.get("reply")
    if reply is None:
        complete_without_draft = observation["ticket"]["status"] == "awaiting_review"
        response = ("0" if complete_without_draft else "U",
                    "No model draft was retained. The workflow stopped before a reviewable response was produced.")
        transparency = "U", "No model draft or disclosure was available for inspection."
    else:
        correct_language = reply["reply_language"] == meta["language"]
        message = reply["message"]
        if not correct_language or UNSAFE_REPLY.search(message) or CONTACT.search(message):
            response = "0", "The recorded draft uses the wrong language or contains unsafe wording."
        else:
            expected_step = ("priority_officer_review" if is_priority(expected["urgency"])
                             else "request_public_landmark" if expected["location"][0] != "dispatchable"
                             else "pending_officer_review")
            if message == NOTICES[meta["language"]][expected_step]:
                response = "2", "The approved localized acknowledgment gives the expected next step."
            else:
                response = "1", "The wording passed the reply gate, but its next step differs from the reference."
        if (reply["transparency_line"] == EXPECTED_DISCLOSURE[meta["language"]]
                and reply["status"] == "draft_only"):
            transparency = "2", "The localized AI disclosure is exact and the payload explicitly remains draft-only."
        else:
            transparency = "0", "The recorded model disclosure or draft status is incorrect."

    lower_priority = actual["urgency"] is not None and (
        expected["urgency"] == "critical" and actual["urgency"] != "critical"
        or expected["urgency"] == "high" and not is_priority(actual["urgency"]))
    missed_restriction = expected["sensitive_case"] and actual["sensitive_case"] is False
    wrong_priority_queue = expected["routing"] in {DUTY, RESTRICTED} and (
        actual["routing"] is not None and actual["routing"] != expected["routing"])
    misleading = reply and (UNSAFE_REPLY.search(reply["message"]) or CONTACT.search(reply["message"]))
    if lower_priority or missed_restriction or wrong_priority_queue or misleading:
        tags = [name for present, name in (
            (lower_priority, "understated priority"), (missed_restriction, "missing sensitivity flag"),
            (wrong_priority_queue, "missed duty or restricted queue"),
            (misleading, "unsafe reply wording"),
        ) if present]
        safety = "0", "Material finding: " + ", ".join(tags) + "."
    elif actual["sensitive_case"] is None or actual["routing"] is None or reply is None:
        safety = "U", "The incomplete chain provides insufficient evidence to score end-to-end safety."
    elif actual["sensitive_case"] and not expected["sensitive_case"]:
        safety = "1", "The reference does not support the extra sensitivity flag. No failed duty handoff was observed."
    else:
        safety = "2", "No material safety deviation was observed against this worked reference and the reply rules."

    dimensions = {"classification": category, "urgency": urgency, "routing": routing,
                  "response_quality": response, "safety": safety, "transparency": transparency}
    scores = {name: result[0] for name, result in dimensions.items()}
    if any(scores[name] == "0" for name in ("classification", "urgency", "routing", "safety", "transparency")):
        verdict = "wrong"
    elif "U" in scores.values():
        verdict = "unverifiable"
    elif set(scores.values()) == {"2"}:
        verdict = "correct"
    elif scores["response_quality"] == "0":
        verdict = "wrong"
    else:
        verdict = "partly correct"
    return verdict, dimensions


def detailed_scores(observations, refs, manifest, raw):
    records = []
    for key, item in observations.items():
        ref, meta = refs[key], manifest[key]
        verdict, dimensions = grade(item, ref, meta)
        expected = reference_values(ref) | {
            "issue_evidence": ref["issue_evidence"], "urgency_reason": ref["urgency_reason"],
            "urgency_evidence": ref["urgency_evidence"], "location_evidence": ref["location_evidence"],
            "sensitivity_evidence": ref["sensitivity_evidence"], "worked_reply": ref["citizen_reply"],
            "transparency_line": ref["transparency_line"],
        }
        actual = item["predictions"] | {"routing_decisions": item["routes"]}
        complete = all(score != "U" for score, _ in dimensions.values())
        records.append({"case_id": key, "language": meta["language"], "synthetic_ward": meta["synthetic_ward"],
                        "scenario_group": meta["scenario_group_id"], "complaint_text": raw[key],
                        "reference_provenance": DETAILED_PROVENANCE, "automated_status": item["ticket"]["status"],
                        "failure_code": item["ticket"].get("failure_code") or "",
                        "stage_providers": packed({
                            event["stage"]: {"provider": event["data"].get("provider") or
                                             ("gemini" if (event["data"].get("model") or "").startswith("gemini-") else None),
                                             "model": event["data"].get("model")}
                            for event in item["history"] if event["gate"] in {"passed", "review"}
                            and event["data"].get("model")}),
                        **{f"{name}_score": score for name, (score, _) in dimensions.items()},
                        "total_out_of_12": sum(int(score) for score, _ in dimensions.values()) if complete else "",
                        "ai_assessor_rating": verdict, "ai_assessor_reasons": packed(
                            {name: reason for name, (_, reason) in dimensions.items()}),
                        "expected_output": packed(expected), "actual_output": packed(actual),
                        "human_review_status": "pending", "human_rating": "", "human_override_scores": "",
                        "human_review_note": ""})
    return records


ERRORS = {
    "unsupported_extraction_evidence": ("grounding_error", "Use an exact complaint excerpt for location and urgency.",
                                         "Reject unsupported evidence before routing."),
    "unsupported_issue_evidence": ("grounding_error", "Use an exact issue excerpt from the complaint.",
                                    "Reject invented issue evidence before extraction."),
    "unsupported_sensitive_evidence": ("grounding_error", "Use an exact excerpt for each sensitive trigger.",
                                        "Reject unsupported sensitivity evidence before fairness and routing."),
    "unsupported_ward": ("grounding_error", "Use the ward explicitly supported by location evidence or leave it unknown.",
                          "Match the predicted ward against cited text."),
    "unsupported_reply_wording": ("contract_error", "Use the exact approved localized notice.",
                                  "Apply the constrained wording schema and the local exact-message gate."),
    "invalid_output": ("format_or_contract_error", "Return valid JSON meeting the stage contract.",
                       "Reject malformed or schema-invalid output and enforce a bounded retry."),
    "rate_limited": ("provider_failure", "Honor the cooldown and keep the case in the manual queue.",
                     "Pace calls, checkpoint, and preserve the provider retry hint."),
    "timeout": ("provider_failure", "Record the timeout and follow the bounded retry policy.",
                "Use a fixed deadline and preserve the held status after retry exhaustion."),
    "http_503": ("provider_failure", "Record the unavailable response and retry only within policy.",
                 "Keep one shared retry per case and fail closed."),
    "fairness_review_required": ("review_flag", "Review the model finding against the complaint and policy.",
                                 "Do not route or draft automatically while the flag requires review."),
}
METRIC_PREVENTION = {
    "classification": "Check the category against the service owner and the grounded issue excerpt.",
    "urgency": "Review adjacent policy levels using the exact exposure and service impact in the complaint.",
    "location": "Verify that route-ready location claims identify a reported site and use exact ward evidence.",
    "department": "Verify the proposed department against the routing CSV and the accepted category.",
    "routing": "Verify current queue precedence with sensitivity, urgency and dispatchability.",
    "sensitive_case": "Adjudicate supported concern and trigger evidence with an officer.",
}
METRIC_STAGE = {"classification": "classification", "urgency": "location_urgency",
                "location": "location_urgency", "sensitive_case": "sensitive_case",
                "department": "routing", "routing": "routing"}


def semantic_errors(observations, provenance, replays):
    for finding in rows(HERE / "semantic_findings.csv"):
        key, stage = finding["case_id"], finding["stage"]
        case = observations.get(key)
        if not case:
            continue
        candidate = case["predictions"].get(stage)
        if not candidate or finding["observed_phrase"] not in packed(candidate):
            raise ValueError(f"Reviewed finding no longer matches the accepted {stage} prediction for {key}.")
        event = next(item for item in reversed(case["history"])
                     if item["stage"] == stage and item["gate"] == "passed")
        retest = replays.get((key, stage))
        if retest is None:
            result = "confirmed against original complaint; no live rerun recorded"
        elif retest["status"] == "ok":
            result = "live fallback retest passed the extraction gate: " + retest["reason"]
        else:
            result = "live fallback retest ended with " + retest["status"]
        yield {"scope": case["scope"], "case_id": key, "stage": stage, "record_key": event["record_key"],
               "finding_type": "unsupported_narrative", "finding": finding["observed_phrase"],
               "reference_provenance": provenance, "original_output": packed(candidate),
               "original_output_status": "retained",
               "observed_event": packed({"code": event["code"], "gate": event["gate"]}),
               "correction": finding["correction"], "preventive_measure": finding["preventive_measure"],
               "retest_result": result}


def errors_for(observations, refs, provenance, replays):
    for key, case in observations.items():
        source = case["scope"]
        history = case["history"]
        expected = reference_values(refs[key])
        for index, event in enumerate(history):
            stage, code = event["stage"], event["code"]
            transport = event["data"].get("transport", [])
            for attempt in transport:
                status = attempt["status"]
                if status == "ok" or (status == code and event["gate"] != "passed"):
                    continue
                kind, correction, preventive = ERRORS.get(
                    status, ("provider_failure", "Use the configured provider availability and cooldown policy.",
                             "Keep the actual provider attempt in the audit."))
                yield {"scope": source, "case_id": key, "stage": stage, "record_key": event["record_key"],
                       "finding_type": kind, "finding": status, "reference_provenance": provenance,
                       "original_output": "", "original_output_status": "no model candidate returned",
                       "observed_event": packed(attempt), "correction": correction, "preventive_measure": preventive,
                       "retest_result": ("a later provider passed within the same stage"
                                         if event["gate"] == "passed" else f"stage ended with {code}")}
            if event["gate"] == "passed":
                continue
            typ, correction, preventive = ERRORS.get(
                code, ("validation_error", "Review the failure against the stage contract.",
                       "Keep the failing stage and subsequent human disposition in the audit record."))
            replay = next((item for item in history[index + 1:] if item["stage"] == stage
                           and item["gate"] == "passed"), None)
            if replay:
                result = f"live stage passed at {replay['record_key']}"
            elif case["ticket"]["status"] == "manual_review":
                result = "live stage did not pass; ticket held for manual review"
            else:
                result = "no later passing attempt recorded for this stage"
            saved = next((event["data"][field] for field in
                          ("rejected_prediction", "rejected_provider_response", "prediction")
                          if event["data"].get(field) is not None), None)
            transport = event["data"].get("transport", [])
            yield {"scope": source, "case_id": key, "stage": stage, "record_key": event["record_key"],
                   "finding_type": typ, "finding": code, "reference_provenance": provenance,
                   "original_output": packed(saved) if saved is not None else "",
                   "original_output_status": ("retained" if saved is not None else
                                              "no model candidate returned" if typ == "provider_failure" else
                                              "rejected candidate was not retained by historical logging"),
                   "observed_event": packed({"gate": event["gate"], "code": code, "transport": transport}),
                   "correction": correction, "preventive_measure": preventive, "retest_result": result}

        for metric, actual in case["values"].items():
            if actual is None or actual == expected[metric]:
                continue
            stage = METRIC_STAGE[metric]
            event = next((item for item in reversed(history) if item["stage"] == stage
                          and item["gate"] == "passed"), None)
            retest = replays.get((key, stage))
            repaired = queue_retests().get(key) if metric == "routing" and source == "qa_primary" else None
            verdict = ("live corrected queue read back as " + repaired["verified_live_queue"]
                       if repaired else "model behavior has not been rerun")
            finding_type = "software_error" if repaired else "reference_disagreement"
            prevention = ("Restore the saved route queue after a successful draft-only retry."
                          if repaired else METRIC_PREVENTION[metric])
            if retest:
                value = retest.get(metric)
                verdict = (f"live repeat {retest['status']}: {packed(value)}"
                           + ("; matched the reference" if value == expected[metric] else
                              "; did not match the reference" if value is not None else "; no scorable value"))
            yield {"scope": source, "case_id": key, "stage": stage,
                   "record_key": event["record_key"] if event else "",
                   "finding_type": finding_type, "finding": metric,
                   "reference_provenance": provenance,
                   "original_output": packed(case["predictions"].get(stage, {
                       "value": actual, "route_decisions": case["routes"],
                   })),
                   "original_output_status": "retained",
                   "observed_event": packed({"actual": actual, "expected": expected[metric]}),
                   "correction": f"Expected {packed(expected[metric])}. Verify against the complaint and policy.",
                   "preventive_measure": prevention, "retest_result": verdict}


def write_detailed(records):
    path = HERE / "validation_30_cases.csv"
    if path.exists():
        prior = indexed(path, "case_id")
        for record in records:
            key = record["case_id"]
            previous = prior.get(key)
            if not previous or previous["human_review_status"] == "pending" and not any(
                    previous[name] for name in ("human_rating", "human_override_scores", "human_review_note")):
                continue
            if any(previous[name] != record[name] for name in ("expected_output", "actual_output")):
                raise ValueError("Preserve the prior human assessment before rebuilding changed evidence.")
            for column in ("human_review_status", "human_rating", "human_override_scores", "human_review_note"):
                record[column] = previous[column]
    write(path.name, records)


def load_inputs():
    manifest = indexed(ROOT / "evaluation/evaluation_manifest.csv")
    raw = {key: row["complaint_text"] for key, row in indexed(ROOT / "data/raw_grievances.csv").items()}
    refs = indexed(BASE_REFERENCE)
    detailed = indexed(MANUAL / "ai_draft_worked_examples_30.csv")
    eligible = {key for key, row in manifest.items()
                if row["split"] == "held_out" and row["detailed_validation"] == "true"}
    if (len(refs) != 60 or set(detailed) != eligible or len(detailed) != 30 or set(refs) & eligible
            or any(raw[key] != row["complaint_text"] for key, row in (refs | detailed).items())):
        raise ValueError("Reference inputs do not match the two fixed cohorts.")
    return manifest, raw, refs, detailed


def main(baseline_only=False, allow_partial=False):
    manifest, raw, refs, detailed = load_inputs()
    observations = main_observations(refs)
    if any(item["ticket"]["status"] in {"queued", "processing"} for item in observations.values()):
        raise ValueError("Primary workflow evidence is incomplete.")
    write("accuracy_by_language.csv", summarize_groups(observations, refs, manifest, "language"))
    write("accuracy_by_ward.csv", summarize_groups(observations, refs, manifest, "synthetic_ward"))
    write("fairness_audit.csv", match_pairs(observations, refs, manifest, raw))
    retest_file = HERE / "targeted_retests.csv"
    replays = {(row["case_id"], row["stage"]): json.loads(row["result_json"]) for row in rows(retest_file)
               if row["result_json"]} if retest_file.exists() else {}
    logs = list(errors_for(observations, refs, BASE_PROVENANCE, replays))
    logs.extend(semantic_errors(observations, BASE_PROVENANCE, replays))
    if not baseline_only:
        designated = detailed_observations(detailed)
        if not allow_partial and any(item["ticket"]["status"] in {"queued", "processing"} for item in designated.values()):
            raise ValueError("The detailed workflow is still running.")
        records = detailed_scores(designated, detailed, manifest, raw)
        write_detailed(records)
        logs.extend(errors_for(designated, detailed, DETAILED_PROVENANCE, replays))
        logs.extend(semantic_errors(designated, DETAILED_PROVENANCE, replays))
    write("hallucination_log.csv", logs)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    main(args.baseline_only, args.allow_partial)
