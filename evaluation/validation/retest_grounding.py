"""Run an isolated, free-provider wording retest on recorded unsupported reasons."""
import asyncio
import csv
import json

import httpx2

from backend.fallback_client import configured_routes, generate_chat
from backend.triage import extraction_gate, GateError
from evaluation.validation.audit import (
    detailed_observations, load_inputs, main_observations, normalize_location,
)
from evaluation.validation.run import HERE, rows
from prompts.render_prompt import build_messages

GUIDANCE = (
    "For the urgency reason, distinguish reported observations from inferences. "
    "Do not assert a blockage, restraint, confirmed exposure, prior use, or causal link merely "
    "because two conditions appear in the same report. Preserve words expressing uncertainty."
)
TARGET = HERE / "targeted_retests.csv"


async def run():
    _, raw, refs, detailed = load_inputs()
    observations = main_observations(refs) | detailed_observations(detailed)
    route = next((route for route in configured_routes() if route.provider == "openrouter"), None)
    if route is None:
        raise ValueError("No explicitly free OpenRouter route is available.")
    prior = {(row["case_id"], row["stage"]) for row in rows(TARGET)} if TARGET.exists() else set()
    fields = ("case_id", "stage", "model", "provider", "test_condition", "status", "elapsed_ms",
              "input_tokens", "output_tokens", "reasoning_tokens", "result_json", "original_prediction", "retest_reason")
    async with httpx2.AsyncClient(trust_env=False, follow_redirects=False) as http:
        with TARGET.open("a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            if not file.tell():
                writer.writeheader()
            for finding in rows(HERE / "semantic_findings.csv"):
                key, stage = finding["case_id"], finding["stage"]
                observed = observations[key]
                classification = observed["predictions"].get("classification")
                original = observed["predictions"].get(stage)
                if not classification or not original or (key, stage) in prior:
                    continue
                case = {"case_id": key, "complaint_text": raw[key]}
                prompt = build_messages(stage, {"case": case, "classification": classification})
                system, user = (msg["content"] for msg in prompt["messages"])
                result = await generate_chat(http, route, system + "\n" + GUIDANCE, user, prompt["output_schema"])
                attempt, = result.attempts
                status = result.status
                output = result.output
                if output:
                    try:
                        extraction_gate(case, classification, output)
                    except GateError as error:
                        status = str(error)
                proposal = None
                if status == "ok":
                    proposal = next(issue for issue in output["issues"] if issue["issue_id"] == output["summary_issue_id"])
                record = {"status": status}
                if proposal:
                    record.update(urgency=proposal["urgency"], location=normalize_location(proposal["location"]),
                                  reason=proposal["urgency_reason"], evidence=proposal["urgency_evidence"],
                                  updated_prediction=output)
                writer.writerow({"case_id": key, "stage": stage, "model": result.model, "provider": result.provider,
                                 "test_condition": "free fallback with a generic grounding instruction",
                                 "status": status, "elapsed_ms": attempt.elapsed_ms,
                                 "input_tokens": attempt.usage.input_tokens, "output_tokens": attempt.usage.output_tokens,
                                 "reasoning_tokens": attempt.usage.thinking_tokens,
                                 "result_json": json.dumps(record, ensure_ascii=False),
                                 "original_prediction": json.dumps(original, ensure_ascii=False),
                                 "retest_reason": proposal["urgency_reason"] if proposal else ""})
                file.flush()
                print(key, status, flush=True)
                if status in {"rate_limited", "http_401", "http_402", "http_403"}:
                    return
                await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(run())
