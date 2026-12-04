"""Summarize the saved uncached development preflight as provisional planning evidence."""
import argparse
from statistics import median

from evaluation.benchmark.run import HERE, save_csv
from evaluation.benchmark.score import estimate_cost
from evaluation.prompt_optimization.run import rows


def main(plots):
    requests = rows(HERE / "development_preflight.csv")
    if any(row["split"] != "development" or int(row["cached_input_tokens"] or 0) for row in requests):
        raise ValueError("Expected development preflight rows without provider-reported cache hits.")
    result = []
    for spec in rows(HERE / "model_specs.csv"):
        profile = spec["profile"]
        selected = [row for row in requests if row["requested_profile"] == profile]
        result.append({**estimate_cost(selected, len({row["case_id"] for row in selected}), spec),
                       "measurement_scope": "three-case development preflight, no held-out accuracy",
                       "median_request_ms": median(int(row["elapsed_ms"]) for row in selected),
                       "json_valid_responses": sum(r["status"] == "ok" for r in selected)})
    save_csv(HERE / "development_preflight_summary.csv", result)
    if plots:
        chart(result)


def chart(result):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(8.6, 4))
    navy = "#243e68"
    for axis, values, title, units, format_value in (
        (axes[0], [r["median_request_ms"] / 1000 for r in result], "Median request time", "Seconds",
         lambda value: f"{value:.2f} s"),
        (axes[1], [float(r["estimated_paid_main_call_usd_per_month"]) for r in result],
         "Projected Standard API cost", "USD per 3,500 grievances", lambda value: f"${value:.2f}"),
    ):
        bars = axis.bar(("Fast", "Reasoning"), values, width=.52, color=(navy, "#176e80"))
        axis.bar_label(bars, labels=[format_value(value) for value in values], padding=3)
        axis.set(title=title, ylabel=units, ylim=(0, max(values) * 1.22))
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", alpha=.2)
        axis.set_axisbelow(True)
    fig.suptitle("Development preflight · three matched grievances", x=.07, ha="left",
                 fontsize=14, fontweight="bold", color=navy)
    fig.text(.07, .025, "One main-triage call per grievance. Both runs used the unbilled Free tier.", color=navy)
    fig.tight_layout(rect=(.03, .08, .98, .89))
    fig.savefig(HERE / "development_preflight.png", dpi=180)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plots", action="store_true")
    main(parser.parse_args().plots)
