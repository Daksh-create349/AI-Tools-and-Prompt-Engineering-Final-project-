"""Score matched benchmark outputs and estimate the measured main-call workload."""
import json
import re
from collections import defaultdict
from decimal import Decimal
from statistics import mean, median, quantiles

from backend.model_client import MODELS
from backend.triage import RoutingRules
from evaluation.benchmark.run import FREEZE, HERE, MANIFEST, REFERENCE_FREEZE, ROOT, save_csv
from evaluation.model_batch import URGENCY_ORDER, main_grounding
from evaluation.prompt_optimization.run import rows

CODES = re.compile(r"\bC[WC]-\d{2}\b")
REASON = re.compile(r"(?=\S)[^.!?।！？\r\n\u0085\u2028\u2029]+[.!?।！？]")
METRICS = ("category_correct", "urgency_correct", "department_correct", "queue_correct",
           "location_correct", "json_compliant", "grounded")


def score_case(row, label, case, rules):
    output = json.loads(row["validated_output"]) if row["validated_output"] else None
    issue = (next((item for item in output["issues"] if item["issue_id"] == output["summary_issue_id"]), None)
             if output else None)
    grounded = bool(output and main_grounding(output, case))
    result = {"case_id": row["case_id"], "profile": row["profile"], "status": row["status"],
              "attempts": int(row["attempts"]), "final_request_ms": row["final_request_ms"],
              "reference_category": label["category_code"], "reference_urgency": label["urgency"],
              "reference_location_status": label["location_status"], "reference_ward": label["ward"],
              "reference_department": label["proposed_department"], "reference_queue": label["current_queue"],
              "predicted_category": "", "predicted_urgency": "", "predicted_location_status": "",
              "predicted_ward": "", "predicted_department": "", "predicted_queue": "",
              **dict.fromkeys(METRICS, 0), "quality_points": 0,
              "high_or_critical_reference": int(label["urgency"] in {"high", "critical"}),
              "priority_miss": int(label["urgency"] in {"high", "critical"})}
    result["json_compliant"] = int(output is not None)
    result["grounded"] = int(grounded)
    if not issue:
        return result

    complaint = case["complaint_text"]
    location = issue["location"]
    quotes = location["evidence"]
    reported = label["location_evidence"]
    expected_codes = set(CODES.findall(reported))
    exact_location = all(quote.strip() and quote in complaint for quote in quotes)
    correct_site = set(CODES.findall(" ".join(quotes))) == expected_codes
    if location["status"] == "dispatchable" and not any(code.startswith("CC-") for code in expected_codes):
        correct_site = bool(reported) and any(reported in quote or quote in reported for quote in quotes)
    location_correct = (
        exact_location and correct_site and location["status"] == label["location_status"]
        and (location["ward"] or "unknown") == label["ward"]
    )
    issue_quote = issue["issue_evidence"]
    urgency_quote = issue["urgency_evidence"]
    result["quality_points"] = sum((grounded, bool(issue_quote.strip()) and issue_quote in complaint,
                                   location_correct, bool(REASON.fullmatch(issue["urgency_reason"]))
                                   and bool(urgency_quote.strip()) and urgency_quote in complaint))
    result.update({"predicted_category": issue["category_code"], "predicted_urgency": issue["urgency"],
                   "predicted_location_status": location["status"], "predicted_ward": location["ward"] or "unknown"})
    if not grounded:
        return result
    route_input = {key: issue[key] for key in
                   ("issue_id", "category_code", "urgency", "urgency_reason", "urgency_evidence")}
    routed = rules.decide({**route_input, "case_id": case["case_id"], "location_status": location["status"],
                           "sensitive": label["sensitive"] == "yes", "validation_failed": False,
                           "fairness_review_required": False})
    result.update({
        "category_correct": int(issue["category_code"] == label["category_code"]),
        "urgency_correct": int(issue["urgency"] == label["urgency"]),
        "department_correct": int(routed["proposed_department"] == label["proposed_department"]),
        "queue_correct": int(routed["current_queue"] == label["current_queue"]),
        "location_correct": int(location_correct),
        "predicted_department": routed["proposed_department"], "predicted_queue": routed["current_queue"],
        "priority_miss": int(result["high_or_critical_reference"] and
                             URGENCY_ORDER.index(issue["urgency"]) < URGENCY_ORDER.index(label["urgency"])),
    })
    return result


def estimate_cost(attempts, case_count, spec):
    measured = [r for r in attempts if r["input_tokens"] and r["output_tokens"]]
    input_tokens = sum(int(r["input_tokens"]) for r in measured)
    output_tokens = sum(int(r["output_tokens"]) for r in measured)
    thinking_tokens = sum(int(r["thinking_tokens"] or 0) for r in measured)
    successful_without_usage = any(r["http_status"] == "200" and r not in measured for r in attempts)
    charge = Decimal(spec["standard_input_usd_per_million"]) * input_tokens + (
        Decimal(spec["standard_output_including_thinking_usd_per_million"]) * (output_tokens + thinking_tokens))
    estimate = str(round(charge * 3500 / (case_count * 1_000_000), 4)) if measured and case_count else ""
    return {
        "profile": spec["profile"], "model": spec["model"], "monthly_grievances": 3500,
        "sampled_grievances": case_count, "attempts_with_reported_input_and_output": len(measured),
        "attempts_without_full_usage": len(attempts) - len(measured), "reported_input_tokens": input_tokens,
        "reported_output_tokens": output_tokens, "reported_thinking_tokens": thinking_tokens,
        "rated_free_tier_text_usd": "0.00", "estimated_paid_main_call_usd_per_month": estimate,
        "estimate_scope": "reported tokens only; incomplete HTTP 200 usage" if successful_without_usage
        else "reported tokens only; failed requests without usage omitted",
    }


def summarize(cases):
    return {name: sum(row[name] for row in cases) for name in METRICS}


def comparison_slices(cases):
    groups = defaultdict(list)
    paired = defaultdict(dict)
    for case in cases:
        for dimension in ("language", "ward", "scenario_group"):
            groups[(dimension, case[dimension], case["profile"])].append(case)
        paired[case["case_id"]][case["profile"]] = case
    slices = [{"dimension": dimension, "value": value, "profile": profile, "cases": len(group),
               **summarize(group), "priority_misses": sum(row["priority_miss"] for row in group)}
              for (dimension, value, profile), group in sorted(groups.items())]
    pairs = []
    for name in (*METRICS, "quality_points"):
        differences = [case["fast"][name] - case["reasoning"][name] for case in paired.values()]
        pairs.append({"metric": name, "matched_cases": len(differences),
                      "fast_higher": sum(n > 0 for n in differences),
                      "reasoning_higher": sum(n < 0 for n in differences),
                      "same_score": sum(n == 0 for n in differences)})
    common_grounded_keys = {key for key, pair in paired.items() if all(row["grounded"] for row in pair.values())}
    common = []
    for profile in MODELS:
        group = [row for row in cases if row["profile"] == profile and row["case_id"] in common_grounded_keys]
        common.append({"profile": profile, "cases": len(group), **summarize(group),
                       "priority_misses": sum(row["priority_miss"] for row in group),
                       "quality_mean_of_4": round(mean(row["quality_points"] for row in group), 3) if group else ""})
    return slices, pairs, common


def score(labels, prepared, generate_plots):
    attempts = rows(HERE / "heldout_attempts.csv")
    results = rows(HERE / "heldout_results.csv")
    expected = {(key, profile) for key in prepared for profile in MODELS}
    recorded = {(row["case_id"], row["profile"]) for row in results}
    if len(results) != len(expected) or recorded != expected or any(
            row["state"] not in {"completed", "failed"} or row["status"] == "cached_excluded" for row in results):
        raise ValueError("A complete paired comparison with no detected cache hits is required.")
    uncached = [row for row in attempts if not int(row["cached_input_tokens"] or 0)]
    rules = RoutingRules(ROOT / "data/routing_rules.csv")
    cases = [score_case(row, labels[row["case_id"]],
                        json.loads(prepared[row["case_id"]]["messages"][1]["content"]), rules)
             for row in results]
    manifest = {row["complaint_id"]: row for row in rows(MANIFEST)}
    for case in cases:
        meta = manifest[case["case_id"]]
        case.update(language=meta["language"], ward=meta["synthetic_ward"], scenario_group=meta["scenario_group_id"])
    specs = {row["profile"]: row for row in rows(HERE / "model_specs.csv")}
    attempts_by_case = defaultdict(list)
    for row in uncached:
        attempts_by_case[(row["case_id"], row["profile"])].append(row)
    for case in cases:
        history = attempts_by_case[(case["case_id"], case["profile"])]
        case["request_time_sum_ms"] = sum(int(item["elapsed_ms"]) for item in history)
    metrics, costs = [], []
    for profile in MODELS:
        selected = [row for row in cases if row["profile"] == profile]
        requests = [row for row in uncached if row["profile"] == profile]
        excluded = sum(row["profile"] == profile and int(row["cached_input_tokens"] or 0) > 0 for row in attempts)
        times = [row["request_time_sum_ms"] for row in selected]
        metrics.append({"profile": profile, "cases": len(selected),
                        "model": MODELS[profile].identifier,
                        "thinking_level": MODELS[profile].thinking_level,
                        "provider_model_versions": "|".join(sorted({r["model_version"] for r in requests if r["model_version"]})),
                        **summarize(selected),
                        "high_or_critical_references": sum(row["high_or_critical_reference"] for row in selected),
                        "priority_misses": sum(row["priority_miss"] for row in selected),
                        "priority_misses_lower_label": sum(row["priority_miss"] and row["grounded"] for row in selected),
                        "priority_misses_no_grounded_result": sum(row["priority_miss"] and not row["grounded"] for row in selected),
                        "terminal_request_failures": sum(row["status"] != "ok" for row in selected),
                        "quality_mean_of_4": round(mean(r["quality_points"] for r in selected), 3),
                        "scored_uncached_attempts": len(requests), "cache_hits_excluded": excluded, "failed_attempts": sum(r["status"] != "ok" for r in requests),
                        "cases_with_multiple_attempts": sum(row["attempts"] > 1 for row in selected),
                        "median_request_sum_ms": median(times),
                        "p90_request_sum_ms": quantiles(times, n=10, method="inclusive")[8]})
        costs.append(estimate_cost(requests, len(selected), specs[profile]))
    freeze, = rows(FREEZE)
    reference_freeze, = rows(REFERENCE_FREEZE)
    save_csv(HERE / "run_summary.csv", [{
        "first_attempt_utc": attempts[0]["recorded_at_utc"],
        "last_attempt_utc": attempts[-1]["recorded_at_utc"],
        "prompt_version": freeze["version"],
        "frozen_system_sha256": freeze["system_sha256"],
        "output_schema_sha256": freeze["schema_sha256"],
        "reference_sha256": reference_freeze["human_reference_sha256"],
        "approval_basis": reference_freeze["approval_basis"],
        "cases_per_model": len(prepared),
        "attempts_recorded": len(attempts),
        "attempts_with_reported_cache_hit": len(attempts) - len(uncached),
    }])
    save_csv(HERE / "case_scores.csv", cases)
    slices, pairs, common = comparison_slices(cases)
    save_csv(HERE / "slice_scores.csv", slices)
    save_csv(HERE / "paired_differences.csv", pairs)
    save_csv(HERE / "common_grounded_subset.csv", common)
    save_csv(HERE / "model_comparison.csv", metrics)
    save_csv(HERE / "monthly_costs.csv", costs)
    cost_by_profile = {row["profile"]: row["estimated_paid_main_call_usd_per_month"] for row in costs}
    chosen = min(metrics, key=lambda row: (
        row["priority_misses"], -row["urgency_correct"], -row["queue_correct"],
        -row["category_correct"], -row["location_correct"], -row["quality_mean_of_4"],
        -row["json_compliant"], Decimal(cost_by_profile[row["profile"]] or "Infinity"),
        row["median_request_sum_ms"],
    ))
    save_csv(HERE / "model_selection.csv", [{**chosen, "estimated_paid_main_call_usd_per_month":
                                            cost_by_profile[chosen["profile"]]}])
    if generate_plots:
        plots(metrics, costs)


def plots(metrics, costs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = ("Category", "Urgency", "Department", "Review queue", "Location", "JSON", "Triage quality")
    colors = ("#243e68", "#176e80")
    fig, ax = plt.subplots(figsize=(10.5, 4.6))
    for index, (row, color) in enumerate(zip(metrics, colors)):
        values = [100 * row[key] / row["cases"] for key in METRICS[:-1]] + [25 * row["quality_mean_of_4"]]
        bars = ax.bar([i + (index - .5) * .33 for i in range(len(labels))], values,
                      width=.29, label=row["profile"].title(), color=color)
        ax.bar_label(bars, labels=[f"{value:.0f}%" for value in values], padding=2, fontsize=8)
    ax.set(xticks=range(len(labels)), xticklabels=labels, ylim=(0, 114), ylabel="Percent",
           title="CityCare held-out benchmark scores")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.015), ncol=2, frameon=False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=.2)
    fig.text(.08, .02, "60 owner-approved cases per model. Quality is the share of four rubric points.", fontsize=9)
    fig.tight_layout(rect=(0, .06, 1, 1))
    fig.savefig(HERE / "heldout_accuracy.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(8, 4))
    for ax, values, title, units in (
        (axes[0], [r["median_request_sum_ms"] / 1000 for r in metrics], "Median request time", "Seconds"),
        (axes[1], [float(r["estimated_paid_main_call_usd_per_month"] or "nan") for r in costs],
         "Estimated paid main-triage cost", "USD per 3,500 complaints"),
    ):
        formatter = (lambda n: f"{n:.2f} s") if units == "Seconds" else (lambda n: f"${n:.2f}")
        bars = ax.bar([row["profile"].title() for row in metrics], values, color=colors, width=.55)
        ax.bar_label(bars, labels=[formatter(value) for value in values], padding=3)
        ax.set(title=title, ylabel=units)
        ax.margins(y=.19)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.2)
    fig.tight_layout()
    fig.savefig(HERE / "heldout_time_and_cost.png", dpi=180)
    plt.close(fig)
