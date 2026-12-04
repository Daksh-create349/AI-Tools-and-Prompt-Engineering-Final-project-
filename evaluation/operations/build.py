"""Rebuild priority tables and figures from the saved evaluation evidence."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from fractions import Fraction

from evaluation.benchmark.run import FREEZE, HERE as BENCHMARK, ROOT, REFERENCE_FREEZE, file_hash, prepare, rows
from evaluation.validation.audit import BASE_REFERENCE, HERE as VALIDATION, QA, main_observations

HERE = ROOT / "evaluation/operations"
RELIABILITY = ROOT / "evaluation/reliability"
RULES = ROOT / "data/routing_rules.csv"
SOURCES = ("reference", "benchmark_ai", "portal_ai")
LEVELS = ("low", "medium", "high", "critical")
PRIORITY = {"high", "critical"}
UNAVAILABLE = "unavailable"
LABELS = {"reference": "Owner-approved reference", "benchmark_ai": "Selected-model prediction",
          "portal_ai": "Portal QA prediction"}


def save(name, records):
    with (HERE / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def root_issue(output):
    return next(issue for issue in output["issues"] if issue["issue_id"] == output["summary_issue_id"])


def cohort_rows(categories):
    references = rows(BASE_REFERENCE)
    approved, = rows(REFERENCE_FREEZE)
    prepared = prepare(BASE_REFERENCE)
    if len(references) != 60 or len(prepared) != 60:
        raise ValueError("Expected 60 cases in the frozen held-out comparison.")
    selection, = rows(BENCHMARK / "model_selection.csv")
    profile = selection["profile"]
    scored = {r["case_id"]: r for r in rows(BENCHMARK / "case_scores.csv") if r["profile"] == profile}
    outputs = [r for r in rows(BENCHMARK / "heldout_results.csv") if r["profile"] == profile]
    benchmark = {r["case_id"]: r for r in outputs}
    if len(outputs) != len(references) or set(benchmark) != set(scored) or set(scored) != set(prepared):
        raise ValueError("Selected-model evidence does not match the approved cohort.")
    portal = main_observations(prepared)
    result = []
    for ref in references:
        case = ref["complaint_id"]
        reference = (ref["category_code"], ref["urgency"])
        score = scored[case]
        if (score["reference_category"], score["reference_urgency"]) != reference:
            raise ValueError(f"Benchmark reference differs for {case}.")
        output = benchmark[case]
        predicted = (UNAVAILABLE, UNAVAILABLE)
        if output["status"] == "ok" and score["json_compliant"] == score["grounded"] == "1":
            top = root_issue(json.loads(output["validated_output"]))
            predicted = (top["category_code"], top["urgency"])
            if top["urgency"] != score["predicted_urgency"]:
                raise ValueError(f"Benchmark summary urgency differs for {case}.")
        observed = portal[case]
        classified = {issue["issue_id"]: issue["category_code"]
                      for issue in observed["predictions"].get("classification", {}).get("issues", [])}
        extracted = observed["predictions"].get("location_urgency")
        if extracted:
            top = root_issue(extracted)
            actual = (classified[top["issue_id"]], top["urgency"])
            if top["urgency"] != observed["values"]["urgency"]:
                raise ValueError(f"Portal summary urgency differs for {case}.")
        else:
            actual = (next(iter(classified.values())) if len(classified) == 1 else UNAVAILABLE, UNAVAILABLE)
        for source, (category, urgency) in zip(SOURCES, (reference, predicted, actual), strict=True):
            if category not in (*categories, UNAVAILABLE) or urgency not in (*LEVELS, UNAVAILABLE):
                raise ValueError(f"Unexpected category or urgency for {case}.")
            result.append({"source": source, "case_id": case, "category_code": category, "urgency": urgency,
                           "priority": int(urgency in PRIORITY) if urgency in LEVELS else "",
                           "language": score["language"], "synthetic_ward": score["ward"],
                           "scenario_group": score["scenario_group"],
                           "reference_provenance": approved["approval_basis"]})
    return result


def summary_fields(counts):
    total = counts.total()
    missing = counts[UNAVAILABLE]
    urgent = sum(counts[level] for level in PRIORITY)
    return {"total": total, **{level: counts[level] for level in LEVELS},
            "unavailable": missing, "urgent": urgent,
            "urgent_pct": round(100 * urgent / total, 2) if total else "",
            "urgent_pct_known": round(100 * urgent / (total - missing), 2) if total > missing else ""}


def summarize(cohort, categories):
    counts = defaultdict(Counter)
    totals = defaultdict(Counter)
    for row in cohort:
        counts[row["source"], row["category_code"]][row["urgency"]] += 1
        totals[row["source"]][row["urgency"]] += 1
    table = []
    for source in SOURCES:
        source_rows = [{"source": source, "category_code": code, "category": name,
                        **summary_fields(counts[source, code])} for code, name in categories.items()]
        ratios = [Fraction(r["urgent"], r["total"]) for r in source_rows if r["total"]]
        for row in source_rows:
            count_rank = 1 + sum(other["urgent"] > row["urgent"] for other in source_rows)
            rate_rank = 1 + sum(rate > Fraction(row["urgent"], row["total"]) for rate in ratios) if row["total"] else ""
            table.append({**row, "urgent_count_rank": count_rank, "urgent_pct_rank": rate_rank})
        if counts[source, UNAVAILABLE]:
            table.append({"source": source, "category_code": UNAVAILABLE, "category": "Category unavailable",
                          **summary_fields(counts[source, UNAVAILABLE]), "urgent_count_rank": "", "urgent_pct_rank": ""})
    total_rows = [{"source": source, "label": LABELS[source], **summary_fields(totals[source])} for source in SOURCES]
    for group in total_rows:
        for key in ("total", *LEVELS, "unavailable", "urgent"):
            if sum(row[key] for row in table if row["source"] == group["source"]) != group[key]:
                raise ValueError(f"Category counts did not reconcile with {group['source']} totals.")
    return table, total_rows


def priority_agreement(cohort):
    paired = defaultdict(dict)
    for row in cohort:
        paired[row["case_id"]][row["source"]] = row
    return [
        {"source": source, "reference_urgent": expected, "predicted_urgent": actual, "complaints": count}
        for source in SOURCES[1:]
        for (expected, actual), count in sorted(Counter(
            ("yes" if group["reference"]["priority"] else "no",
             "unavailable" if group[source]["priority"] == "" else "yes" if group[source]["priority"] else "no")
            for group in paired.values()
        ).items())
    ]


def build(plots):
    categories = {row["category_code"]: row["category_name"] for row in rows(RULES)}
    cohort = cohort_rows(categories)
    table, totals = summarize(cohort, categories)
    group_tables = {}
    for dimension in ("language", "ward"):
        group_tables[dimension] = rows(VALIDATION / f"accuracy_by_{dimension}.csv")
        save(f"accuracy_by_{dimension}", group_tables[dimension])
    costs = {row["profile"]: row for row in rows(BENCHMARK / "monthly_costs.csv")}
    benchmarks = [{**row, **{field: costs[row["profile"]][field] for field in (
        "monthly_grievances", "rated_free_tier_text_usd", "estimated_paid_main_call_usd_per_month", "estimate_scope",
    )}} for row in rows(BENCHMARK / "model_comparison.csv")]
    if {row["profile"] for row in benchmarks} != {"fast", "reasoning"}:
        raise ValueError("Both completed model profiles are required for the comparison.")
    reliability = rows(RELIABILITY / "reliability_10_runs.csv")
    errors = Counter((row["scope"], row["finding_type"]) for row in rows(VALIDATION / "hallucination_log.csv"))
    error_rows = [{"scope": scope, "finding_type": kind, "findings": count}
                  for (scope, kind), count in sorted(errors.items())]
    save("case_priority", cohort)
    save("urgency_by_category", table)
    save("urgency_totals", totals)
    save("priority_agreement", priority_agreement(cohort))
    save("model_comparison", benchmarks)
    save("reliability", reliability)
    save("observed_errors", error_rows)
    sources = [RULES, BASE_REFERENCE, REFERENCE_FREEZE, FREEZE, BENCHMARK / "case_scores.csv",
               BENCHMARK / "heldout_results.csv", BENCHMARK / "model_selection.csv",
               BENCHMARK / "model_comparison.csv", BENCHMARK / "monthly_costs.csv",
               QA / "processed_grievances.csv", QA / "decision_logs.csv",
               *(VALIDATION / name for name in ("accuracy_by_language.csv", "accuracy_by_ward.csv", "hallucination_log.csv")),
               RELIABILITY / "reliability_10_runs.csv"]
    save("source_register", [{"path": str(path.relative_to(ROOT)), "sha256": file_hash(path)} for path in sources])
    if plots:
        from evaluation.operations.charts import render
        render(table, totals, group_tables, benchmarks, reliability, error_rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-plots", action="store_true")
    build(not parser.parse_args().no_plots)
