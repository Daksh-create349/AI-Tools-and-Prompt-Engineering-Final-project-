"""Assemble a versioned CityCare prompt locally without making a model call."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent
VERSION = "v1"
CONTRACTS = {
    "classification": ("case_input", "classification_output"),
    "location_urgency": ("classified_case_input", "extraction_output"),
    "sensitive_case": ("classified_case_input", "sensitivity_output"),
    "fairness": ("fairness_input", "fairness_output"),
    "reply": ("reply_input", "reply_output"),
    "main": ("case_input", "main_output"),
}


def select_contract(catalog, definition):
    definitions = catalog["$defs"]
    selected = {}

    def include_references(value):
        if isinstance(value, dict):
            if "$ref" in value:
                include_definition(value["$ref"].removeprefix("#/$defs/"))
            for child in value.values():
                include_references(child)
        elif isinstance(value, list):
            for child in value:
                include_references(child)

    def include_definition(name):
        if name not in selected:
            selected[name] = definitions[name]
            include_references(definitions[name])

    include_definition(definition)
    return {
        "$schema": catalog["$schema"],
        "$ref": f"#/$defs/{definition}",
        "$defs": selected,
    }


def build_messages(stage, payload, *, version=VERSION):
    if not isinstance(payload, dict):
        raise ValueError("Stage input must be a JSON object.")
    if version != VERSION and (stage != "main" or version not in {"v2", "v3"}):
        raise ValueError("This prompt version is available only for main triage.")
    directory = PROMPT_DIR / version
    catalog = json.loads((PROMPT_DIR / VERSION / "contracts.schema.json").read_text(encoding="utf-8"))
    in_def, out_def = CONTRACTS[stage]
    input_schema = select_contract(catalog, in_def)
    output_schema = select_contract(catalog, out_def)
    template = (directory / f"{stage}.md").read_text(encoding="utf-8")
    policy_digest = None
    if "[CATEGORY_RULES_JSON]" in template:
        policy = (PROMPT_DIR.parent / "data" / "routing_rules.csv").read_bytes()
        policy_digest = hashlib.sha256(policy).hexdigest()
        rules = csv.DictReader(io.StringIO(policy.decode("utf-8-sig"), newline=""))
        safe_rules = [
            {"category_code": row["category_code"], "classification_rule": row["classification_rule"]}
            for row in rules
        ]
        template = template.replace("[CATEGORY_RULES_JSON]", json.dumps(safe_rules, ensure_ascii=False))

    # Substitute trusted resources first. Keep runtime values out of the system message.
    template = template.replace("[INPUT_JSON]", "the runtime JSON in the separate user message")
    template = template.replace("[OUTPUT_SCHEMA_JSON]", json.dumps(output_schema, ensure_ascii=False))
    return {
        "version": version,
        "stage": stage,
        "category_policy_sha256": policy_digest,
        "input_schema": input_schema,
        "output_schema": output_schema,
        "messages": [
            {"role": "system", "content": template},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, allow_nan=False)},
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=CONTRACTS)
    parser.add_argument("--version", choices=("v1", "v2", "v3"), default=VERSION)
    args = parser.parse_args()
    try:
        payload = json.load(sys.stdin)
        rendered = build_messages(args.stage, payload, version=args.version)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(rendered, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
