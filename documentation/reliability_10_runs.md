# CityCare main prompt reliability

## Results

The live run completed all ten passes between 13:49 and 14:00 IST on 4 December 2026. Gemini returned 89 schema-valid JSON outputs across 90 requests. The remaining request returned HTTP 503 in pass 3 for CCG-0121 and was recorded without a retry. All 89 response IDs were unique. No response reported cached tokens. Gemini omitted the cache counter in all 89 usage records, so this is evidence of no reported cache hits. The API does not offer a request switch for disabling implicit caching. Median HTTP 200 request time was **2.94 s**, with a 90th percentile of **6.98 s** and a maximum of **45.16 s**.

| Metric | Result across 90 requests |
| --- | ---: |
| Schema-compliant JSON | 89/90 (98.9%) |
| One-line reasons for every emitted issue | 89/90 (98.9%) |
| Verbatim evidence and summary gate | 88/90 (97.8%) |
| Category matched the reference and passed the gate | 85/90 (94.4%) |
| Urgency matched the reference and passed the gate | 83/90 (92.2%) |
| Location matched the reference and passed the gate | 88/90 (97.8%) |
| All three decisions matched and passed the gate | 83/90 (92.2%) |

Across 396 comparable within-complaint pairs, category agreed in 375 pairs (94.7%), urgency in 359 (90.7%), and normalized location in all 396. All three decisions agreed jointly in 359 pairs (90.7%). Exact reason wording matched in 2 pairs (0.5%) and canonical full JSON in 1 pair (0.3%). Five of nine complaints matched all three reference decisions and passed the evidence gate in every pass. Those agreement figures describe repeatability on this cohort of nine synthetic complaints.

- **CCG-0228, septic service:** The model added a separate unclassified issue and raised summary urgency from medium to high in three passes. The reference treats a suggested unsafe entry as a sensitivity concern alongside the service issue. The tank was reported sealed, with no leak.
- **CCG-0305, rats on food-preparation tables:** The model returned critical twice against a high reference, despite returning the expected category and location every time. The complaint reports active exposure during food service. The reference reserves critical for a supported imminent severe or widespread threat.
- **CCG-0163, debris near benches:** Pass 10 returned the expected labels in valid JSON but joined two noncontiguous excerpts with a semicolon. The verbatim-evidence gate rejected that attempt. The reference scores count this as a failure for each field. Its normalized outputs still enter the agreement calculation.
- **CCG-0112, leaking drum and a nearby collapse:** Urgency matched the critical reference in every pass. Four reasons asserted that the leak caused the collapse or physical harm. The text only reports that a person collapsed nearby. The reasoning review contains the original wording, grounded alternatives and a disposition. Keeping the evidence gate and officer wording review addresses different failure modes.

The 22 wording findings are Codex observations, including specificity and unsupported-claim flags. They do not change the structured reference scores. The findings preserve each implicated reason as returned. This run did not modify the frozen prompt or retest any proposed correction.

## Test design

Each of ten passes submitted the same nine synthetic sanitation complaints in the same order. Each complaint used its own stateless API request. The 90 planned slots cover English, Hindi and Hinglish with three complaints each, all four synthetic wards, nine complaint categories and nine distinct scenario groups. Low, medium, high and critical urgency are represented, along with sensitive cases, ambiguous reporting and ward-only locations. The cases were chosen from the previously approved held-out benchmark cohort using reference and coverage metadata before this run. This repeatability check uses a small subset already seen in the benchmark.

The experiment kept frozen main v2, the selected Gemini 3.1 Flash-Lite API model (`gemini-3.1-flash-lite`), minimal thinking, provider-default sampling, a strict JSON response schema, a 4,096-token output limit and a 90-second timeout. It reused the benchmark's request pacing. A failed request occupies its original slot. Each slot gets one attempt with no fallback, output repair or replacement. The case and settings hashes are recorded in the [input manifest](../evaluation/reliability/fixed_inputs.csv) and [run plan](../evaluation/reliability/run_plan.csv). The actual synthetic complaint text is in the [raw grievance dataset](../data/raw_grievances.csv), indexed by case ID.

Requests omitted explicit cached content and set `store=false`. Gemini documents implicit caching as enabled by default. To avoid reusing the shared cache prefix, the request begins with the benchmark's unique transport identifier for each slot, followed by the identical prompt text. Input payloads are identical across passes for each case. The input token usage reported by the provider includes a cached-token counter when available. [Gemini caching guide](https://aistudio.google.com/docs/caching) · [GenerateContent API reference](https://aistudio.google.com/api-reference/generate-content/generate-content)

## Scoring

Every scheduled slot is compared with the frozen [owner-approved, AI-assisted reference labels](../evaluation/benchmark/approved_reference_60.csv). Only the instructions and synthetic complaint input were sent to Gemini. The reference labels stayed local. The blind independent human-labeling exercise is separate and remains pending.

- **Category** requires the predicted issue list to equal the reference category. Each selected complaint has one reference category.
- **Urgency** compares the summary issue's urgency with the reference. The score table records the actual and reference reasons separately. A one-line check measures reason format. The evidence gate checks that cited excerpts appear verbatim in the complaint and that the cited ward agrees with the extracted ward. These checks do not establish the semantic adequacy of every free-text reason.
- **Location** compares status, normalized ward and the extracted synthetic site and ward codes. Wording and excerpt boundaries can differ without losing location credit.
- **Format** reports JSON syntax, schema validity and uncached contract compliance. A failed request or failed validation reduces its pass's score across the original nine slots. A reported cache hit would exclude that output from the agreement analysis.
- **Consistency** reports the share of pairs that match within the valid outputs for each case. Structured triage compares category, urgency and location. Exact reason text and canonical JSON are scored separately so wording changes remain visible. Correctness consistency counts correct results out of ten planned requests per case and distinguishes stable wrong results from mixed or incomplete records. Request latency is measured from the HTTP attempt and excludes pacing.

## Evidence and reproduction

- [Ten-pass summary](../evaluation/reliability/reliability_10_runs.csv)
- [Case attempts with expected and observed fields](../evaluation/reliability/case_results.csv)
- [Raw HTTP 200 Gemini responses and failed-attempt metadata](../evaluation/reliability/raw_outputs.csv)
- [Agreement and correctness by complaint](../evaluation/reliability/case_stability.csv)
- [Observed unsupported wording and its disposition](../evaluation/reliability/reason_review.csv)
- [Accuracy and format chart](../evaluation/reliability/reliability_by_run.png) · [Case stability chart](../evaluation/reliability/case_stability.png) · [Request latency chart](../evaluation/reliability/reliability_latency.png)

Run `python -m evaluation.reliability.score --plots` from the project root with the project dependencies and Matplotlib available to regenerate the structured scores and charts from the saved evidence without API calls. Free-text findings are a separate Codex review of the saved reason strings. During the live experiment, `python -m evaluation.reliability.run` resumes from the next recorded slot. It makes no calls once the fixed schedule is complete.
