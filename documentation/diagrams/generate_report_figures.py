from pathlib import Path
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon

root = Path(__file__).resolve().parents[2]
output = root / "documentation/diagrams"
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": "#14233a", "axes.labelcolor": "#14233a"})

fig, ax = plt.subplots(figsize=(9.4,2.75))
ax.set(xlim=(0,10), ylim=(0,3))
ax.axis("off")
blocks = [
    (1.2, "Synthetic\nintake", "Validate input"),
    (3.7, "Classify and\nextract", "Quote the complaint"),
    (6.2, "Fairness and\nformat", "Check or hold"),
    (8.7, "Route and\nreview draft", "Approve exact version"),
]
for i, (x, title, sub) in enumerate(blocks):
    y = 1.72
    if i == 2:
        vertices = [(x,y+.74),(x+1.15,y),(x,y-.74),(x-1.15,y)]
        shape = Polygon(vertices,facecolor="#eff3fa",edgecolor="#334d72",linewidth=1.2)
    else:
        shape = FancyBboxPatch((x-.99,y-.51),1.98,1.02,boxstyle="round,pad=.06,rounding_size=.05",
                              facecolor="#e7eff9" if i in (0,3) else "#f4f7fa", edgecolor="#334d72",linewidth=1.2)
    ax.add_patch(shape)
    ax.text(x,y+.02,title,ha="center",va="center",fontweight="bold",fontsize=10.1)
    ax.text(x,.58,sub,ha="center",fontsize=8.4)
    if i < 3:
        ax.add_patch(FancyArrowPatch((x+1.065,y),(x+1.42,y),arrowstyle="-|>",mutation_scale=13,
                                    linewidth=1.25,color="#334d72"))
ax.text(5,.12,"Human checkpoints: unresolved evidence, sensitive escalation and final approval.",
        ha="center",fontsize=8.4,color="#344458")
fig.subplots_adjust(left=.017,right=.985,bottom=.03,top=.97)
fig.savefig(output/"report_workflow.png",dpi=235,facecolor="white",bbox_inches="tight",pad_inches=.07)
plt.close(fig)

with (root / "evaluation/operations/urgency_by_category.csv").open(encoding="utf-8-sig") as file:
    rows = list(csv.DictReader(file))
codes = ("sewer_overflow_or_blockage","missed_waste_collection","storm_drain_blockage")
ref = {r["category_code"]:r for r in rows if r["source"] == "reference"}
labels = ("Sewer overflow / blockage","Missed waste collection","Storm drain blockage")
fig, ax = plt.subplots(figsize=(9.1,2.05))
order = [ref[k] for k in codes]
bars=ax.barh(labels,[int(r["urgent"]) for r in order],height=.55,color=["#234876","#42709d","#42709d"])
ax.bar_label(bars,labels=[f'{r["urgent"]} of {r["total"]}   ({float(r["urgent_pct"]):g}%)' for r in order],
             padding=6,fontsize=9.5,color="#18273d")
ax.set(xlim=(0,8.2),xticks=range(7),xlabel="High or critical complaints")
ax.invert_yaxis()
ax.set_axisbelow(True)
ax.grid(axis="x",color="#e1e7ef",linewidth=.75)
ax.spines[["top","right","left","bottom"]].set_visible(False)
ax.tick_params(length=0,labelsize=9.5)
fig.tight_layout(pad=.3)
fig.savefig(output/"report_urgency.png",dpi=240,facecolor="white",bbox_inches="tight",pad_inches=.08)
plt.close(fig)

fig, ax = plt.subplots(figsize=(9.4, 4.85))
ax.set(xlim=(0, 12), ylim=(0, 6.55))
ax.axis("off")

def architecture_box(x, y, width, height, title, detail, fill):
    ax.add_patch(FancyBboxPatch(
        (x, y), width, height, boxstyle="round,pad=.03,rounding_size=.06",
        facecolor=fill, edgecolor="#365374", linewidth=1.1,
    ))
    ax.text(x + .19, y + height - .28, title, fontsize=10.5, fontweight="bold", va="top")
    ax.text(x + .19, y + height - .65, detail, fontsize=9.1, linespacing=1.27, va="top")

def architecture_link(start, end, style="-|>", dashed=False):
    ax.add_patch(FancyArrowPatch(
        start, end, arrowstyle=style, mutation_scale=14,
        linewidth=1.15, linestyle="--" if dashed else "-", color="#365374",
    ))

architecture_box(.21, 4.87, 3.23, 1.39, "React frontend",
                 "Residents submit and track.\nOfficers amend or release.", "#e8f0fa")
architecture_box(4.30, 4.87, 3.47, 1.39, "FastAPI backend",
                 "Validates, runs the chain, routes\nand records revision decisions.", "#e8f0fa")
architecture_box(8.63, 4.87, 3.15, 1.39, "Model provider",
                 "Returns structured fields\nfrom synthetic case text.", "#f7f8fa")
architecture_box(4.30, 2.66, 3.47, 1.38, "SQLite",
                 "Tickets, evidence, route and\ndraft revisions, audit events.", "#eef3f7")
architecture_box(.21, .44, 3.23, 1.38, "Local reference CSVs",
                 "Frozen labels and scenario\nmanifest for scoring.", "#f7f8fa")
architecture_box(4.30, .44, 3.47, 1.38, "Offline evaluation",
                 "Compare outputs, measure\nfairness and repeatability.", "#f7f8fa")
architecture_link((3.48, 5.56), (4.26, 5.56), "<|-|>")
architecture_link((7.82, 5.56), (8.59, 5.56), "<|-|>")
architecture_link((6.03, 4.83), (6.03, 4.08), "<|-|>")
architecture_link((6.03, 2.61), (6.03, 1.86), dashed=True)
architecture_link((3.48, 1.11), (4.26, 1.11), dashed=True)
ax.text(8.70, 3.63, "Data boundary", fontsize=10.5, fontweight="bold", va="top")
ax.text(8.70, 3.23, "Reference labels and approval\nrecords stay local.", fontsize=9.1,
        linespacing=1.27, va="top", color="#344458")
architecture_link((8.76, 1.12), (9.30, 1.12), dashed=True)
ax.text(9.46, 1.12, "Evaluation only", fontsize=9.1, va="center", color="#344458")
fig.subplots_adjust(left=.011, right=.989, bottom=.025, top=.974)
fig.savefig(output / "report_architecture.png", dpi=235, facecolor="white",
            bbox_inches="tight", pad_inches=.07)
plt.close(fig)
