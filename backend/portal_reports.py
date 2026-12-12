"""Read-only evidence for the officer workbench."""

import csv
import json

from .model_client import MODELS, ROOT

OPERATIONS = ROOT / "evaluation/operations"
OPERATIONS_CHARTS = {
    "urgency_by_category": "Urgency by category",
    "category_distribution": "Category distribution",
    "urgency_distribution": "Urgency distribution",
    "accuracy_by_language": "Accuracy by language",
    "accuracy_by_ward": "Accuracy by ward",
    "model_comparison": "Model comparison",
    "reliability": "Reliability across ten passes",
    "observed_errors": "Observed validation findings",
}
OPERATIONS_TABLES = (
    "urgency_by_category", "urgency_totals", "case_priority", "priority_agreement", "accuracy_by_language",
    "accuracy_by_ward", "model_comparison", "reliability", "observed_errors", "source_register",
)
OPERATIONS_FILES = {*(f"{name}.png" for name in OPERATIONS_CHARTS),
                    *(f"{name}.csv" for name in OPERATIONS_TABLES)}

FAIRNESS_ROWS = """
    WITH ranked AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY case_id ORDER BY id DESC) AS n
        FROM stages WHERE stage='fairness'
    )
    SELECT r.case_id, g.language, g.ward, r.gate, r.code, r.created_at,
           json_extract(r.details_json,'$.prediction.findings') AS findings
    FROM ranked r JOIN grievances g USING(case_id) WHERE r.n=1
    ORDER BY r.id DESC
"""


def fairness_report(db, *, include_restricted=True):
    with (ROOT / "evaluation/evaluation_manifest.csv").open(encoding="utf-8-sig", newline="") as file:
        holdout = [row for row in csv.DictReader(file) if row["split"] == "held_out"]
    cases = []
    groups = {}
    rows = db.execute(FAIRNESS_ROWS if include_restricted else f"""
        SELECT visible.* FROM ({FAIRNESS_ROWS}) visible WHERE NOT EXISTS (
            SELECT 1 FROM grievances g WHERE g.case_id=visible.case_id AND g.restricted=1
        )
    """)
    for row in rows:
        case = dict(row)
        case["findings"] = json.loads(case["findings"]) if case["findings"] else []
        cases.append(case)
        key = (case["language"], case["ward"])
        group = groups.setdefault(key, {"language": key[0], "ward": key[1], "passed": 0, "review": 0, "failed": 0})
        group[case["gate"]] += 1
    return {"cases": cases, "groups": list(groups.values()),
            "planned_cases": len(holdout), "planned_groups": len({r["scenario_group_id"] for r in holdout})}


def model_report():
    with (ROOT / "evaluation/model_connection_checks.csv").open(encoding="utf-8-sig", newline="") as file:
        checks = list(csv.DictReader(file))
    return {"checks": checks, "models": [
        {"role": role, "identifier": model.identifier, "thinking_level": model.thinking_level}
        for role, model in MODELS.items()
    ]}


def operations_report():
    def records(name, fields):
        with (OPERATIONS / f"{name}.csv").open(encoding="utf-8-sig", newline="") as file:
            result = list(csv.DictReader(file))
        for row in result:
            for key, convert in fields.items():
                row[key] = convert(row[key]) if row[key] else None
        return result

    counts = dict.fromkeys(("total", "low", "medium", "high", "critical", "unavailable", "urgent"), int)
    rates = dict.fromkeys(("urgent_pct", "urgent_pct_known"), float)
    ranks = dict.fromkeys(("urgent_count_rank", "urgent_pct_rank"), int)
    chart_tables = {"category_distribution": "urgency_by_category", "urgency_distribution": "urgency_totals"}
    return {"totals": records("urgency_totals", counts | rates),
            "categories": records("urgency_by_category", counts | rates | ranks),
            "charts": [{"file": f"{key}.png", "title": title,
                        "table": f"{chart_tables.get(key, key)}.csv"}
                       for key, title in OPERATIONS_CHARTS.items()]}
