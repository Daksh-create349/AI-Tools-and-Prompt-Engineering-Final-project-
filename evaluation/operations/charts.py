"""Render plots for the officer analytics page and evaluation report."""
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from evaluation.operations.build import HERE, LABELS, LEVELS, SOURCES, UNAVAILABLE

NAVY = "#193652"
BLUE = "#2b659e"
TEAL = "#227879"
INK = "#1f3446"
MUTED = "#526474"
SOURCE_COLORS = (NAVY, BLUE, TEAL)
LEVEL_COLORS = ("#54799b", "#c7d9e9", "#c57b28", "#a63036", "#637184")
TICKS = (0, 25, 50, 75, 100)
METRICS = ("classification", "urgency", "location", "department", "routing", "sensitive_case")

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.labelcolor": INK,
                     "text.color": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.axisbelow": True, "savefig.facecolor": "white"})


def frame(ax, grid="x"):
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(axis=grid, color="#e1e8ef", linewidth=.8)


def write(fig, filename, title, subtitle):
    fig.suptitle(f"{title}\n" + subtitle, x=.02, ha="left", fontsize=13, linespacing=1.35)
    fig.savefig(HERE / f"{filename}.png", dpi=170, bbox_inches="tight", pad_inches=.18)
    plt.close(fig)


def categories(table):
    ref = sorted((r for r in table if r["source"] == "reference"),
                 key=lambda r: (-r["total"], r["category"]))
    order = [r["category_code"] for r in ref]
    if any(r["category_code"] == UNAVAILABLE for r in table):
        order.append(UNAVAILABLE)
    lookup = {(r["source"], r["category_code"]): r for r in table}
    names = {r["category_code"]: r["category"] for r in table}
    fig, ax = plt.subplots(figsize=(10, 5.4), layout="constrained")
    for offset, source, color in zip((-.24, 0, .24), SOURCES, SOURCE_COLORS, strict=True):
        counts = [lookup.get((source, code), {}).get("total", 0) for code in order]
        bars = ax.barh(np.arange(len(order)) + offset, counts, height=.20, color=color, label=LABELS[source])
        ax.bar_label(bars, labels=[str(n) if n else "" for n in counts], padding=3, fontsize=8)
    ax.set_yticks(range(len(order)), [textwrap.fill(names[code], 28) for code in order])
    ax.invert_yaxis()
    ax.set(xlabel="Complaints", xlim=(0, max(r["total"] for r in table) + 2))
    ax.legend(loc="lower right", frameon=False)
    frame(ax)
    write(fig, "category_distribution", "Complaint categories", "The same 60 synthetic complaints per source. One category per complaint.")


def stacked(ax, records, group_labels):
    left = np.zeros(len(records), dtype=int)
    for field, color in zip((*LEVELS, UNAVAILABLE), LEVEL_COLORS, strict=True):
        values = [row[field] for row in records]
        bars = ax.barh(group_labels, values, left=left, color=color, label=field.title(), height=.64)
        ax.bar_label(bars, labels=[str(value) if value else "" for value in values], label_type="center",
                     color=INK if field == "medium" else "white", fontsize=9)
        left += values
    ax.invert_yaxis()
    ax.set_xlabel("Complaints")
    ax.set_xlim(0, max(left) + .3)
    frame(ax)


def distributions(table, totals):
    fig, ax = plt.subplots(figsize=(9, 2.7), layout="constrained")
    stacked(ax, totals, [r["label"] for r in totals])
    ax.legend(ncols=5, loc="lower center", bbox_to_anchor=(.5, -.72), frameon=False)
    write(fig, "urgency_distribution", "Urgency across the cohort", "Each source covers the same 60 synthetic grievances.")

    ref = sorted((r for r in table if r["source"] == "reference"),
                 key=lambda r: (r["urgent_count_rank"], -r["urgent_pct"], r["category"]))
    names = [textwrap.fill(r["category"], 27) for r in ref]
    fig, (ax, share) = plt.subplots(1, 2, figsize=(10, 5.8), layout="constrained",
                                   sharey=True, width_ratios=(2.4, 1))
    stacked(ax, ref, names)
    ax.set_title("Complaint counts", loc="left", fontsize=11)
    ax.legend(ncols=3, bbox_to_anchor=(0, -.10), loc="upper left", frameon=False, fontsize=9)
    values = [r["urgent_pct"] for r in ref]
    bars = share.barh(names, values, color=TEAL, height=.64)
    share.bar_label(bars, labels=[f"{n:g}%" for n in values], padding=4, fontsize=9)
    share.set(xlabel="Urgent share", xticks=(0, 25, 50, 75, 100), xlim=(0, 108))
    share.set_title("High or critical", loc="left", fontsize=11)
    frame(share)
    write(fig, "urgency_by_category", "Which complaint types were most urgent?",
          "Owner-approved, AI-assisted reference. Ordered by urgent case count.")


def accuracy(groups, dimension):
    column = "synthetic_ward" if dimension == "ward" else dimension
    keys = list(dict.fromkeys(r[column] for r in groups))
    fig, ax = plt.subplots(figsize=(9, 2.5 + len(keys) * .38), layout="constrained")
    lookup = {(row[column], row["metric"]): row for row in groups}
    values = [[float(lookup[key, metric]["accuracy_all_pct"]) for metric in METRICS] for key in keys]
    ax.imshow(values, cmap="Blues", vmin=55, vmax=100, aspect="auto")
    ax.set_xticks(range(len(METRICS)), [metric.replace("_", " ").capitalize() for metric in METRICS],
                  rotation=19, ha="right")
    ax.set_yticks(range(len(keys)), [key.title() if dimension == "language" else key for key in keys])
    for i, key in enumerate(keys):
        for j, metric in enumerate(METRICS):
            row = lookup[key, metric]
            ax.text(j, i, f'{row["correct"]}/{row["total_cases"]}\n{float(row["accuracy_all_pct"]):g}%',
                    ha="center", va="center", color="white" if values[i][j] >= 85 else NAVY, fontsize=9)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    write(fig, f"accuracy_by_{dimension}", f"Operational accuracy by {dimension}",
          "Live portal QA on 60 held-out cases. Missing outputs count in the denominator.")


def compare(models):
    fig, (ax, speed, cost) = plt.subplots(1, 3, figsize=(12, 3.6), layout="constrained",
                                         width_ratios=(2, 1.1, 1.4))
    metrics = ("category_correct", "urgency_correct", "location_correct", "department_correct", "json_compliant")
    titles = ("Category", "Urgency", "Location", "Department", "JSON")
    y = np.arange(len(metrics))
    for i, row in enumerate(models):
        n = int(row["cases"])
        bars = ax.barh(y + (i - .5) * .32, [int(row[metric]) * 100 / n for metric in metrics],
                       height=.30, color=SOURCE_COLORS[i], label=row["profile"].title())
        ax.bar_label(bars, labels=[f"{row[metric]}/{n}" for metric in metrics], padding=2, fontsize=8)
    ax.set(yticks=y, yticklabels=titles, xlim=(0, 121), xticks=TICKS, xlabel="Percent of cohort")
    ax.invert_yaxis()
    ax.legend(loc="lower left", bbox_to_anchor=(0, -.27), ncols=2, frameon=False)
    for axis, field, scale, label in ((speed, "median_request_sum_ms", 1000, "Median latency (s)"),
                                      (cost, "estimated_paid_main_call_usd_per_month", 1, "Estimated monthly USD")):
        vals = [float(row[field]) / scale for row in models]
        bars = axis.barh([r["profile"].title() for r in models], vals, color=SOURCE_COLORS[:len(models)], height=.48)
        axis.bar_label(bars, labels=[f"{v:.2f}" for v in vals], padding=3, fontsize=9)
        axis.invert_yaxis()
        axis.set(xlabel=label, xlim=(0, max(vals) * 1.27))
        frame(axis)
    frame(ax)
    write(fig, "model_comparison", "Measured fast and reasoning model profiles",
          "Paired 60-case benchmark. Cost projects 3,500 Standard-tier main calls per month.")


def repeatability(runs):
    fig, ax = plt.subplots(figsize=(9.5, 3.8), layout="constrained")
    passes = [int(row["run"]) for row in runs]
    for name, title, color, marker, shift in (
            ("format_compliant_uncached_pct", "JSON compliance", BLUE, "s", .05),
            ("triage_correct_pct", "Category, urgency and location correct", TEAL, "o", -.05)):
        ax.plot([p + shift for p in passes], [float(row[name]) for row in runs], marker=marker, color=color,
                label=title, linewidth=2, markersize=5)
    ax.set(xlabel="Pass", ylabel="Percent of 9 complaints", xticks=passes,
           yticks=(70, 80, 90, 100), ylim=(70, 103))
    ax.legend(frameon=False, loc="lower right")
    frame(ax, "y")
    write(fig, "reliability", "Repeatability of the selected model", "Ten passes over the same nine synthetic complaints. y-axis starts at 70%.")


def errors_plot(records):
    kinds = sorted({r["finding_type"] for r in records},
                   key=lambda kind: -sum(r["findings"] for r in records if r["finding_type"] == kind))
    labels = [kind.replace("_", " ").capitalize() for kind in kinds]
    by = {(r["scope"], r["finding_type"]): r["findings"] for r in records}
    fig, ax = plt.subplots(figsize=(9, 3.8), layout="constrained")
    left = np.zeros(len(kinds), dtype=int)
    for scope, title, color in (("qa_primary", "Primary QA", NAVY), ("designated_detailed", "Designated validation", TEAL)):
        values = [by.get((scope, kind), 0) for kind in kinds]
        bars = ax.barh(labels, values, left=left, color=color, label=title)
        ax.bar_label(bars, labels=[str(n) if n else "" for n in values], label_type="center", color="white")
        left += values
    ax.invert_yaxis()
    ax.set(xlabel="Logged findings", xlim=(0, max(left) * 1.12))
    ax.legend(frameon=False, loc="lower right")
    frame(ax)
    write(fig, "observed_errors", "Observed validation findings", "Multiple findings can belong to one case. Counts do not represent unique complaints.")


def render(table, totals, groups, models, reliability, errors):
    categories(table)
    distributions(table, totals)
    for dimension, data in groups.items():
        accuracy(data, dimension)
    compare(models)
    repeatability(reliability)
    errors_plot(errors)
