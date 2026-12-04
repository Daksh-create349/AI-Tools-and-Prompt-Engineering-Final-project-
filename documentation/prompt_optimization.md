# CityCare main prompt optimization

Case Study 137, Variant B. Development experiment conducted on 4 December 2026.

## Version history

| Version | Exact change | Intended effect |
| --- | --- | --- |
| [v1](../prompts/v1/main.md) | Original combined classification, location and urgency prompt with four original development examples. | Measure the initial baseline. |
| [v2](../prompts/v2/main.md) | Replaced the single urgency rubric bullet with a four-level decision rubric. The thresholds distinguish imminent severe harm, substantial current exposure, contained or uncertain impact and affirmatively minor issues. | Make the boundary decisions easier to apply consistently with evidence. |
| [v3](../prompts/v3/main.md) | Added six multilingual examples to v2. The examples show isolated litter, a person in a sewer manhole and an unresolved odour report. There are two examples per language. | Test whether more multilingual demonstrations improve triage with the same instructions. |

The template heading is retained verbatim in every file. The external version is set by the versioned path and renderer argument. This keeps version identification outside the model-facing text changes. The system policy source, input fields, JSON schema and request settings stayed fixed. The six additions were validated against the shared schemas, and their evidence spans were checked against their development complaint text.

## Evidence and measurement

The [protocol](../evaluation/prompt_optimization/protocol.md) specifies the scoring and the selection order. The [cohort manifest](../evaluation/prompt_optimization/development_cohort.csv) identifies the 18 cases. The [raw results](../evaluation/prompt_optimization/raw_results.csv) contain actual provider responses, status, reported model version, tokens, latency and hashes. The [case measurements](../evaluation/prompt_optimization/case_measurements.csv), [improvement log](../evaluation/prompt_optimization/improvement_log.csv) and [scenario-family slices](../evaluation/prompt_optimization/slice_metrics.csv) reproduce the measurements from that evidence.

Gemini 3.1 Flash-Lite ran all three versions with minimal thinking and the same 18 inputs. Each raw complaint was supplied with its case ID only. Twelve sampled cases share a scenario family with demonstrations and six are from families absent from examples. The development reference labels are provisional. Quality is a four-point, reproducible check of triage output. It measures summary integrity, issue evidence, location evidence and urgency explanation format and traceability.

## Measured results

All 54 calls completed with schema-valid JSON on the initial request. Each version was scored on all 18 cases. Processing time is measured per request and excludes deliberate pacing.

| Version | Classification | Urgency | JSON compliance | Mean quality out of 4 | Median time | 90th percentile |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 | 18/18 | 12/18 (66.7%) | 18/18 | 4.000 | 5.00 s | 14.56 s |
| **v2** | **18/18** | **14/18 (77.8%)** | **18/18** | **3.944** | **1.48 s** | **2.50 s** |
| v3 | 18/18 | 13/18 (72.2%) | 18/18 | 3.944 | 1.42 s | 1.57 s |

[Score comparison chart](../evaluation/prompt_optimization/score_comparison.png) · [Processing time chart](../evaluation/prompt_optimization/processing_time.png)

## Reflection

- **The revised urgency rubric corrected two cases.** In v2, the Hindi and Hinglish reports of discarded syringes within children's reach changed from critical to the reference level of high. The English report of the same hazard still came back critical. The observed improvement was 11.1 percentage points over v1, with classification and JSON compliance unchanged at 18/18.
- **The extra examples did not improve urgency on this sample.** v3 lost the correct high decision for the Hinglish sharps report. The new examples covered isolated litter, acute entrapment and ambiguous odour, leaving the boundary between immediate severe harm and potential exposure without a new example. Median provider-reported input length rose from about 3,611 tokens in v2 to about 5,349 in v3. v3 still had the lowest observed median time, and this single run cannot establish that either prompt change caused the latency differences.
- **The main unresolved error concerned contained drainage.** All three versions assigned low to all three reports of a leaf-obstructed rainwater drain with contained pooling. The provisional labels assign medium. The generated reasons emphasize that the path remained usable, while the reference emphasizes impaired drainage. The reported issue warrants checking that boundary during independent reference review. The v2 and v3 quality scores each lost one point for an urgency excerpt that omitted words from the original complaint and therefore failed exact quote matching.
- **Scenario coverage limits the result.** Every version matched all 12 urgency labels in families represented by demonstrations. On the six cases from families absent from examples, urgency matches were 0/6 for v1, 2/6 for v2 and 1/6 for v3. These six cases cover two distinct families. The high overall scores reflect a small, correlated development sample and the provisional labels.

## Frozen selection

**Main v2** is frozen for the separate held-out experiment. It had the most correct urgency decisions under the documented selection rule. The [freeze record](../prompts/frozen_selection.csv) pins the model configuration, rendered system prompt, template, schema, routing policy, ordered cohort and observed result hashes. The held-out evaluator should load main v2 explicitly and verify those hashes. The live portal continues to use its split operational chain. This experiment sent zero held-out cases and generated no citizen replies, human timing, annotations or officer decisions.
