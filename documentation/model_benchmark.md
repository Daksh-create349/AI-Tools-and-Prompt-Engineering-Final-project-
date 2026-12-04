# CityCare fast and reasoning model benchmark

## Status on 4 December 2026

Daksh Ranjan Srivastava approved the [AI-assisted policy review](../evaluation/manual/ai_policy_review_60.csv) in chat on 4 December 2026. The 60 labels were authored by Codex and approved by the project owner. The [reference freeze](../evaluation/benchmark/reference_freeze.csv) records this provenance, and the [benchmark export](../evaluation/benchmark/approved_reference_60.csv) holds the frozen labels and evidence. The cohort contains five cases per language and ward combination and covers all 24 held-out scenario families. The approved policy review retains critical urgency and a sensitivity flag for CCG-0242.

## Verified configuration

| Profile | Model and thinking | Input / output token limits | Standard text input / output per million tokens |
| --- | --- | ---: | ---: |
| Fast | Gemini 3.1 Flash-Lite, MINIMAL | 1,048,576 / 65,536 | $0.25 / $1.50 |
| Reasoning | Gemini 3.5 Flash-Lite, HIGH | 1,048,576 / 65,536 | $0.30 / $2.50 |

Rates are USD and output rates include thinking. The published Free tier charges $0 for these text calls within project limits. Both use the same REST authentication, structured JSON request, local validation and audit adapter. Integration changes are the model ID and thinking level. Capacity and timeouts can differ, so the held-out run records both. [Fast model](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite) · [Reasoning model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) · [Standard pricing](https://aistudio.google.com/docs/pricing) · [Project rate limits](https://aistudio.google.com/docs/rate-limits)

Both models use the same provider privacy terms. For the unbilled project in India, Google may use content and outputs for product improvement and may allow review. Under Paid Services terms Google does not use prompts and responses for product improvement, but limited policy-enforcement logging applies. CityCare sends synthetic complaint text and case IDs, with references kept local. Requests set `store: false` for the request's storage setting. [Google API terms](https://aistudio.google.com/docs/terms) · [Request fields](https://aistudio.google.com/api-reference/generate-content/generate-content)

## Live development preflight

On one English, one Hindi and one Hinglish development complaint, both models returned valid JSON in three of three cache-controlled calls. The initial control produced three fast-model responses each reporting 1,699 cached input tokens. After adding an inert unique prefix before the unchanged v2 system prompt, none of the six requests reported nonzero cached tokens. The provider's implicit cache is automatic. The benchmark omits explicit cached content, uses a unique prefix and separates any response that reports cached tokens from the scoring and uncached timings. The default prefix is shared across model conditions for the same case and attempt number. [Cache probe CSV](../evaluation/benchmark/development_cache_probe.csv) · [Cache-controlled raw CSV](../evaluation/benchmark/development_preflight.csv) · [Google caching guide](https://aistudio.google.com/docs/caching)

| Profile | Median request time | Free-tier API expenditure | Paid projection at 3,500 per month |
| --- | ---: | ---: | ---: |
| Fast | 1.79 s | $0.00 | $4.26 |
| Reasoning | 4.81 s | $0.00 | $16.97 |

The paid projection uses the measured average prompt, output and thinking tokens per case multiplied by 3,500 and the published uncached Standard rates. These three samples measure one v2 triage call per grievance. The paid projection excludes downstream stages, officer time, taxes, storage and any failed request with no usage metadata. The rates and three-case projection do not establish free-tier capacity for the production workload. [Measured input and output totals](../evaluation/benchmark/development_preflight_summary.csv) · [Preflight chart](../evaluation/benchmark/development_preflight.png)

## Held-out scoring and selection

- Use the same ordered blind cohort, frozen v2 instructions and shared JSON schema for both profiles. Alternate the first profile by case. Each standalone request has a 90-second deadline, a 4,096-token output cap and five-second pacing. Save provider responses and reported usage before advancing. A temporary transport or eligible server failure may receive one retry. Quota pauses preserve the checkpoint. Validation failures remain visible.
- Exact-match category and urgency use the summary issue. Score department and queue separately via the deterministic CityCare routing implementation. For queue accuracy, both conditions use the approved reference sensitivity flag only in offline scoring since the frozen main output excludes sensitivity. The fairness-review flag is fixed to false for that isolated comparison. The result measures controlled routing after triage.
- Location requires the reference status, ward, grounded evidence and compatible site identifiers. Report JSON compliance separately from the evidence gate. Accuracy denominators include failed responses. Triage quality awards up to four points for a grounded summary, exact issue evidence, accurate location and a one-line urgency explanation with a verbatim quote. Citizen reply drafting requires a separate task and rubric.
- Report failed attempts and retries, median and 90th percentile of summed uncached request time per case, tokens and both cost categories. Deliberate pacing and provider quota waits are outside the timing field. Keep rejected cache attempts in raw CSV. Reissue an affected pair under a new prefix on resume.
- Select first by fewer under-triaged high or critical cases, then urgency, queue, classification, location, triage quality, JSON compliance, projected paid cost and median time. Treat results as evidence for this cohort. Report priority misses and failures with denominators and inspect discordant cases before production use.

## Held-out results

Both configurations processed the same 60 frozen cases. The benchmark recorded 127 attempts with no provider-reported cache hits, from 11:30:37 to 11:42:19 IST on 4 December 2026. The reasoning profile returned nine HTTP 503 errors across seven cases. Five recovered on the single allowed retry. CCG-0091 and CCG-0269 exhausted the retry. The fast profile completed all 60 cases on the initial call.

| Measure | Fast | Reasoning |
| --- | ---: | ---: |
| Category accuracy | 60/60 (100.0%) | 58/60 (96.7%) |
| Urgency accuracy | 56/60 (93.3%) | 50/60 (83.3%) |
| Proposed department accuracy | 60/60 (100.0%) | 58/60 (96.7%) |
| Current queue accuracy | 60/60 (100.0%) | 53/60 (88.3%) |
| Location extraction accuracy | 60/60 (100.0%) | 57/60 (95.0%) |
| Schema-valid JSON | 60/60 (100.0%) | 58/60 (96.7%) |
| Grounded assessment | 60/60 (100.0%) | 58/60 (96.7%) |
| Priority misses | 1/30 | 6/30 |
| Lower grounded urgency on priority cases | 1/30 | 5/30 |
| No grounded assessment on priority cases | 0/30 | 1/30 |
| Mean triage quality out of 4 | 4.00 | 3.85 |
| Median request time per case | 1.46 s | 6.04 s |
| 90th percentile request time per case | 1.99 s | 8.16 s |
| Failed API attempts | 0 | 9 |
| Cases with more than one attempt | 0 | 7 |
| Terminal request failures | 0 | 2 |
| Reported input tokens | 218,596 | 211,303 |
| Reported output tokens | 12,276 | 11,222 |
| Reported thinking tokens | 0 | 98,497 |
| Free-tier API spend | $0.00 | $0.00 |
| Projected paid main-triage cost per 3,500 grievances | $4.26 | $19.70 |

The paid projections use reported input tokens and reported output plus thinking tokens at the verified uncached Standard rates. Reasoning requests without usage metadata contribute no reported tokens to the projection. The estimates cover one main-triage call per grievance and exclude the rest of the portal workflow. Free-tier API spend for these requests was $0.00. Project quotas determine whether 3,500 monthly requests fit the free tier.

[Comparison CSV](../evaluation/benchmark/model_comparison.csv) · [Monthly cost CSV](../evaluation/benchmark/monthly_costs.csv) · [Accuracy chart](../evaluation/benchmark/heldout_accuracy.png) · [Time and cost chart](../evaluation/benchmark/heldout_time_and_cost.png)

## Model selection

**Select Gemini 3.1 Flash-Lite with minimal thinking for main v2 triage.** It missed 1 of 30 high or critical cases, compared with 6 of 30 for the reasoning profile. The reasoning profile's six misses include five lower urgency labels and one critical case with no response after retry. Fast also led on the 58 cases with grounded results from both profiles, with urgency matches on 54 of 58 versus 50 of 58 and correct queues on 58 of 58 versus 53 of 58. The fast profile was about 4.1 times as fast by median request time and its reported-token Standard projection was about 78% lower.

- Both models rated CCG-0242 high against the approved critical reference. Under the provisional high alternative, both would gain one urgency match and lose one priority miss. The selected model and dispatch queue are the same under either label.
- The reasoning profile rated four reports of the only usable public toilet at an open clinic as medium. The approved high rating sends each to the Sanitation Duty Officer. With the medium ratings, the same deterministic policy sent the cases to restricted review instead.
- The fast profile's other urgency disagreements were on two repeated missed sweeps and one repeated soap shortage. Those cases were labeled medium in the reference and predicted low. The queue remained correct.
- The cohort is synthetic and includes correlated variants. The labels were AI-authored and approved by the project owner. The evaluation measures one main-triage call and controlled routing. The officer remains responsible for review and release.

[Run metadata](../evaluation/benchmark/run_summary.csv) · [Actual attempts](../evaluation/benchmark/heldout_attempts.csv) · [Model outputs](../evaluation/benchmark/heldout_results.csv) · [Per-case scores](../evaluation/benchmark/case_scores.csv) · [Language, ward and scenario slices](../evaluation/benchmark/slice_scores.csv) · [Paired differences](../evaluation/benchmark/paired_differences.csv) · [Common grounded subset](../evaluation/benchmark/common_grounded_subset.csv) · [Selection CSV](../evaluation/benchmark/model_selection.csv)

## Reproducing the run

The benchmark used the owner-approved AI-assisted route below. A separately completed blind sheet can use the independent-human flag for a different benchmark. The format check preserves case IDs and source text and checks required fields. The freeze records the reference and source-review hashes without sending labels in the provider requests.

```sh
.venv/bin/python -m evaluation.benchmark.run check evaluation/benchmark/approved_reference_60.csv
.venv/bin/python -m evaluation.benchmark.run freeze-reference evaluation/benchmark/approved_reference_60.csv --confirm-owner-approved-ai-review
.venv/bin/python -m evaluation.benchmark.run run evaluation/benchmark/approved_reference_60.csv
.venv/bin/python -m evaluation.benchmark.run score evaluation/benchmark/approved_reference_60.csv --plots
```

The one-time freeze already exists for this run. Reuse the recorded reference for a resume.

Use a Python environment with Matplotlib for the optional graph flag. Repeat the run command after a quota pause to resume. Raw attempt and case CSVs export from the local checkpoint. The scoring command writes per-case scores, model metrics, projected costs, a model-selection row and comparison graphs.
