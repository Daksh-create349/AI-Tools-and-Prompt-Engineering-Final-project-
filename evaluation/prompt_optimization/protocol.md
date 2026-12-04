# Controlled development comparison

Use the pinned 18 development cases in `development_cohort.csv` in recorded order. The seeded sample (seed 13703) covers all six development scenario groups, with one English, Hindi and Hinglish case in each. All four synthetic wards and all four urgency levels appear. Exclude the exact demonstration IDs from every version. Twelve cases still share scenario families with demonstrations, including repeated wording across some wards. Report the six cases from SG-03 and SG-05 separately to show performance on families absent from demonstrations. The 18 cases give a controlled development comparison with correlated observations and limited coverage.

Each version receives the same case ID, raw complaint, rendered category policy, structured output schema, model, thinking level, output limit and timeout. Rotate through all six permutations of version order equally. Gemini's default sampling applies to every version. There is one scored generation per case and version. Requests use `store: false`, a 4,096-token output limit and a 45-second request timeout. Sends are spaced at least five seconds apart. Use the unbilled model configuration, local Draft 2020-12 validation and at most one identical retry for a transport, rate-limit or eligible server error. Save each attempt and each HTTP 200 provider body, including generation failures. A model output that fails validation receives no repair retry. Keep development references offline. No holdout complaint or reference is sent.

## Measurements

| Measure | Scoring rule |
| --- | --- |
| Classification accuracy | The summary issue category exactly matches the provisional development category. |
| Urgency accuracy | The summary issue urgency exactly matches the provisional development urgency. |
| JSON compliance | A completed candidate contains one strict JSON object passing the shared local schema. |
| Triage response quality | Four equal binary checks per valid response, defined below. Main outputs contain triage information, so this measure concerns triage quality. |
| Processing time | Median and interpolated 90th percentile of final HTTP 200 request times, inclusive of reading and validation and exclusive of pacing, backoff and any earlier attempts. Keep every attempt's time in the raw export. |

For the categorical and quality scores, a row without a valid result earns zero, and all 18 cases appear in each denominator. Save status and separately report each slice. Show median and p90 with the explicit latency sample size. If an infrastructure failure prevents a comparable final output across versions, show the failure in the full denominators and do not freeze a winner without a complete paired cohort of HTTP 200 results.

Triage response quality awards one point for each of these checks.

1. Case ID matches the input, exactly one `I1` issue is returned as expected for this cohort, and the summary points to that issue. The summary inherits the selected issue's urgency and reason.
2. Non-empty issue evidence is copied exactly from the complaint and contains text beyond a location identifier or the reference location phrase.
3. Location status and ward match the provisional reference. All location quotes are verbatim, and together they contain the referenced ward and any reported site code.
4. Urgency evidence is a verbatim quote containing text beyond the reported location, and the reason is a single non-empty line ending in exactly one sentence mark. This check measures traceability and readability. It cannot establish that every part of the reason follows semantically from the quote.

Select the version by urgency accuracy, then classification accuracy, then JSON compliance, then mean triage quality. On a complete tie, retain the earliest version to minimize change. Timing is diagnostic. Use the provisional labels as fixed development references for scoring. Independent human sign-off and the human productivity experiment are separate.

Reproduce the live run with `.venv/bin/python -m evaluation.prompt_optimization.run` and rebuild the scores with `.venv/bin/python -m evaluation.prompt_optimization.score` from the project root. The runner resumes the existing raw file and checks prompt, input and schema hashes. Plotting takes Matplotlib via `python -m evaluation.prompt_optimization.score --plots` in an environment where it is installed.

After confirming the complete results and checking the score files, run `.venv/bin/python -m evaluation.prompt_optimization.freeze` to record the selected version and the hashes of the prompt, contract, routing policy, cohort and observed evidence. An existing freeze is immutable through this command.
