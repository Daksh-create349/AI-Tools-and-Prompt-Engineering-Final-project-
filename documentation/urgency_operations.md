# Which complaint types were most urgent?

**Sewer overflow and blockage generated the most urgent cases in the 60-complaint synthetic evaluation.** Six of nine complaints were high or critical, including four critical. Missed waste collection had the highest urgent share at five of seven (71.43%). Storm drain blockage and rainwater ponding tied missed collection for the second-highest urgent volume, with five of eight (62.50%). Public toilets followed with four of seven (57.14%).

### Where to concentrate review

In this exercise, review critical conditions first. The ten critical references involved sewage entering a drinking-water tank in use (four cases), a nonresponsive worker inside a septic tank (three), a leaking chemical-waste drum with a reported nearby collapse (two), and dumped waste forcing pedestrians into moving traffic (one). The ten cases represent four synthetic scenario families. The count measures the cohort's workload rather than the frequency of independent incidents.

Keep sewer cases at the front of the modeled workload because they lead on both urgent and critical volume. Review the reported condition closely for septic and hazardous-waste complaints. Each urgent case in those categories was critical in this cohort. Missed collection, storm drainage and public-toilet complaints account for 14 high cases combined. A missed collection moves up the queue when the report describes a material exposure or access problem. Confirm missing or disputed urgency through the officer queue. [CityCare urgency policy](routing_policy.md#urgency-decision) · [Case-level evidence](../evaluation/operations/case_priority.csv)

These findings apply to **synthetic grievances only** and do not represent actual sanitation conditions in Indore. The sample is deliberately constructed and contains related scenario variations. Percentages from categories with as few as one to four cases are descriptive, with limited evidence for comparisons or workload projections.

## Counts and ranking

| Owner-approved category | Total | Low | Medium | High | Critical | Urgent | Urgent share | Count rank | Share rank |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Sewer overflow and blockage | 9 | 0 | 3 | 2 | 4 | 6 | 66.67% | 1 | 2 |
| Missed waste collection | 7 | 2 | 0 | 5 | 0 | 5 | 71.43% | 2 | 1 |
| Storm drain blockage and rainwater ponding | 8 | 3 | 0 | 5 | 0 | 5 | 62.50% | 2 | 3 |
| Public toilet service | 7 | 2 | 1 | 4 | 0 | 4 | 57.14% | 4 | 4 |
| Septic tank and faecal sludge | 8 | 3 | 2 | 0 | 3 | 3 | 37.50% | 5 | 8 |
| Dead animal removal | 4 | 2 | 0 | 2 | 0 | 2 | 50.00% | 6 | 5 |
| Hazardous waste and sharps | 4 | 0 | 2 | 0 | 2 | 2 | 50.00% | 6 | 5 |
| Pests and vectors | 4 | 0 | 2 | 2 | 0 | 2 | 50.00% | 6 | 5 |
| Illegal or unmanaged dumping | 4 | 0 | 3 | 0 | 1 | 1 | 25.00% | 9 | 9 |
| Street and public-space cleanliness | 4 | 1 | 3 | 0 | 0 | 0 | 0.00% | 10 | 10 |
| Unclassified | 1 | 0 | 1 | 0 | 0 | 0 | 0.00% | 10 | 10 |
| **All complaints** | **60** | **13** | **17** | **20** | **10** | **30** | **50.00%** | | |

| Source on the same 60 cases | Low | Medium | High | Critical | Unavailable | Urgent | Urgent share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Owner-approved, AI-assisted reference | 13 | 17 | 20 | 10 | 0 | 30 | 50.00% |
| Selected main-v2 model | 16 | 14 | 21 | 9 | 0 | 30 | 50.00% |
| Operational portal QA model workflow | 14 | 15 | 18 | 11 | 2 | 29 | 48.33% |

The selected main-v2 model matched the high-or-critical flag on all 60 complaints and the exact urgency on 56. It reduced one critical reference to high, so the shared 50.00% urgent share hides a difference in the critical queue. The portal QA workflow matched the urgency flag on 57 cases, flagged one additional urgent complaint and returned no validated urgency on two reference-urgent complaints. Its predicted urgent share among the 58 available results was 50.00%. [All category counts by source](../evaluation/operations/urgency_by_category.csv) · [Paired urgent flag counts](../evaluation/operations/priority_agreement.csv)

## Method

- The project owner approved the frozen AI-assisted reference labels. The independent blind human labeling sheet remains pending. The approved reference and AI outputs are distinguishable by source in every ranking. Officer approval of a citizen reply is a separate workflow decision. [Reference freeze and provenance](../evaluation/benchmark/reference_freeze.csv)
- The unit is one grievance. The reference contributes one category and one urgency. Both AI distributions use the category and urgency of the model's summary issue. For portal cases missing extraction, a single validated classification still contributes to that category's total and its unavailable column. This avoids double-counting complaints when the AI splits several issues. Each of the three rows describes the same 60 cases.
- Urgent = high + critical. The main urgent share divides by every complaint in the relevant category or cohort, including unavailable urgency. The exports also carry an available-only share. Count rank and share rank are descending with tied positions. A zero-sized category has no share rank.
- Language and ward charts use the operational QA audit. Model comparison uses the paired main-prompt benchmark. Its monthly estimate applies the previously measured token use to 3,500 paid Standard-tier main calls. The live benchmark itself ran on the free tier. Reliability uses the separate nine-complaint cohort repeated ten times. The observed-error chart counts 83 log entries from the primary and designated validation runs. One complaint can produce multiple findings and the findings include model discrepancies, validation failures, provider failures and software defects. [Validation audit](validation_fairness_audit.md) · [Model benchmark](model_benchmark.md) · [Reliability findings](reliability_10_runs.md)

## Dashboard and files

Open **Officer workspace → Urgency analytics** to choose the reference or an AI source, sort by count or share, view the eight charts and download their supporting CSVs. The live ticket dashboard counts are displayed separately beneath the evaluation. [Open the local officer analytics page](http://127.0.0.1:5173/#/officer/urgency)

| Graph | Supporting CSV |
| --- | --- |
| [Category distribution](../evaluation/operations/category_distribution.png) | [Category counts](../evaluation/operations/urgency_by_category.csv) |
| [Urgency distribution](../evaluation/operations/urgency_distribution.png) | [Urgency totals](../evaluation/operations/urgency_totals.csv) |
| [Urgency by category and urgent share](../evaluation/operations/urgency_by_category.png) | [Rankings and rates](../evaluation/operations/urgency_by_category.csv) |
| [Accuracy by language](../evaluation/operations/accuracy_by_language.png) | [Accuracy counts](../evaluation/operations/accuracy_by_language.csv) |
| [Accuracy by ward](../evaluation/operations/accuracy_by_ward.png) | [Accuracy counts](../evaluation/operations/accuracy_by_ward.csv) |
| [Model comparison](../evaluation/operations/model_comparison.png) | [Paired benchmarks](../evaluation/operations/model_comparison.csv) |
| [Reliability](../evaluation/operations/reliability.png) | [Ten passes](../evaluation/operations/reliability.csv) |
| [Observed validation findings](../evaluation/operations/observed_errors.png) | [Finding counts](../evaluation/operations/observed_errors.csv) |

Regenerate the CSVs and figures from the project root with `python -m evaluation.operations.build` using the project environment and Matplotlib. The analysis reads the original frozen CSVs and calls no models. [Source file hashes](../evaluation/operations/source_register.csv)
