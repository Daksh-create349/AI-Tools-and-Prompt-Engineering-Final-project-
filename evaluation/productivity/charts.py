"""Visualize paired evidence and the observed draft checkpoints."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evaluation.productivity.build import HERE

NAVY = "#1a3653"
TEAL = "#23817e"
ORANGE = "#b17a39"
RED = "#a0424a"
GRAY = "#dfe7ef"


def frame(ax, *, axis="x"):
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis=axis, color=GRAY, linewidth=.8)
    ax.tick_params(length=0)


def save(fig, name, title):
    fig.suptitle(title, x=.02, ha="left", color=NAVY, fontsize=14, weight="bold")
    fig.savefig(HERE / f"{name}.png", dpi=170, bbox_inches="tight", pad_inches=.18, facecolor="white")
    plt.close(fig)


def time_chart(cases, timing):
    fig, (paired, interim) = plt.subplots(1, 2, figsize=(10.6, 3.7), layout="constrained")
    paired.set_title("End-to-end through human approval", loc="left", fontsize=10, weight="bold")
    totals = {r["measure"]: r for r in timing}
    manual = totals["paired_manual_e2e_ms"]
    assisted = totals["paired_ai_e2e_ms"]
    if manual["observations"]:
        values = [row["mean_ms"] / 1000 for row in (manual, assisted)]
        bars = paired.barh(["Manual", "AI-assisted"], values, color=[NAVY, TEAL], height=.52)
        paired.bar_label(bars, labels=[f"{value:.1f} s" for value in values], padding=4)
        paired.set(xlabel=f"Mean seconds per complaint · {manual['observations']} matched cases",
                   xlim=(0, max(values)*1.25))
        paired.invert_yaxis()
        frame(paired)
    else:
        paired.axis("off")
        paired.text(.04, .70, "0 of 30 paired cases", transform=paired.transAxes, fontsize=15, color=NAVY)
        paired.text(.04, .52, f"Manual approvals timed: {totals['manual_e2e_ms']['observations']} of {len(cases)}",
                    transform=paired.transAxes, fontsize=10)
        paired.text(.04, .40, f"AI-assisted approvals timed: {totals['ai_e2e_ms']['observations']} of {len(cases)}",
                    transform=paired.transAxes, fontsize=10)
        paired.text(.04, .24, "Time saved and % improvement are unmeasured.", transform=paired.transAxes, fontsize=9)
    interim.set_title("Observed AI processing up to first checkpoint", loc="left", fontsize=10, weight="bold")
    for i, (key, color) in enumerate((("draft_ready", TEAL), ("manual_hold", ORANGE)), 1):
        values = sorted(row["ai_automated_ms"] / 1000 for row in cases if row["ai_checkpoint"] == key)
        offsets = [((j % 5) - 2) * .035 for j in range(len(values))]
        interim.scatter(values, [i + off for off in offsets], s=37, color=color, alpha=.8)
        interim.text(.99, i - .20, f"n = {len(values)}", va="center", ha="right",
                     transform=interim.get_yaxis_transform(), fontsize=9, color=NAVY)
    interim.set(yticks=[1, 2], yticklabels=["Draft ready", "Manual hold"], ylim=(2.5, .5),
                xlabel="Seconds from processing start")
    frame(interim)
    save(fig, "before_after_time", "Productivity timing on the same 30 complaints")


def quality_chart(quality, pairs):
    metrics = ("classification", "urgency", "routing", "response_quality")
    labels = ["Classification", "Urgency", "Routing", "Response quality"]
    fig, (final, draft) = plt.subplots(1, 2, figsize=(10.6, 3.8), layout="constrained")
    final.set_title("Final artifacts scored on the same rubric", loc="left", fontsize=10, weight="bold")
    paired = {r["criterion"]: r for r in pairs}
    if any(paired[metric]["usable_pairs"] for metric in metrics):
        active = [(key, label) for key, label in zip(metrics, labels, strict=True) if paired[key]["usable_pairs"]]
        for offset, name, color, field in ((-.18, "Manual", NAVY, "manual_mean"),
                                            (.18, "AI-assisted", TEAL, "assisted_mean")):
            final.barh([i + offset for i in range(len(active))], [paired[key][field] for key, _ in active],
                       height=.32, color=color, label=name)
        final.set(yticks=range(len(active)), yticklabels=[f"{label} (n={paired[key]['usable_pairs']})"
                  for key, label in active], xlim=(0, 2.1), xlabel="Mean score out of 2")
        final.invert_yaxis()
        final.legend(frameon=False)
        frame(final)
    else:
        final.axis("off")
        final.text(.04, .70, "0 of 30 final-artifact pairs", transform=final.transAxes, fontsize=15, color=NAVY)
        final.text(.04, .52, "No paired final scores are available.",
                   transform=final.transAxes, fontsize=9)
        final.text(.04, .38, "Quality differences are unmeasured.", transform=final.transAxes, fontsize=9)

    lookup = {r["criterion"]: r for r in quality if r["condition"] == "ai_draft_second_pass"}
    draft.set_title("Observed AI drafts · provisional second pass", loc="left", fontsize=10, weight="bold")
    left = [0] * len(metrics)
    for field, color, label in (("full_credit", TEAL, "2"), ("partial_credit", ORANGE, "1"),
                                ("zero_credit", RED, "0"), ("unscorable", GRAY, "U")):
        counts = [lookup[key][field] for key in metrics]
        bars = draft.barh(labels, counts, left=left, height=.55, color=color, label=label)
        draft.bar_label(bars, labels=[str(count) if count else "" for count in counts], label_type="center",
                        color=NAVY if field == "unscorable" else "white", fontsize=9)
        left = [count + start for count, start in zip(counts, left, strict=True)]
    draft.set(xlim=(0, 30.1), xlabel="Complaints · U means unverifiable")
    draft.invert_yaxis()
    draft.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(.5, -.24))
    frame(draft)
    save(fig, "before_after_quality", "Rubric quality on the 30 designated complaints")


def render(cases, timing, quality, pairs):
    time_chart(cases, timing)
    quality_chart(quality, pairs)
