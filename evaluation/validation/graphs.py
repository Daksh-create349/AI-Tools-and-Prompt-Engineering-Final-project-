"""Plot the observed accuracy and matched fields from the emitted audit CSVs."""
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evaluation.validation.audit import HERE, rows

BLUE = "#183a63"
TEAL = "#1d6974"
ORANGE = "#ad5521"
GRAY = "#cbd2de"


def plot_accuracy():
    metrics = ("classification", "urgency", "location", "department", "routing", "sensitive_case")
    labels = ("Category", "Urgency", "Location", "Department", "Queue", "Sensitive flag")
    fig, axes = plt.subplots(2, 1, figsize=(9.2, 6), layout="constrained")
    fig.suptitle("Operational validation by language and synthetic ward", fontsize=15, color=BLUE)
    for ax, filename, group_key, groups in (
        (axes[0], "accuracy_by_language.csv", "language", ("english", "hindi", "hinglish")),
        (axes[1], "accuracy_by_ward.csv", "synthetic_ward", ("CW-01", "CW-02", "CW-03", "CW-04")),
    ):
        data = {(row[group_key], row["metric"]): row for row in rows(HERE / filename)}
        grid = [[float(data[group, metric]["accuracy_all_pct"]) for metric in metrics] for group in groups]
        ax.imshow(grid, cmap="Blues", vmin=50, vmax=100, aspect="auto")
        ax.set_xticks(range(len(labels)), labels)
        ax.set_yticks(range(len(groups)), [group.title() if group_key == "language" else group for group in groups])
        for i, group in enumerate(groups):
            for j, metric in enumerate(metrics):
                row = data[group, metric]
                color = "white" if grid[i][j] >= 80 else BLUE
                ax.text(j, i, f"{row['correct']}/{row['total_cases']}", color=color, ha="center", va="center")
        ax.tick_params(length=0)
    fig.savefig(HERE / "accuracy_by_group.png", dpi=180)
    plt.close(fig)


def plot_fairness():
    matched = rows(HERE / "fairness_audit.csv")
    compare = (
        ("Fixed ward · language", "language", False),
        ("Fixed language · ward", "ward", False),
        ("Ward after queue repair", "ward", True),
    )
    outcomes = (("consistent", "Consistent", TEAL), ("different", "Different", ORANGE),
                ("unavailable", "Unavailable", GRAY))
    fig, ax = plt.subplots(figsize=(8.6, 3.15), layout="constrained")
    ax.set_title("Matched synthetic field checks", loc="left", color=BLUE, weight="bold")
    for index, (title, axis, after_fix) in enumerate(compare):
        counts = Counter(
            (row["retest_verdict"] if after_fix else "") or row["verdict"]
            for row in matched if row["dimension"] == axis
        )
        left = 0
        for outcome, label, color in outcomes:
            width = counts[outcome]
            ax.barh(index, width, left=left, color=color, label=label if index == 0 else None)
            if width:
                # Keep the small stacked segments readable by spreading labels above and inside.
                y = index - .26 if width < 5 else index
                ax.text(left + width / 2, y, str(width), ha="center", va="center",
                        color="white" if width >= 5 and outcome != "unavailable" else BLUE, fontsize=8)
            left += width
    ax.set_yticks(range(len(compare)), [item[0] for item in compare])
    ax.invert_yaxis()
    ax.set_xlabel("Matched field checks, six fields per case pair")
    ax.legend(ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(0.52, -0.32))
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.savefig(HERE / "matched_fairness.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    plot_accuracy()
    plot_fairness()
