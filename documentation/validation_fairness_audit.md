# CityCare operational validation and fairness audit

## Evidence and reference provenance

The accuracy and matched audit use 60 synthetic holdout grievances from the live Gemini portal QA batch. The reference is the frozen AI-assisted review approved by the project owner. The independently labeled blind sheet is still blank. This report preserves that distinction. It uses the original QA snapshot so discrepancies visible during the run remain auditable. Two corrected production queue values are shown separately as retests.

The designated 30 form a separate holdout cohort. Their case-level ratings use AI-authored worked references that are open for human review. Gemini supplied the earlier traces. Configured free fallbacks resume the batch after its Gemini rate limit. The CSV identifies the actual provider and model per accepted stage. Treat its results as operational mixed-provider evidence and keep the 60-case Gemini comparisons separate.

## 60-case accuracy

| Measure | Exact match out of 60 | Matches among cases with a value |
| --- | ---: | ---: |
| Classification | 56/60 | 56/60 |
| Urgency | 55/60 | 55/58 |
| Location | 58/60 | 58/58 |
| Proposed department | 52/60 | 52/56 |
| Operational queue | 49/60 | 49/56 |
| Sensitive-case flag | 51/60 | 51/58 |

Classification compares the full category list, so splitting one reference complaint into two tickets can fail even when one category is correct. Urgency is the top issue's level. Location compares status, ward and reported site identifiers. Routing compares the observed queue separately from service ownership. Unavailable outputs are shown explicitly. The all-case denominator includes them, while the available-only denominator measures the outputs that actually reached the stage.

The sensitive-case flag had 27 true positives, 24 true negatives, seven false positives and no false negatives among produced flags. One positive and one negative reference had no produced flag. Precision was 27/34 and recall among produced positive-reference cases was 27/27. Treat the two missing predictions separately. The largest rule errors concerned sewer or food contamination reports marked with unsupported sensitive triggers.

[Language breakdown](../evaluation/validation/accuracy_by_language.csv) · [Ward breakdown](../evaluation/validation/accuracy_by_ward.csv) · [Accuracy graph](../evaluation/validation/accuracy_by_group.png)

## Matched cases

The language comparison holds the ward and scenario family fixed while changing the dataset’s translated wording. The ward comparison holds language and every other complaint character fixed after replacing the ward code. A location prediction still needs to track the correct ward. Both comparisons count only reference-invariant pairs, and unavailable outputs are shown separately. The unit is a field check. Multiple fields and pairs can share a case or scenario, so the counts are dependent.

- Nine language pairs yielded 49 comparable field checks, four discrepancies and five unavailable checks. The four differences arose from two pairs in one school entrance scenario. The English variants added a separate street-cleaning ticket for litter linked to a missed bin collection, while the matched Hindi or Hinglish variants kept the issue as one collection ticket. The extra issue also changed the department list. This warrants a review of issue-splitting consistency across translations.
- Eighteen ward pairs yielded 103 comparable field checks, three historical discrepancies and five unavailable checks. The three differences trace to two tickets that kept their temporary review queue after a successful draft retry. The repaired workflow restores the saved routing queue. Both existing, unreviewed cases were repaired and read back without recording an officer decision. All 103 available ward field checks matched after those two corrections. The overall historical queue result was 49/60. Substituting only the two directly verified repairs yields 51/60.
- These tests detect differences in related synthetic complaints under the recorded workflow settings. They do not establish demographic fairness in Indore or isolate language as the cause of all differences. Provider nondeterminism, translation choices, correlated scenarios and sampling coverage limit the conclusion. [CheckList paper](https://doi.org/10.18653/V1/2020.ACL-MAIN.442) · [NIST AI Risk Management Framework](https://doi.org/10.6028/NIST.AI.100-1)

[Matched-pair rows](../evaluation/validation/fairness_audit.csv) · [Matched graph](../evaluation/validation/matched_fairness.png) · [Queue repair retest](../evaluation/validation/queue_retest.csv)

## Designated-case review and error log

The scorecard contains expected and actual outputs, the evidence or lack of it, six dimensions scored 2, 1, 0 or U, and an overall rating of **correct**, **partly correct**, **wrong** or **unverifiable**. Full-case ratings give precedence to a known material wrong result. An incomplete case without a known material error is unverifiable. Rows with an unavailable dimension have a blank total. The reviewer may fill the four human columns after checking the complaint, expected output, actual output and AI assessment. Avoid editing the AI or observation columns. The audit script retains human overlays when the underlying evidence is unchanged. Scorecard review does not approve any citizen reply.

The error log distinguishes reference disagreements, confirmed unsupported narrative, gate rejections, provider errors and the queue defect. It reports a live retry or software recheck only where observed. Some earlier gates recorded the failure code while dropping the rejected payload. Those rows state the missing original. A missing original cannot be reconstructed from a later success.

A separate ERNIE stage retest used the original complaint and saved classification output plus one generic instruction on evidence and uncertainty. Six examples passed the extraction gate and, on inspection, removed the documented unsupported assertion. The comparison changes both model and instruction and provides no causal evidence about either change alone. [Targeted retest CSV](../evaluation/validation/targeted_retests.csv)

[Designated scorecard](../evaluation/validation/validation_30_cases.csv) · [Error and retest log](../evaluation/validation/hallucination_log.csv) · [Officer queue](http://127.0.0.1:5173/#/officer/tickets)

## Designated batch result

The complete 30-case batch reached a terminal workflow state. There were **26 drafts awaiting review** and **4 manual holds** at export. Review decisions below are AI rubric ratings and never finalize a ticket. Workflow states were 26 awaiting review, 4 manual review.

The provisional ratings were 16 correct, 2 partly correct, 8 wrong, 4 unverifiable. A fully numeric rubric total was available for 26 of 30 cases, with a mean of 10.54/12. Accepted model-stage attributions were 102 from Groq, 15 from OpenRouter, 16 from Gemini. Some held cases had earlier valid predictions. The error log records 83 findings across the primary and designated runs, including retries, model disagreements and known software defects. Repeated attempts and overlapping metrics may create multiple rows for one case.

[Final designated scorecard](../evaluation/validation/validation_30_cases.csv) · [Error and retest evidence](../evaluation/validation/hallucination_log.csv)

## Case-by-case AI second pass

Codex reviewed all 30 designated cases against the original complaint, accepted workflow outputs and CityCare policy. The second pass records a case-specific rationale, rubric scores, recommended category, urgency, sensitivity, location and route, plus suggested reply wording. The original scorecard and its human review columns remain available.

| Second-pass result | Cases |
| --- | ---: |
| Correct | 14 |
| Partly correct | 4 |
| Wrong | 8 |
| Unverifiable | 4 |

Fourteen drafts are recommended for retention. Ten cases need assessment changes, two need both assessment and reply changes, and four need a manual assessment before any reply decision. The second pass downgraded CCG-0061 because worker nonresponse supports critical risk without confirming entrapment. It also downgraded CCG-0041 because the complaint locates the dump off the road without specifying that it is immediately beside the road.

These recommendations were authored by AI. The review did not record an officer action, finalize a reply, or replace the pending human review fields.

[Case-by-case AI review and suggested corrections](../evaluation/validation/ai_case_review_30.csv)
