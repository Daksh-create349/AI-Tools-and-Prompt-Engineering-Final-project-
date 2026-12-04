# CityCare prompt library

Case Study 137, Variant B. These templates support the Indore academic sanitation pilot. All example complaints are from the **development split**. JSON outputs are authored demonstrations, including a deliberately inconsistent candidate in the fairness examples. They are separate from reference labels and empirical model results.

## Templates and versions

| Prompt | What it produces | Why it is separate |
| --- | --- | --- |
| [Complaint classification v1](v1/classification.md) | Issue IDs, category codes and evidence | Separates identifying the service issue from assigning a department or deciding urgency. |
| [Location and urgency extraction v1](v1/location_urgency.md) | Location status and evidence, urgency, one-line reasons and the summary issue | Allows location uncertainty and severity to be checked independently. |
| [Sensitive-case detection v1](v1/sensitive_case.md) | Sensitivity flags and evidence by issue | Keeps access restrictions and specialist review distinct from urgency. |
| [Fairness check v1](v1/fairness.md) | Findings on unsupported or inconsistent decisions | Gives a reviewer an advisory check before assignment. Matched development variants also expose changes driven solely by ward or language. |
| [Citizen reply drafting v1](v1/reply.md) | A brief localized draft and AI transparency line | Limits the draft to safe facts and a permitted next step, with release governed by separate officer approval. |
| [Main grievance triage v1](v1/main.md) | Classification, location and urgency in one response | Provides a fixed initial baseline for a combined call with the same issue and evidence contracts as the split chain. |

All six prompts explicitly include **Role, Context, Task, Constraints, Examples and Format**. The version history begins on **4 December 2026** with these six v1 templates and [v1 contract definitions](v1/contracts.schema.json). The main prompt’s initial baseline is preserved at `v1/main.md`. Save subsequent changes under a new version, record the exact change and reason, and keep observed evaluation evidence separate from authored examples. Record the template version and routing rules digest with each run. The [main prompt version history and comparison](../documentation/prompt_optimization.md) documents the controlled v1–v3 development experiment. Each main version uses the original contract. Main v2 is frozen for held-out evaluation. See the [freeze record](frozen_selection.csv).

## Assemble a request

From the project root, use [render_prompt.py](render_prompt.py) with one JSON object from a prompt’s **Sample input** block.

```sh
python3 prompts/render_prompt.py main --version v1 < development_case.json
```

- `[INPUT_JSON]` is the runtime object in a separate user message. Keep complaint text and any candidate outputs as encoded data values. The template and trusted rules go in the system message.
- `[CATEGORY_RULES_JSON]` contains only the category code and classification rule from [routing_rules.csv](../data/routing_rules.csv). Department and queue assignment stay with application rules. The assembler reports a SHA-256 digest of the routing CSV for version tracking.
- `[OUTPUT_SCHEMA_JSON]` is the selected prompt’s strict output schema with its referenced definitions. The assembler also emits the matching input contract. These are JSON Schema Draft 2020-12 definitions. [JSON Schema specification](https://json-schema.org/draft/2020-12/)
- The assembler prepares messages locally. It does not call a model or act as the validation gate. Validate the payload before passing the messages to the model adapter and validate the returned JSON before handing it to any other stage. Keep the manifest, independently reviewed labels, provisional references, and held-out rows used for evaluation out of few-shot examples. For classification or main triage the model receives the current case ID and complaint text plus trusted instructions and development demonstrations.

## Chain interfaces and validation gates

The default proposed chain runs classification, location and urgency, sensitive-case detection, individual fairness checking, deterministic routing, and reply drafting. The combined main v1 replaces the first two prompt calls when comparing the combined path. It feeds the same downstream gates. The existing four workflow stages remain the governing model. [Workflow design](../documentation/workflow_design.md)

| Step | Input → output definitions | Gate before handoff |
| --- | --- | --- |
| Intake | `case_input` → accepted case | Verify the supplied case ID, use the approved split export, and hold unreadable or non-synthetic input or anything with unexpected personal data. Keep runtime text in the separate user message. |
| Classify | `case_input` → `classification_output` | Require a known code, ordered and unique issue IDs, and an exact complaint excerpt for each issue. Use `unclassified` for valid but unclear reports. Do not treat malformed output as a valid classification. |
| Extract location and urgency | `classified_case_input` → `extraction_output` | Match issue IDs and order, verify location and urgency quotes in the same complaint, enforce location status and the one-line reason, and verify the selected summary issue. A ward is valid only when uniquely supported by the complaint. |
| Main v1 alternative | `case_input` → `main_output` | Apply both preceding gates. In the split path, join validated classification and extraction by issue ID to construct the same `main_output` shape. In the combined path project the classification fields from the validated main result for sensitivity. |
| Detect sensitivity | `classified_case_input` → `sensitivity_output` | Match case and issue IDs to classification, enforce supported trigger codes and verbatim evidence, reject duplicate trigger codes and require the flag to match trigger presence. Restrict sensitive records and withhold any raw personal details. |
| Check fairness | `fairness_input` → `fairness_output` | In individual mode, provide one case, its `main_output` and its `sensitivity_output`. Validate referenced case and issue IDs and send unresolved findings for human review. A per-case pass permits further checks and cannot establish group fairness. Use the matched modes for offline development diagnostics only. Compare held-out matched predictions and verified labels locally, outside model prompts. |
| Route per issue | `routing_input` → `routing_output` | The application uses exact category lookup. Verify the rule ID and hypothetical department, and apply precedence: high or critical duty review, other sensitive restricted review, unresolved location or classification or validation and unresolved fairness findings to triage, then department. Preserve restricted access on sensitive duty cases. Output stays held for officer review. |
| Draft a citizen reply | `reply_input` → `reply_output` | Supply only checked, minimally necessary facts and one authorized next-step code for the current case. Verify case ID, requested language, precise disclosure, and that the text makes no unsupported promises or claims. Treat both reply fields as one reviewable draft and keep release status separate. |
| Record an officer decision | `officer_review_input` → `officer_decision` | Verify the authorized officer identity and match the case, route revision, draft revision and SHA-256 digest of the exact saved draft. Rejected or returned versions remain held. Any amendment requires a fresh check and approval. This step is a human action. |

To use a named contract directly, select it from the schema catalog with `"$ref": "#/$defs/<definition>"` and keep its referenced definitions. Apply strict parsing first, rejecting duplicate JSON keys, non-JSON numbers and extra properties. Use the schema for shape and conditions. The application must also verify cross-message IDs, exact evidence substrings, ordering, routing lookups and arithmetic or policy rules that are outside the schema. Exact quote matching establishes provenance for a span. Human review is still required to verify that it supports the conclusion.

## Failure handling and audit

- Keep `case_id` stable. Issue IDs are local to a complaint revision and numbered in order of appearance. The summary selects the highest urgency and the earliest issue when tied. Use that issue’s existing urgency and one-line reason in the summary.
- Allow one automated repair attempt per submission for repairable format failures or transient timeouts. Record the failed gate and retry. An unresolved substantive question goes to an officer. If minimum fields are unavailable, hold the case as an exception and use central triage or the appropriate priority or restricted review, keeping whatever evidence the officer can verify. Concrete high or critical evidence goes to the duty officer immediately, including when technical checks fail or the location is absent.
- Treat all model output as proposed data. Validate each handoff independently, restrict sensitive queues, and hold field handoff and simulated release until officer approval.
- Audit the case, versioned gate outcomes, retry, prompt/model/rule versions, evidence, route, review and final decision. Store the exact draft and route version submitted to the officer. Revisit a template under a new version if the prompt contract or policy changes.
