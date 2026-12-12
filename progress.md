# CityCare Portal progress

## 4 December 2026 — Initialization

- Read the supplied Case Study 137, Variant B, and mapped its objectives, outcomes, deliverables and conduct rules in [requirements.md](requirements.md).
- Recorded the Indore pilot scope, 3,500 grievances per month, synthetic sanitation inputs and urgency with a one-line reason.
- SET-01: Created the seven project folders and the local FastAPI, SQLite and Vite scaffold. The SQLite startup test and TypeScript/Vite production build passed. A 390-pixel Brave browser check confirmed the live API and database status through the Vite proxy, the unavailable state, and the absence of horizontal overflow. See [README.md](README.md) for the startup and check commands.
- DES-01: Authored and reviewed the editable problem canvas. The [final canvas](documentation/submission/CityCare_Problem_Canvas.docx) is included in the submission documents.
- Kept the later work items deferred. For each item, add its dated evidence path and observed result before marking it done.
- AI-use disclosure log (RAI-02): OpenAI Codex assisted with reading the brief, drafting the canvas and trackers, creating the scaffold and running setup checks.

## 4 December 2026 — Routing policy

- DES-03: Defined ten sanitation categories and an unclassified fallback in [routing_rules.csv](data/routing_rules.csv). Each code has a single hypothetical service owner.
- Documented [classification, urgency and escalation rules](documentation/routing_policy.md), including one-line reasons, missing locations, unsupported details, ambiguity, sensitive cases and officer approval.
- Checked the CSV structure, unique identifiers and complete field mappings. Reviewed the precedence for a critical report with no location, a sensitive case with low urgency, and an ambiguous complaint needing clarification.
- AI-use disclosure log (RAI-02): OpenAI Codex assisted with taxonomy and policy drafting and CSV verification.

## 4 December 2026 — Synthetic multilingual dataset

- IMP-01: Created [360 raw complaints](data/raw_grievances.csv), [provisional references](evaluation/provisional_reference_labels.csv), a [split manifest](evaluation/evaluation_manifest.csv) and [dataset information](data/dataset_information.csv). Each language has 120 cases and each synthetic ward has 90.
- Built 30 matched scenario groups with 12 variants each. The split keeps groups intact across 72 development and 288 held-out cases. The manifest selects 30 detailed validation cases from the holdout.
- Verified ID joins, required fields, normalized duplicates, split isolation, subgroup balance, matched pairs, label codes, urgency-reason format, location evidence and routing precedence using [dataset_tools.py](evaluation/dataset_tools.py). Confirmed the blind export has empty label fields and the model-input export only carries IDs and complaint text.
- The [blind review guide](documentation/dataset_review.md) explains how to assign labels independently and reconcile them before evaluation. Semantic label verification remains pending.
- AI-use disclosure log (RAI-02): OpenAI Codex authored the invented scenario text and provisional labels and checked dataset structure. No evaluation model was run or sent reference labels.

## 4 December 2026 — Workflow and system architecture

- DES-02: Completed the four-stage [workflow and system architecture](documentation/workflow_design.md), with Mermaid source, SVG and high-resolution PNG exports for both diagrams.
- Documented the rationale for each stage and officer checkpoint, including a single controlled retry per submission, priority escalation, deterministic queue precedence, version-specific approval and audit records.
- Rendered and visually inspected both diagrams. Checked the SVG labels and PNG files against the Mermaid sources. The architecture identifies the active health-check scaffold and the planned case-processing components.
- AI-use disclosure log (RAI-02): OpenAI Codex drafted the diagrams and design notes and verified the exports.

## 4 December 2026 — Prompt library v1

- PRM-01: Created six reusable templates in the [prompt library](prompts/README.md), including the preserved [main triage v1](prompts/v1/main.md). Every template contains the six prompt building blocks and English, Hindi and Hinglish development demonstrations.
- PRM-02 and CHN-01: Added [strict JSON contracts](prompts/v1/contracts.schema.json) and documented interface gates, fallback, one controlled retry, deterministic routing and officer approval. Model messages keep per-case input separate from trusted template content.
- Validated 21 authored input/output pairs against their schemas. Confirmed the example IDs are from the development split, verified 50 example evidence snippets against complaint text, and checked rejection of extra keys, multiline reasons and premature release. Verification covered contract shape and provenance. Model evaluation remains pending.
- AI-use disclosure log (RAI-02): OpenAI Codex authored the templates and illustrative outputs and verified them locally. No evaluation API was called.

## 4 December 2026 — Free-tier model integration

- CHN-02: Pinned `gemini-3.1-flash-lite` (minimal thinking) for the fast role and `gemini-3.5-flash-lite` (high thinking) for the reasoning role. Verified the identifiers, token limits, current pricing, privacy terms, schema support and project-specific quota policy in the [integration guide](documentation/model_integration.md).
- Added the [Gemini client](backend/model_client.py), [.env.example](.env.example), and [resumable batch CLI](evaluation/model_batch.py) with structured response validation, request timing, provider-reported usage, one bounded retry, quota pauses, redacted errors and CSV exports.
- After the project’s unbilled Free tier was confirmed, both pinned configurations passed live neutral JSON checks and main v1 schema and evidence checks on development case `CCG-0045`. The [connection checks CSV](evaluation/model_connection_checks.csv) records timings, reported token counts and earlier 503 and timeout failures for Gemini 3.8 Flash and Gemini 3.6 Flash. These are integration checks. Accuracy comparison is still pending.
- Seven local tests passed, including request configuration, strict response parsing, timeouts, quota handling, the billing confirmation guard and checkpoint resume.
- AI-use disclosure log (RAI-02): OpenAI Codex implemented and tested the integration. The Gemini configurations received neutral probes and one invented development complaint for main v1. The private reference files and held-out cases remained local. The user confirmed the project has Cloud Billing disabled before generation.

## 4 December 2026 — FastAPI workflow and officer review

- IMP-02: Implemented the split v1 workflow using both selectable Gemini configurations, strict input and output contracts, evidence checks, CSV routing and SQLite audit history. Automated processing shares one repair retry per case and hands unresolved cases to an officer. A supported priority signal can escalate before later checks complete.
- Added [FastAPI endpoints](documentation/backend_api.md) for individual and resumable batch processing, ticket tracking, manual assessment, draft editing, officer approval/rejection/return, operational analytics and six CSV exports. Officer decisions verify the current ticket version, route revision and draft hash. A private local officer credential is configured.
- All 16 software tests passed. A separate live FastAPI smoke with the fast model used development case `CCG-0045` and a temporary SQLite database. It passed seven gates, saved a draft, and stopped at `awaiting_review` with field handoff held. The project database was initialized and its health and authenticated analytics endpoints were verified.
- AI-use disclosure log (RAI-02): Codex implemented and tested the workflow. The smoke sent one invented development complaint to Gemini. Automated software tests used model doubles. Held-out evaluation and human approvals for the submitted case study remain pending.

## 4 December 2026 — Resident portal and officer workbench

- UI-01: Built the responsive [CityCare web portal](documentation/portal_frontend.md) with public submission and private tracking, plus officer dashboard, searchable ticket queue, review and versioned decisions, CSV batch processing, model comparison, fairness audit, urgency analytics and decision logs.
- Added FastAPI receipt-based public tracking, authenticated report endpoints, server-side ticket and decision filters, and CSV export. The portal uses current SQLite data and recorded model evidence. The held-out comparison and matched fairness audit are shown as pending.
- The production frontend build and 17 backend software tests passed. Browser tests against a real FastAPI server with temporary SQLite and a model double covered the resident/officer flow, approval visibility, pagination, CSV upload and download, reports, and 1,440 px and 375 px layouts. Additional browser checks passed at 320 px.
- A separate live browser smoke processed one invented development complaint through Gemini. Classification recovered from HTTP 503 on the allowed retry, then all seven pre-review gates passed. The draft awaited officer review. Browser test records stayed in temporary databases.
- AI-use disclosure log (RAI-02): Codex implemented and verified the frontend and API additions. The prototype uses a credited photograph of Rajwada Palace and no government seal.

## 4 December 2026 — Manual evaluation preparation

- VAL-01: Prepared a 60-case blind reference CSV, balanced at five held-out complaints per language–ward cell and covering all 24 held-out scenario groups. The template contains only IDs, raw complaint text and blank annotation fields.
- VAL-02 and IMPROVE-01: Prepared the separate 30-case timed baseline using the detailed holdout subset, plus a six-dimension rubric and a blank paired scorecard. The 60 blind reference IDs and 30 timed IDs are disjoint.
- Delivered the [offline review and timing protocol](documentation/manual_evaluation.md). Browser checks verified reveal-on-start, pause/resume, export and reload, blank blind mode and zero network requests. Verified the cohort sizes, split membership, balance and blank answer/timing columns. Temporary software-test entries were kept outside project evaluation data.
- AI-use disclosure log (RAI-02): Codex prepared the offline tool, formats and rubric. Human timings, annotations and decisions remain unrecorded. The inference pipeline and provisional reference labels remain separate from the new human work files.

## 4 December 2026 — AI-authored evaluation review aid

- Prepared candidate labels, evidence, urgency reasons and routing for all 60 blind-cohort cases from the raw complaints and routing policy. Prepared separate worked assessments and localized citizen draft replies for the 30 productivity-cohort cases.
- Checked matching cohort IDs, example text, quoted evidence, urgency reason format, and explicit AI authorship. Neither provisional answers nor previous model predictions were used. No benchmark or inference batch was run.
- The assistant outputs are unverified review aids. The original 60-case reference sheet, 30-case timed baseline and scoring sheet remain blank. No human timing, adjudication, approval or decision has been recorded. See the [evaluation protocol](documentation/manual_evaluation.md#optional-ai-authored-review-aid) for separation and use.

## 4 December 2026 — Controlled main prompt optimization

- Tested the preserved main v1 prompt and two single-change iterations on the same 18 development grievances with live Gemini 3.1 Flash-Lite. v2 revised only the urgency rubric. v3 added only six multilingual examples to v2. All 54 calls returned valid JSON on the first request.
- Classification and JSON compliance were 18/18 for every version. Urgency was 12/18 for v1, 14/18 for v2 and 13/18 for v3. Mean triage quality was 4.000, 3.944 and 3.944 out of 4. Median request times were 5.00 s, 1.48 s and 1.42 s.
- Froze main v2 before any held-out inference. Preserved the [raw calls](evaluation/prompt_optimization/raw_results.csv), [per-case scores](evaluation/prompt_optimization/case_measurements.csv), [improvement log](evaluation/prompt_optimization/improvement_log.csv), graphs and [version history with reflection](documentation/prompt_optimization.md). The [freeze record](prompts/frozen_selection.csv) pins the selected template, schema, routing policy and run evidence.
- Checked the prompt diffs, development provenance, schemas and verbatim evidence for all examples. The 17 backend software tests passed. OpenAI Codex prepared the variants, ran the controlled experiment and scored saved provider responses locally. Only the development complaint text, its ID and the trusted prompt were sent in model requests.

## 4 December 2026 — Fast versus reasoning benchmark preparation

- CHN-02: Prepared the frozen-v2 paired runner, reference sign-off gate, local scoring, cost projection and graph generation for 60 held-out cases. The fixed cohort covers 24 groups and balances language and ward. No human reference export was available, so the held-out run did not start.
- Both pinned models passed a live matched three-case development preflight. An initial probe detected cached input on the fast model. The cache-controlled six-call run reported no nonzero cached tokens. Median request time was 1.79 s fast and 4.81 s reasoning. The three-case main-call projections are $4.26 and $16.97 per 3,500 at Standard pricing. Free-tier API expenditure was $0.00. See the [benchmark protocol and evidence](documentation/model_benchmark.md).
- AI-use disclosure log (RAI-02): Codex prepared the benchmarking tools and ran the development probes. No held-out predictions, human labels or final model decision were recorded.

## 4 December 2026 — AI policy review of held-out labels

- Completed the [60-case AI policy review](evaluation/manual/ai_policy_review_60.csv) against original complaints and the CityCare policy. Verified case IDs, exact excerpts, ward and site evidence, deterministic routing and label alignment across 24 matched families.
- Confirmed agreement with the provisional table on six decision fields for 59 cases. Recorded CCG-0242 as critical and sensitive because pedestrians are stepping into moving traffic. Preserved the provisional high and non-sensitive interpretation for adjudication.
- Codex performed the review. The blind reference form and original provisional table were preserved.

## 4 December 2026 — Owner approval and completed held-out benchmark

- Recorded the project owner's approval for all 60 AI-assisted reference rows. The [approval and reference freeze](evaluation/benchmark/reference_freeze.csv) preserves authorship and pins the [completed reference export](evaluation/benchmark/approved_reference_60.csv) with its original 15 annotation fields.
- CHN-02: Completed both live Gemini conditions against frozen main v2 on the same 60 held-out cases. Verified all 120 case slots and 127 API attempts against the schema, provider responses, prompt hashes and token-based cost calculations. No attempt reported cached tokens.
- Selected Gemini 3.1 Flash-Lite with minimal thinking for main v2 triage. Fast matched 56/60 urgency labels with 1/30 priority misses. Reasoning matched 50/60 with 6/30 priority misses. Median times were 1.46 s and 6.04 s. Observed Free-tier spend was $0 for both. The Standard main-triage projections are $4.26 and $19.70 per 3,500 cases.
- Saved the [detailed report and graphs](documentation/model_benchmark.md), [raw attempt CSV](evaluation/benchmark/heldout_attempts.csv), [case scores](evaluation/benchmark/case_scores.csv) and [language, ward and scenario breakdowns](evaluation/benchmark/slice_scores.csv). The reasoning profile had two terminal HTTP 503 failures after one retry each, and both are included in the full-cohort denominators.
- AI-use disclosure log (RAI-02): Codex recorded the owner's approval, ran both configurations and scored saved responses. The benchmark transmitted only held-out synthetic complaint text and IDs alongside trusted prompt instructions. Reference labels stayed local.

## 4 December 2026 — Live portal workflow QA

- IMP-03: Processed 66 synthetic grievances through the normal FastAPI intake and operational split chain with live Gemini 3.1 Flash-Lite. All cases reached officer review. The queue contains 62 reviewable drafts and four manual holds. The dataset includes 22 cases per language and three reports with entirely missing locations.
- Tightened the model's reply output contract to the approved localized wording and recovered six earlier draft wording holds without rerunning their routes. Fixed the disclosure for officer-entered wording and added validated evidence to the officer review panel and assessment editor.
- Recorded 341 provider attempts and 469 validation results. The four current manual holds are two provider rate limits, one unsupported extraction and one fairness review. The [QA guide](documentation/workflow_qa.md) includes the queue and [processed complaints](evaluation/workflow_qa/processed_grievances.csv), [decision logs](evaluation/workflow_qa/decision_logs.csv) and [officer reviews](evaluation/workflow_qa/officer_reviews.csv).
- Passed 21 backend tests, the production frontend build, browser workflow fixtures and a read-only live officer browser check. Malformed JSON, fabricated evidence, API failures, retry limits, missing location and all officer decisions were exercised against fixtures. The live queue contains zero finalized replies and no officer decisions. Codex did not record human decisions.
- AI-use disclosure log (RAI-02): Codex ran the live operational QA and fixed the software issues. The APIs received synthetic complaint inputs and workflow prompts. Officer judgment, edits and final release remain manual.

## Phase boundary

The main prompt development comparison and 60-case held-out model benchmark are complete. The latter uses owner-approved, AI-assisted reference labels. Independent blind human labeling, the timed human baseline, live officer decisions and approvals, the dedicated matched fairness evaluation and submission evidence remain pending.

## 4 December 2026 — Operational model fallbacks

- Added private environment slots and documented defaults for OpenRouter, Groq and OpenAI Platform. OpenRouter is restricted to zero-priced endpoints. Groq requires Free-plan confirmation. OpenAI Platform requires explicit paid-use opt-in.
- Added bounded provider failover, provider-level cooldowns and actual provider/model attribution in the audit. The designated validation batch can resume with a configured fallback while honoring its saved Gemini cooldown. The controlled Gemini benchmark stays pinned to Gemini.
- Verified provider routing and billing guards with local test transports. Alternate credentials are still blank, so the providers have not been tested live and the designated validation batch remains paused.


## 4 December 2026 — Lower-token fallback defaults

- Prioritized Groq Qwen 3.8 27B with reasoning disabled, then OpenRouter ERNIE 5.5 Flash Free with reasoning disabled. The earlier GPT-OSS 20B free route returned HTTP 404 live. OpenAI GPT-6 Luna with reasoning disabled remains an opt-in paid fallback.
- Reduced the normal fallback completion ceiling to 1,536 tokens, retaining 4,096 tokens for larger payloads. Added usage-based pacing for the Groq Free plan. Tests verify the request limits, reasoning settings, provider order and billing guards. The Gemini-only benchmark settings are unchanged.
- The owner confirmed that the configured Groq key belongs to the Free plan. Live structured probes passed on Groq Qwen and OpenRouter ERNIE. The paused batch resumed on Groq, with accepted classification and location/urgency results recorded by provider. OpenAI paid routing stayed disabled.


## 4 December 2026 — Validation and matched fairness audit

- Completed the Gemini operational comparison on 60 owner-approved, AI-assisted references, with language and ward breakdowns. Separated unavailable outputs and sensitivity confusion counts. The independently labeled blind reference remains pending.
- Audited 27 matched pairs. Four correlated language field differences concerned issue splitting. Three historical ward field differences traced to two draft-recovery queues. Repaired the queue logic and verified that both existing tickets now show the correct saved queue. The original QA measurements remain in the evidence.
- Finished the 30-case designated batch through free fallbacks after the Gemini rate limit. At export, 26 drafts awaited review and 4 cases were on manual hold. The provisional rubric recorded 16 correct, 2 partly correct, 8 wrong, 4 unverifiable. The scorecard distinguishes available results from queued or incomplete cases and leaves the human rating columns open. See the [validation audit](documentation/validation_fairness_audit.md).

## 4 December 2026 — Case-by-case second pass on designated validation

- Codex completed a case-by-case review of all 30 designated cases and [recorded separate recommendations](evaluation/validation/ai_case_review_30.csv). The second pass rated 14 correct, four partly correct, eight wrong and four unverifiable.
- Recommended retaining 14 drafts, revising 10 assessments, revising both assessment and draft in two cases, and completing manual assessments for four held cases. Human ratings and officer release decisions remain pending.

## 4 December 2026 — Ten-pass main prompt reliability

- VAL-03: Ran frozen main v2 with the selected Gemini 3.1 Flash-Lite minimal-thinking profile for ten passes over the same nine held-out synthetic complaints. Recorded 90 live request attempts, one HTTP 503 and zero reported cache hits. Each slot had one attempt.
- JSON met the schema in 89/90 attempts and the evidence gate in 88/90. Compared with owner-approved, AI-assisted references, 85/90 category decisions, 83/90 urgency decisions and 88/90 locations passed the gate and matched. All three fields matched jointly in 83/90 attempts. Median HTTP 200 latency was 2.94 s and the 90th percentile was 6.98 s.
- Normalized triage agreed in 359/396 comparable pairs. Five complaints matched all three reference decisions in all ten passes. Retained the verbatim-evidence failure, urgency disagreements and observed wording issues alongside correction or review dispositions. The frozen prompt remained in place.
- Saved the [ten-pass CSV](evaluation/reliability/reliability_10_runs.csv), [raw outputs](evaluation/reliability/raw_outputs.csv), [per-case evidence](evaluation/reliability/case_results.csv), [reason review](evaluation/reliability/reason_review.csv) and [findings with graphs](documentation/reliability_10_runs.md).
- AI-use disclosure log (RAI-02): Codex froze the representative subset, executed the requests, scored the responses and reviewed reason wording. Only the synthetic complaints and trusted instructions were sent to Gemini. The run used the previously approved AI-assisted references. Independent blind labeling and officer approval remain pending.

## 4 December 2026 — Urgency rankings and dashboard

- VAL-04: Ranked all 11 categories on the same 60 synthetic held-out complaints. The owner-approved, AI-assisted reference has 13 low, 17 medium, 20 high and 10 critical cases. Sewer overflow and blockage led by urgent count at 6/9. Missed waste collection led by urgent share at 5/7. The figures describe the synthetic evaluation cohort.
- Preserved the selected model and portal QA distributions in separate rows. The selected model predicted 30/60 urgent. Portal QA predicted 29/60 urgent with two unavailable urgency outputs. Kept count and share ranks, all four urgency levels, source-specific denominators and per-case traceability.
- Saved the [rankings and source comparisons](evaluation/operations/urgency_by_category.csv), [cohort totals](evaluation/operations/urgency_totals.csv), [case rows](evaluation/operations/case_priority.csv) and [operations report with eight figures](documentation/urgency_operations.md). The report links language and ward accuracy, paired model comparison, reliability and observed error evidence.
- Connected the tables and charts to Officer workspace → Urgency analytics. Verified officer-only API downloads, category sorting, source switching, all eight browser chart loads, CSV download and the narrow layout. The production frontend build and 25 backend tests passed.
- AI-use disclosure log (RAI-02): Codex aggregated saved outputs, prepared figures and integrated the dashboard. This analysis made no new inference calls. Independent blind labeling and genuine officer release decisions remain pending.

## 4 December 2026 — Productivity evidence and improvement reflection

- IMPROVE-01: Reconciled the same 30 designated complaints across the baseline template, saved workflow and draft evaluations. Found no completed manual timing export in the accessible project and document folders. Verified 26 drafts awaiting review, four manual holds and zero recorded officer decisions for these cases. The study has zero usable approval-time or final-quality pairs.
- Measured 88.91 s mean and 120.94 s median from automated processing start to the first draft or hold. The 26 reviewable drafts averaged 99.32 s. The second-pass draft rubric averaged 10.35/12 across 26 fully scorable artifacts. End-to-end time and final quality improvements remain unmeasured.
- Preserved [per-case timing](evaluation/productivity/productivity_analysis.csv), [rubric evidence](evaluation/productivity/rubric_scores.csv), [timing graph](evaluation/productivity/before_after_time.png) and [quality graph](evaluation/productivity/before_after_quality.png). The [report](documentation/productivity_analysis.md) combines the evidence with the two controlled prompt iterations and documents timing scope, practice effects and how to add genuine records.
- AI-use disclosure log (RAI-02): Codex reconciled existing logs and rubric results, generated the CSVs and graphs, and wrote the reflection. The analysis used saved evidence. No human timings, approvals or final rubric scores were created.

## 4 December 2026 — AI-assisted worked cases in the offline reviewer

- Added a read-only view for all 30 [AI-authored worked cases](evaluation/manual/ai_draft_worked_examples_30.csv). Verified the file against the 30-case cohort, checked exact evidence and confirmed that the AI-assisted view opens without a timer. The timed manual mode and genuine officer review remain separate.

## 4 December 2026 — Remaining cases staged for officer review

- In the synthetic QA queue, Codex staged corrected assessments and fresh drafts for all 15 remaining cases, including the four that had been on manual hold. Reused the validated evidence and suggested wording from the saved case review. Each new revision passed the normal schema, evidence and routing gates.
- Recorded AI preparation separately in the audit and preserved the AI disclosure in the current drafts. Verified 15 previously approved cases, 15 drafts awaiting genuine officer review and no additional officer actions from this operation. Historical evaluation CSVs remain the original observations.

## 4 December 2026 — One-page sign-off for prepared replies

- Rechecked all 15 prepared drafts against complaint evidence, routing results and localized reply wording. Added [Review prepared replies](http://127.0.0.1:5173/#/officer/prepared-replies) to the officer queue. The page allows individual selection or explicit confirmation of all displayed drafts, then submits the officer's selected approvals in one step.
- Each submission uses the existing officer decision endpoint and checks the saved revision and digest. Verified authentication and stale-draft rejection in a software fixture, and checked selection and reason fields in the live browser without submitting approvals. All 25 backend tests and the production frontend build passed.

## 4 December 2026 — Officer approval completed for the designated cohort

- Verified 30 approved tickets and 30 corresponding officer approval events in the designated 30-case cohort. Exported [officer approval records](evaluation/productivity/officer_approvals_30.csv) with the signed draft and route revisions, timestamps and reasons.
- Refreshed the [timing analysis](evaluation/productivity/productivity_analysis.csv) and [report](documentation/productivity_analysis.md) with all 30 registration-to-approval intervals. The mean was 4 h 54 min 4 s, including queue and approval wait. The independent timed manual baseline and paired savings calculation remain pending.
- Added a separate [optimistic manual planning scenario](evaluation/productivity/manual_best_case_scenario.csv) of 2 minutes per complaint, or 60 minutes for 30 complaints. Its values are assumptions and are excluded from the measured baseline and savings fields.

## 4 December 2026 — Submission preparation

- Completed the responsible-use review, evidence index and three-page final report. The submission documents provide DOCX and PDF versions with monochrome text and tables. Diagrams and charts retain color for legibility.
- Verified the 30 approved artifacts and preserved the [final rubric scores](evaluation/productivity/approved_artifact_scores_30.csv) separately from the original validation. The final audit rated 16 correct and 14 partly correct. The latter still use a routine pending-review acknowledgment after reply approval.
- Prepared a credential-free replay package with a synthetic SQLite snapshot and built frontend. The submission retains the exact prompts, datasets, audit CSVs and figures.
- Verified the extracted ZIP starts the packaged local demo, serves the built frontend, loads the saved approved tickets and exports the evaluation data. All 25 backend tests passed in the extracted project.
- The owner deferred the independent manual productivity study. Independent blind student labels and the separate 66-case cohort's pending draft reviews are disclosed in the submission.

## 4 December 2026 — Expanded final report

- Reworked the final report within the brief’s three-page limit. Added exact model, language and ward results, a short explanation of reliability failures, count-versus-share urgency rankings, post-approval quality findings and the responsible-AI decision.
- Expanded the technical handbook to ten pages with the experimental protocol, reproducibility notes and a submission evidence checklist. Re-rendered the DOCX/PDF pairs and refreshed the submission archive.

## 4 December 2026 — Illustrated report and in-folder submission guide

- Updated the three-page DOCX/PDF report with an illustrated workflow and a source-backed urgency chart. Preserved methodology, measured results, officer approvals, disclosure and evidence provenance.
- Expanded the root README into a reviewer guide with demo setup, architecture, diagrams, glossary, evaluation results and links to supporting files. Recorded all 16 substantive project prompts in promptlog.txt and verified the README's local links.
- Preserved the current project in its existing folders and moved the earlier ZIP to the ignored local archive. No new ZIP was produced.

## 4 December 2026 — Expanded case study and project presentation

- Created the [16-page expanded case study](documentation/submission/CityCare_Expanded_Report.pdf) in DOCX and PDF. It follows the supplied cover and index structure and explains the AI concepts, application, model experiments, operational findings and officer approval evidence. The full-color ITM logo, seven genuine portal screenshots, architecture and workflow diagrams, and measured charts accompany the monochrome report text and tables.
- Created the [editable six-slide presentation](documentation/submission/CityCare_Presentation.pptx) and matching [PDF](documentation/submission/CityCare_Presentation.pdf). The deck covers the problem, solution, method and findings between an introduction and a thank-you slide. The editable deck includes notes for all six slides.
- Linked the updated material in the README and requirements. Verified the reports’ page counts, reviewed the rendered pages and slides, checked the presentation package and local file links, and reran all 25 backend software tests successfully.

## 4 December 2026 — README workflow and navigation

- Placed a color-coded grievance flowchart near the top of the README, with a direct image, an expandable Mermaid rendering and a link to the complete workflow. It shows intake, triage, validation, retry, manual hold, routing and officer approval, return or rejection.
- Added quick navigation and a readable architecture overview. Updated the workflow guide to describe the implemented portal and clarified the provenance of the fairness references.
- Rendered the Mermaid directly from the README, reviewed the PNG and verified the local file links and navigation anchors.

## 4 December 2026 — Automated officer-review readiness check

- Read the saved SQLite records for the 66-ticket QA cohort and reran local checks for the saved JSON, exact complaint evidence, rule-based routing, case queue, current draft revision and digest, reply language and disclosure. All 62 available drafts passed the mechanical checks.
- Exported the [66-case readiness checklist](evaluation/workflow_qa/officer_review_readiness.csv) with the four hold codes and case-specific review focus. The checklist flags 29 drafts with pending-review language to check before release.
- Kept the 30 approval records for the separate designated cohort. The audit made no provider calls and added no approvals, independent student labels or manual timings.

## 4 December 2026 — GitHub publication preparation

- Included a checked, synthetic-only copy of the 96-ticket replay database and documented how a fresh checkout builds the frontend and starts the demo from a local copy. Private configuration, runtime databases, dependencies, build output and supplied sample templates are excluded.
- Tested a clean copy of the staged project. The frontend installed and built successfully, all 25 backend tests passed, and the demo served its UI, enforced officer authentication, retrieved an approved ticket and exported the 96-ticket cohort.

## 11 December 2026 — Resident redesign and hosting preparation

- Redesigned the homepage, report form and tracking flow with editorial typography, plain-language guidance and direct service actions. Replaced the visible course branding with a short notice about the sample-report preview.
- Added an illustrated street-cleanup comparison with play and pause, direct drag, keyboard input and a reduced-motion alternative.
- Added a container build and a same-origin serving entry point with host validation, response security headers, API cache controls and persistent storage configuration. [Deployment instructions](documentation/deployment.md)
- Verified the production build, all 25 backend tests and an in-browser sample submission, receipt download and private tracking. Checked the comparison at desktop and narrow mobile sizes. The container image still needs a build on a host with a container runtime.

### 11 December 2026 · Resident and officer interface

Updated the shared navigation, typography, ticket queue, review panels and urgency indicators. The dashboard now shows ticket counts for each urgency level and the number awaiting a rating. On phones, each queue entry opens as a full-width ticket link. The officer menu keeps all workspace destinations accessible.

Verified the production frontend build and all 25 backend tests. Browser checks against an isolated database covered resident submission and tracking, the before-and-after control, officer sign-in, dashboard and report navigation, urgency filtering, and opening ticket details from the mobile queue.

### 11 December 2026 · Original portal design restored

Restored the original navy-and-white navigation, Rajwada Palace homepage, table-based officer workspace and review forms. Removed the academic branding from the interface, browser title and receipt. Verified the frontend build and the home, submit, track and officer entry screens at desktop and mobile widths.

### 12 December 2026 · Resident follow-ups and officer review

Added a ticket conversation using the existing private receipt. New resident messages appear in the officer queue and invalidate older assessment or approval versions. Officers can reply directly, acknowledge messages through the latest one they saw, and use resident updates as evidence in manual assessment. The system keeps the original complaint and any existing approval. Message retries preserve a single copy.

Reviewed the full tracking and approval path. The resident sees a neutral review status when an officer returns a draft internally. New draft wording no longer says review is pending after the reply is approved. The bulk approval list leaves out tickets with unread resident updates. Restricted case content is filtered from ordinary officer search, prepared replies, decision history, and exports.

Verified the resident-to-officer conversation in browsers against an isolated database. The local upgrade adds the conversation table to existing SQLite databases. The hosted service still needs a separate deployment and persistent database migration. Telegram receipts support the website conversation, while the Telegram chat itself still uses its existing intake and tracking flow.
