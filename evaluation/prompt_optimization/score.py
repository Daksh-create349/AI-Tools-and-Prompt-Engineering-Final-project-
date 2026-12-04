"""Score the saved development comparison locally and render its charts."""
import argparse
import csv
import json
import re
from collections import defaultdict
from statistics import mean, median, quantiles

from jsonschema import Draft202012Validator

from evaluation.prompt_optimization.run import HERE, VERSIONS, development_inputs, rows
from prompts.render_prompt import build_messages

QUALITY_FIELDS = ("consistent_summary", "issue_evidence", "reported_location", "urgency_explanation")
CHANGES = {
    "v1": "Original prompt baseline",
    "v2": "Urgency rubric only",
    "v3": "Six multilingual examples only",
}


def save(filename, records):
    with (HERE / filename).open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def quote_has_issue(quote, complaint, location):
    if not quote or quote not in complaint:
        return False
    remaining = quote.replace(location, "") if location else quote
    remaining = re.sub(r"\b(?:CW|CC)-\d{2}\b", "", remaining)
    return len(re.findall(r"[^\W\d_]", remaining)) >= 4


def grade(output, case, reference, complaint):
    summary = next((issue for issue in output["issues"]
                    if issue["issue_id"] == output["summary_issue_id"]), None)
    if summary is None:
        return (0, 0, 0, 0, 0, 0)
    status = reference["location_status"]
    expected_location = reference["location_evidence"]
    expected_codes = set(re.findall(r"\b(?:CW|CC)-\d{2}\b", expected_location))
    location = summary["location"]
    quotes = location["evidence"]
    quoted_codes = set(re.findall(r"\b(?:CW|CC)-\d{2}\b", " ".join(quotes)))
    reason = summary["urgency_reason"]
    return tuple(map(int, (
        summary["category_code"] == reference["category_code"],
        summary["urgency"] == reference["urgency"],
        output["case_id"] == case["case_id"] and len(output["issues"]) == 1
        and output["summary_issue_id"] == "I1",
        quote_has_issue(summary["issue_evidence"], complaint, expected_location),
        location["status"] == status and location["ward"] == case["ward"]
        and bool(quotes) and all(quote.strip() and quote in complaint for quote in quotes)
        and quoted_codes == expected_codes,
        quote_has_issue(summary["urgency_evidence"], complaint, expected_location)
        and bool(re.fullmatch(r"[^.!?।\r\n]+[.!?।]", reason.strip())),
    )))


def measurements(cases):
    complaints = dict(development_inputs())
    reference = {row["complaint_id"]: row for row in rows(HERE.parent / "provisional_reference_labels.csv")
                 if row["complaint_id"] in complaints}
    attempts = defaultdict(list)
    for row in rows(HERE / "raw_results.csv"):
        attempts[(row["case_id"], row["version"])].append(row)
    expected = {(case_id, version) for case_id in complaints for version in VERSIONS}
    if set(attempts) != expected:
        raise ValueError(f"Raw results do not yet cover the full comparison ({len(attempts)} of {len(expected)}).")
    schema = build_messages("main", {"case_id": "CCG-0000", "complaint_text": "Placeholder"})["output_schema"]
    validator = Draft202012Validator(schema)
    result = []
    for case in cases:
        case_id = case["case_id"]
        for version in VERSIONS:
            history = attempts[(case_id, version)]
            last = history[-1]
            output = json.loads(last["validated_output"]) if last["validated_output"] else None
            compliant = last["status"] == "ok" and output is not None and validator.is_valid(output)
            category, urgency, *quality = grade(output, case, reference[case_id], complaints[case_id]) if compliant else [0] * 6
            reference_row = reference[case_id]
            result.append({
                **case, "version": version, "attempts": len(history), "status": last["status"],
                "http_status": last["http_status"],
                "elapsed_ms": int(last["elapsed_ms"]) if last["http_status"] == "200" else "",
                "expected_category": reference_row["category_code"],
                "expected_urgency": reference_row["urgency"],
                "classification_correct": category, "urgency_correct": urgency, "json_compliant": int(compliant),
                **dict(zip(QUALITY_FIELDS, quality)), "quality_points_of_4": sum(quality),
            })
    return result


def metrics(selected, version):
    count = len(selected)
    latencies = [row["elapsed_ms"] for row in selected if row["elapsed_ms"] != ""]
    return {
        "version": version, "cases": count,
        "classification_correct": sum(row["classification_correct"] for row in selected),
        "classification_accuracy_pct": round(100 * mean(row["classification_correct"] for row in selected), 2),
        "urgency_correct": sum(row["urgency_correct"] for row in selected),
        "urgency_accuracy_pct": round(100 * mean(row["urgency_correct"] for row in selected), 2),
        "json_compliant": sum(row["json_compliant"] for row in selected),
        "json_compliance_pct": round(100 * mean(row["json_compliant"] for row in selected), 2),
        "mean_quality_points_of_4": round(mean(row["quality_points_of_4"] for row in selected), 3),
        "timed_http_200_results": len(latencies),
        "median_ms": round(median(latencies), 1) if latencies else "",
        "p90_ms": round(quantiles(latencies, n=10, method="inclusive")[8], 1) if len(latencies) > 1 else "",
        "total_attempts": sum(row["attempts"] for row in selected),
        "cases_with_transport_retry": sum(row["attempts"] > 1 for row in selected),
    }


def score():
    measured = measurements(rows(HERE / "development_cohort.csv"))
    save("case_measurements.csv", measured)
    scores = []
    slices = []
    for version in VERSIONS:
        selected = [row for row in measured if row["version"] == version]
        current = {"change_from_previous": CHANGES[version], **metrics(selected, version)}
        previous = scores[-1] if scores else None
        for name in ("classification_accuracy_pct", "urgency_accuracy_pct", "json_compliance_pct",
                     "mean_quality_points_of_4", "median_ms"):
            digits = 3 if name.startswith("mean") else 2
            current[f"delta_vs_previous_{name}"] = (
                round(current[name] - previous[name], digits)
                if previous and current[name] != "" and previous[name] != "" else ""
            )
        scores.append(current)
        for flag, name in (("false", "families_absent_from_examples"), ("true", "families_shared_with_examples")):
            slices.append({"slice": name, **metrics(
                [row for row in selected if row["shared_family_with_examples"] == flag], version)})
    save("improvement_log.csv", scores)
    save("slice_metrics.csv", slices)
    return measured, scores


def plots(measured, scores):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": "#1b2d43",
                        "axes.labelcolor": "#1b2d43", "axes.spines.top": False,
                        "axes.spines.right": False, "axes.spines.left": False,
                        "axes.edgecolor": "#9aa9b9", "xtick.color": "#1b2d43", "ytick.color": "#1b2d43"})
    colors = ("#243e68", "#176e80", "#a35a23")
    names = ("Classification", "Urgency", "JSON compliance", "Triage quality")
    keys = ("classification_accuracy_pct", "urgency_accuracy_pct", "json_compliance_pct",
            "mean_quality_points_of_4")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for index, (record, color) in enumerate(zip(scores, colors)):
        values = [record[key] for key in keys[:-1]] + [record[keys[-1]] * 25]
        bars = ax.bar([x + (index - 1) * .23 for x in range(4)], values, .19,
                      label=record["version"], color=color)
        ax.bar_label(bars, labels=[f"{value:.1f}%" for value in values], fontsize=8, padding=3)
    ax.set(xticks=range(4), xticklabels=names, ylim=(0, 112), ylabel="Percent of maximum")
    ax.set_yticks(range(0, 101, 25))
    ax.grid(axis="y", color="#dce4eb", zorder=0)
    ax.set_axisbelow(True)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.12), ncols=3, frameon=False)
    fig.suptitle("Prompt scores on 18 paired development cases", x=.09, y=.98,
                 ha="left", fontsize=15, fontweight="bold")
    fig.text(.09, .025, "Triage quality is the mean share of four rubric points. Accuracy uses provisional references.",
             fontsize=9)
    fig.tight_layout(rect=(.02, .07, .99, .9))
    fig.savefig(HERE / "score_comparison.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.4, 4.5))
    for index, (record, color) in enumerate(zip(scores, colors)):
        values = sorted(row["elapsed_ms"] / 1000 for row in measured if row["version"] == record["version"]
                        and row["elapsed_ms"] != "")
        ax.scatter(values, [index + (i % 5 - 2) * .045 for i in range(len(values))], s=28,
                   color=color, alpha=.55, zorder=3)
        if record["median_ms"] != "":
            center = record["median_ms"] / 1000
            ax.vlines(center, index - .22, index + .22, color=color, linewidth=3, zorder=4)
            ax.annotate(f"median {center:.2f} s", (center, index), xytext=(0, 16),
                        textcoords="offset points", ha="center", color=color, fontsize=9)
    ax.set(yticks=range(3), yticklabels=VERSIONS, ylim=(2.48, -.46), xlabel="Final HTTP 200 request time in seconds")
    ax.grid(axis="x", color="#dce4eb")
    fig.suptitle("Processing time by prompt version", x=.09, y=.97, ha="left",
                 fontsize=15, fontweight="bold")
    fig.text(.09, .03, "Each dot is one case. Timing excludes pacing and any earlier retry attempts.", fontsize=9)
    fig.tight_layout(rect=(.03, .08, .99, .91))
    fig.savefig(HERE / "processing_time.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plots", action="store_true")
    options = parser.parse_args()
    measurements_by_case, comparison = score()
    if options.plots:
        plots(measurements_by_case, comparison)
