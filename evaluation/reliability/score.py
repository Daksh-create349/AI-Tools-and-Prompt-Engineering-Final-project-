"""Score fixed live outputs, distinguish repeated correctness from repeated errors, and plot."""
import argparse
import csv
import json
import re
from collections import Counter
from statistics import median, quantiles

from jsonschema import Draft202012Validator

from backend.model_client import strict_json
from evaluation.benchmark.run import FREEZE, digest, file_hash, rows, uncached_system
from evaluation.model_batch import main_grounding
from evaluation.reliability.run import CASES, COHORT, HERE, PASSES, PLAN, RAW, REF, schedule, setup

CODE = re.compile(r"\b(?:CC|CW)-\d{2}\b")
ANSWERS = ("category", "urgency", "location")
SIGNATURES = ("category", "urgency", "location", "reason", "triage", "full_json")


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def write(name, records):
    with (HERE / name).open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def read_provider(raw):
    if not raw:
        return None, False, "", ""
    try:
        body = strict_json(raw)
        candidate, = body["candidates"]
        text = "".join(part["text"] for part in candidate["content"]["parts"] if not part.get("thought"))
        try:
            received, valid = strict_json(text), True
        except (ValueError, TypeError, RecursionError):
            received, valid = None, False
        return received, valid, candidate.get("finishReason", ""), body.get("responseId", "")
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
        return None, False, "", ""


def location(status, ward, evidence):
    return {"status": status, "ward": ward or "unknown",
            "codes": sorted(set(CODE.findall(" ".join(evidence))))}


def score_case(record, item, ref, validator):
    received, syntax, finish, response_id = read_provider(record["provider_response"])
    shape = syntax and isinstance(received, dict) and validator.is_valid(received)
    passed = record["status"] == "ok" and finish == "STOP" and shape
    hit = int(record["cached_input_tokens"] or 0) > 0
    if passed and strict_json(record["validated_output"]) != received:
        raise ValueError(f"Persisted model output differs from provider evidence on case {record['case_id']}.")
    accepted = passed and not hit
    grounded = accepted and main_grounding(received, json.loads(item["messages"][1]["content"]))
    expected = {
        "category": [ref["category_code"]],
        "urgency": ref["urgency"],
        "location": location(ref["location_status"], ref["ward"], [ref["location_evidence"]]),
    }
    values = dict.fromkeys(SIGNATURES)
    one_line = False
    raw_location = ""
    urgency_evidence = ""
    if shape:
        reasons = [issue["urgency_reason"] for issue in received["issues"]]
        one_line = all(reason.strip() and reason.splitlines() == [reason] for reason in reasons)
        primary = next((issue for issue in received["issues"]
                        if issue["issue_id"] == received["summary_issue_id"]), None)
        values["category"] = [issue["category_code"] for issue in received["issues"]]
        values["full_json"] = received
        if primary:
            values["urgency"] = primary["urgency"]
            place = primary["location"]
            values["location"] = location(place["status"], place["ward"], place["evidence"])
            raw_location = pack(place)
            values["reason"] = primary["urgency_reason"]
            urgency_evidence = primary["urgency_evidence"]
            values["triage"] = {name: values[name] for name in ANSWERS}

    correct = {name: int(grounded and values[name] == expected[name]) for name in ANSWERS}
    row = {field: record[field] for field in ("run", "ordinal", "case_id", "status", "http_status",
                                              "elapsed_ms", "input_tokens", "output_tokens", "cached_input_tokens")}
    mismatches = [name for name in ANSWERS if grounded and not correct[name]]
    if record["status"] != "ok":
        disposition = "Preserve failed attempt. No replacement or retry in this experiment."
    elif hit:
        disposition = "Exclude from comparable outputs and keep the slot in the planned denominator."
    elif not passed or not grounded or not one_line:
        disposition = "Preserve raw output and send to manual validation before operational use."
    elif mismatches:
        disposition = "Preserve prediction and reference. Review discrepancy before relying on this assessment."
    else:
        disposition = ""
    row.update({
        "provider_response_id": response_id, "finish_reason": finish,
        "json_syntax_valid": int(syntax), "schema_valid": int(shape),
        "format_compliant_uncached": int(accepted), "reported_cache_hit": int(hit),
        "grounding_pass": int(grounded), "one_line_reason": int(accepted and one_line),
        "predicted_categories": pack(values["category"]) if values["category"] is not None else "",
        "extracted_location": raw_location, "predicted_urgency": values["urgency"] or "",
        "one_line_urgency_reason": values["reason"] or "", "urgency_evidence": urgency_evidence,
        "expected_category": ref["category_code"], "expected_urgency": ref["urgency"],
        "expected_location": pack(expected["location"]), "reference_urgency_reason": ref["urgency_reason"],
        "reference_mismatches": pack(mismatches), "error_disposition": disposition,
        **{name + "_correct": result for name, result in correct.items()},
        "triage_correct": int(all(correct.values())),
        "priority_undercall": int(bool(accepted and values["urgency"] and
                                  expected["urgency"] in {"critical", "high"} and
                                  ("low", "medium", "high", "critical").index(values["urgency"]) <
                                  ("low", "medium", "high", "critical").index(expected["urgency"]))),
    })
    return row, {name: pack(value) if accepted and value is not None else None for name, value in values.items()}


def score_runs(cases):
    runs = []
    for number in range(1, PASSES + 1):
        selected = [row for row in cases if int(row["run"]) == number]
        times = [int(row["elapsed_ms"]) for row in selected if row["http_status"] == "200"]
        errors = Counter(row["status"] for row in selected if row["status"] != "ok")
        run = {"run": number, "planned_cases": len(CASES), "attempts_recorded": len(selected),
               "provider_errors": sum(count for status, count in errors.items() if status != "invalid_output"),
               "failed_attempts": sum(errors.values()), "error_codes": pack(errors),
               "median_http_200_ms": round(median(times), 1) if times else "",
               "p90_http_200_ms": round(quantiles(times, n=10, method="inclusive")[8], 1) if len(times) > 1 else "",
               "http_200_latency_sample": len(times)}
        for field in ("json_syntax_valid", "schema_valid", "format_compliant_uncached", "reported_cache_hit",
                      "grounding_pass", "one_line_reason", "category_correct", "urgency_correct",
                      "location_correct", "triage_correct", "priority_undercall"):
            run[field] = sum(row[field] for row in selected)
        for field in ("format_compliant_uncached", "category_correct", "urgency_correct", "location_correct",
                      "triage_correct"):
            run[field + "_pct"] = round(100 * run[field] / len(CASES), 1)
        runs.append(run)
    return runs


def score_stability(cases, signatures):
    output = []
    for key in CASES:
        selected = [row for row in cases if row["case_id"] == key]
        for field in SIGNATURES:
            values = [signatures[row["run"], key][field] for row in selected
                      if signatures[row["run"], key][field] is not None]
            counts = Counter(values)
            n = len(values)
            pairs = n * (n - 1) // 2
            agreements = sum(count * (count - 1) // 2 for count in counts.values())
            mode_count = counts.most_common(1)[0][1] if counts else 0
            correct = (sum(row[f"{field}_correct"] for row in selected)
                       if field in ANSWERS + ("triage",) else None)
            expected_status = ""
            if correct is not None:
                if n < PASSES:
                    expected_status = "incomplete"
                elif correct == PASSES:
                    expected_status = "always_correct"
                elif not correct and len(counts) == 1:
                    expected_status = "stable_wrong"
                elif not correct:
                    expected_status = "always_wrong_variable"
                else:
                    expected_status = "mixed"
            output.append({
                "case_id": key, "field": field, "target_runs": PASSES, "eligible_outputs": n,
                "distinct_values": len(counts), "mode_count": mode_count, "comparable_pairs": pairs,
                "agreeing_pairs": agreements, "pairwise_agreement_pct": round(100 * agreements / pairs, 1)
                if pairs else "", "correct_runs": "" if correct is None else correct,
                "correctness_state": expected_status,
                "observed_values": pack([{"value": json.loads(value), "frequency": count}
                                         for value, count in counts.most_common()])
                if field != "full_json" else "",
            })
    return output


def plots(runs, stability):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.2), layout="constrained")
    metric_lines = (
        ("category_correct_pct", "Category", "#193962", "o"),
        ("urgency_correct_pct", "Urgency", "#ad5820", "s"),
        ("location_correct_pct", "Location", "#186971", "^"),
        ("format_compliant_uncached_pct", "Format", "#634989", "D"),
        ("triage_correct_pct", "All three + grounding", "#2a2b30", "x"),
    )
    for field, label, color, marker in metric_lines:
        offset = {"format_compliant_uncached_pct": 0.12, "category_correct_pct": -0.12,
                  "urgency_correct_pct": -0.06, "triage_correct_pct": 0.06}.get(field, 0)
        ax.plot([run["run"] + offset for run in runs], [run[field] for run in runs],
                label=label, marker=marker, color=color, linewidth=1.4, alpha=.9, ms=4)
    ax.set(title="Accuracy and format across ten fixed passes", xlabel="Pass", ylabel="Percent of nine cases",
           xticks=range(1, 11), ylim=(-3, 104), yticks=(0, 25, 50, 75, 100))
    ax.legend(frameon=False, ncol=3, loc="lower left")
    ax.grid(axis="y", alpha=.2)
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(HERE / "reliability_by_run.png", dpi=185)
    plt.close(fig)

    fields = ("category", "urgency", "location", "reason", "full_json")
    labels = ("Category", "Urgency", "Location", "Reason text", "Full JSON")
    lookup = {(row["case_id"], row["field"]): row for row in stability}
    fig, axes = plt.subplots(1, 2, figsize=(11, 5), layout="constrained", sharey=True)
    for ax, selected, display, measure, denominator, title in (
        (axes[0], fields, labels, "agreeing_pairs", "comparable_pairs", "Pairwise output agreement"),
        (axes[1], ANSWERS, labels[:3], "correct_runs", "target_runs", "Matches to reference across passes"),
    ):
        grid = []
        for key in CASES:
            values = [lookup[key, field] for field in selected]
            grid.append([100 * row[measure] / row[denominator] if row[denominator] else 0 for row in values])
        ax.imshow(grid, vmin=0, vmax=100, cmap="Blues", aspect="auto")
        ax.set_xticks(range(len(display)), display, rotation=25, ha="right")
        ax.set_yticks(range(len(CASES)), CASES)
        ax.set_title(title, fontsize=11)
        ax.tick_params(length=0)
        for i, key in enumerate(CASES):
            for j, field in enumerate(selected):
                row = lookup[key, field]
                value = f"{row[measure]}/{row[denominator]}" if row[denominator] else "—"
                ax.text(j, i, value, color="white" if grid[i][j] > 62 else "#133050",
                        ha="center", va="center", fontsize=8)
    fig.suptitle("Output agreement and reference accuracy", color="#193962", weight="bold")
    fig.savefig(HERE / "case_stability.png", dpi=185)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.2, 3.5), layout="constrained")
    good = [run for run in runs if run["http_200_latency_sample"]]
    for field, label, color in (("median_http_200_ms", "Median", "#193962"),
                                ("p90_http_200_ms", "90th percentile", "#ad5820")):
        ax.plot([run["run"] for run in good], [run[field] / 1000 for run in good],
                label=label, color=color, marker="o")
    ax.set(title="Elapsed request time by pass", xlabel="Pass", ylabel="Seconds per HTTP 200 request",
           xticks=range(1, 11), ylim=(0, None))
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=.2)
    fig.savefig(HERE / "reliability_latency.png", dpi=185)
    plt.close(fig)


def main(generate_plots):
    prepared = setup()
    plan, = rows(PLAN)
    freeze, = rows(FREEZE)
    if plan["reference_sha256"] != file_hash(REF) or plan["cohort_sha256"] != file_hash(COHORT):
        raise ValueError("Frozen input or reference evidence changed.")
    responses = rows(RAW)
    if [(r["run"], r["ordinal"], r["case_id"]) for r in responses] != schedule():
        raise ValueError("Exactly ten complete scheduled passes are required.")
    actual_versions = {row["provider_model_version"] for row in responses if row["status"] == "ok"}
    if actual_versions and actual_versions != {freeze["provider_model_version"]}:
        raise ValueError("Valid responses do not identify the originally frozen provider model version.")
    if any((row["model"], row["prompt_version"], row["thinking_level"]) !=
           (plan["model"], plan["prompt_version"], plan["thinking_level"]) for row in responses):
        raise ValueError("Request settings differ from the frozen experiment plan.")
    refs = {row["complaint_id"]: row for row in rows(REF)}
    validator = Draft202012Validator(next(iter(prepared.values()))["output_schema"])
    results, signatures = [], {}
    for raw in responses:
        key = raw["case_id"]
        item = prepared[key]
        tagged = uncached_system(item["messages"][0]["content"], key, int(raw["run"]),
                                 namespace=plan["cache_namespace"])
        if (raw["request_system_sha256"], raw["user_sha256"]) != (
                digest(tagged), digest(item["messages"][1]["content"])):
            raise ValueError(f"The logged request inputs differ from the frozen plan for {key}.")
        record, values = score_case(raw, item, refs[key], validator)
        results.append(record)
        signatures[raw["run"], key] = values
    response_ids = [row["provider_response_id"] for row in results if row["provider_response_id"]]
    if len(response_ids) != len(set(response_ids)):
        raise ValueError("Repeated provider response IDs in the raw evidence.")
    runs, stability = score_runs(results), score_stability(results, signatures)
    write("case_results.csv", results)
    write("reliability_10_runs.csv", runs)
    write("case_stability.csv", stability)
    if generate_plots:
        plots(runs, stability)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plots", action="store_true")
    main(parser.parse_args().plots)
