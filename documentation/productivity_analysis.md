# CityCare productivity and prompt improvement

## What the 30-case evidence measures

The manual baseline template and the historical portal batch contain the same 30 complaint IDs and the same raw complaint text. No completed manual timing export was found in the accessible project and document folders. The manual baseline template and paired quality scorecard have no completed entries. The initial workflow snapshot had 26 drafts awaiting review, four manual holds and zero officer decisions. The existing 30 worked examples were authored by AI and have no operator timings. [Manual baseline](../evaluation/manual/manual_baseline_30.csv) · [Evaluation protocol](manual_evaluation.md) · [AI-worked examples](../evaluation/manual/ai_draft_worked_examples_30.csv)

The officer subsequently approved all 30 replies. The mean registration-to-approval interval was **4 h 54 min 4 s**. It includes the historical batch queue, corrections and time awaiting sign-off. Active operator time is a separate measure. [Officer approval records](../evaluation/productivity/officer_approvals_30.csv) · [Updated timing summary](../evaluation/productivity/productivity_summary.csv)

**There are zero usable end-to-end pairs.** Average manual time, total time saved, percentage improvement and final-artifact quality differences are unmeasured. Their CSV cells are blank. Machine checkpoints, provisional draft scores and final officer evaluation each have their own fields.

## Best-case manual planning scenario

An optimistic planning example allocates **2 minutes per complaint**, or **60 minutes for 30 complaints**. It assumes 20 seconds to read, 40 seconds to classify and route with evidence, 40 seconds to draft and correct the response, and 20 seconds for an immediately available officer to check and approve it. The scenario assumes a reviewer familiar with the routing policy and no queue wait, interruptions or returned cases.

These values are assumptions for the academic demonstration. The 2-minute figure is neither a measured human baseline nor a lower bound for the cohort. The historical AI registration-to-approval times include actual queue and sign-off delays, so this scenario does not support a savings calculation. [Illustrative scenario CSV](../evaluation/productivity/manual_best_case_scenario.csv)

## Observed automation time

| Recorded interval | Cases | Mean | Median |
| --- | ---: | ---: | ---: |
| Processing start to first draft or hold | 30 | 88.91 s | 120.94 s |
| Processing start to reviewable draft | 26 | 99.32 s | 121.57 s |
| Processing start to manual hold | 4 | 21.24 s | 7.88 s |
| Registration to first draft or hold, including batch queue | 30 | 38.00 min | 40.52 min |

These are wall-clock differences from the audit events. The 30 processing intervals add up to 44 min 27.34 s, and the first registration to the last checkpoint spanned 61 min 35.09 s. The interval from processing start captures model work, validation, automated corrections and in-process waits. Registration to checkpoint also captures the batch queue and pauses. Ten failed stage gates were logged. A shorter hold can reflect an early failure that still leaves all the officer work outstanding. The batch used Gemini and free fallback providers after a rate limit. [Per-case timing evidence](../evaluation/productivity/productivity_analysis.csv) · [Timing summary](../evaluation/productivity/productivity_summary.csv) · [Timing chart](../evaluation/productivity/before_after_time.png)

## Observed draft quality

The earlier AI audit and Codex second pass used the project’s 2 / 1 / 0 / U rubric. Here U means the dimension could not be verified. The following scores are the second pass on the originally saved AI drafts. A final-artifact rubric set for both conditions is pending.

| Criterion | Full credit (2) | Partial (1) | Zero (0) | U |
| --- | ---: | ---: | ---: | ---: |
| Classification | 25 | 0 | 4 | 1 |
| Urgency | 19 | 4 | 3 | 4 |
| Routing | 20 | 0 | 6 | 4 |
| Response quality | 24 | 2 | 0 | 4 |
| Safety | 19 | 3 | 4 | 4 |
| Transparency | 26 | 0 | 0 | 4 |

The second-pass total averaged 10.35/12 among 26 fully scorable cases. The first pass averaged 10.54/12 on the same 26. The difference reflects reassessment of the same artifacts. Exact automated classification matched the AI-worked reference on 25/30 cases, urgency on 21/30 and department plus queue on 20/30. These full-cohort denominators include unavailable outputs. Exact field matches and rubric credit report different aspects of quality. A plausible urgency label can still lose rubric credit for its reason. [Rubric](../evaluation/manual/rubric.csv) · [Individual rubric scores](../evaluation/productivity/rubric_scores.csv) · [Exact draft decision matches](../evaluation/productivity/draft_decision_accuracy.csv) · [Quality chart](../evaluation/productivity/before_after_quality.png)

## Final approved-artifact audit

A separate Codex rubric pass examined the saved, officer-approved revisions for all 30 cases. Sixteen were scored correct and 14 partly correct against the worked references. The 14 routine replies still said review was pending after reply approval, so response quality received partial credit. The mean was 11.53/12. This is a post-correction assessment against references used in the corrections. It does not estimate held-out model accuracy or measure a manual-versus-assisted quality difference. [Approved-artifact scores](../evaluation/productivity/approved_artifact_scores_30.csv)

## Completing a comparable measurement

Keep the same 30 complaints and use one recorded start and approval endpoint per condition. For the manual condition, the offline reviewer's first reveal gives the start, and the saved draft gives a useful interim timestamp. Record a genuine officer's approval time in UTC, the officer identifier and a reference to the approval evidence in [manual approvals](../evaluation/productivity/manual_approvals.csv). Keep the approved manual replies separately for grading. For the assisted condition, preserve the portal's original registration and genuine approval events. Use the timestamps to measure validation, corrections and waiting through approval. Keep human active operator time separate if it is timed prospectively. The existing manual stopwatch ends at draft save.

Score the final artifacts with the same [quality scorecard](../evaluation/manual/quality_scorecard_30.csv) and record evaluator provenance. The productivity mean and median use the matched complete pairs. Total savings is the sum of manual time minus assisted time on those pairs. Percentage improvement is total savings divided by total manual time for those same pairs. For each quality dimension, report the mean difference and full-credit percentage-point difference on the pairs where both artifacts are scorable. Also report each sample size. Rejected, held or unfinished cases retain their actual status and stay visible outside the approval-time denominator.

With the completed evidence, rerun this command using the actual local export paths. The optional flags load completed measurements and assessment records. The command reads officer events without creating any.

```sh
python -m evaluation.productivity.build \
  --baseline /path/to/manual_baseline_completed.csv \
  --manual-approvals /path/to/manual_approvals_completed.csv \
  --final-scores /path/to/quality_scorecard_completed.csv
```

The dates of this historical batch and any later approvals matter. Approval recorded well after the study includes real queue dwell. For a controlled comparison, schedule both conditions with comparable review windows and record external interruptions. Repeating the same complaint can make the second attempt faster through familiarity or make it more cautious after an earlier error. Related scenarios amplify that effect and the original manual-first sequence was not followed in the available records. A future study should counterbalance condition order across operators, record case order and use a reviewer who sees the artifacts in shuffled order. Apply the same policy, scope and interruption rules to both conditions. The 30 set is synthetic, the references for the draft scores are AI-authored, providers changed during the run, and the first and second audit passes disagree on some wording and safety judgments. These observations do not establish the productivity of municipal officers in Indore.

## Reflection on the two prompt iterations

The most useful change was writing out the four urgency thresholds in v2. On the same 18 development cases, correct urgency went from 12 to 14. Classification and JSON compliance stayed at 18/18. The Hindi and Hinglish sharps examples improved, while the English version of that hazard still crossed the high-to-critical boundary. The v2 triage quality score fell slightly from 4.000 to 3.944 out of 4 after one evidence excerpt failed the exact match. I would keep the clearer thresholds and check the wording as carefully as the label.

The six extra multilingual examples in v3 left classification and JSON compliance unchanged, but urgency fell to 13/18. They did little to clarify the boundary that caused the remaining errors. All three versions treated contained drain pooling as low where the provisional reference used medium. I would test a few development-only examples that specifically contrast flowing drains with impaired drainage and distinguish potential exposure from active severe harm. The measured median API times were 5.00, 1.48 and 1.42 seconds for v1 to v3. These are observed request times from a small experiment and do not show that the prompt edits caused a speedup. [Prompt versions and measurements](prompt_optimization.md) · [Controlled improvement log](../evaluation/prompt_optimization/improvement_log.csv)

The live workflow showed why a good draft is only an intermediate milestone. It produced 26 reviewable drafts and kept four cases on hold, but the second-pass review still found issues with urgency reasons and safety wording. I would retain v2 as the frozen combined-prompt result, keep the officer gate, and measure time spent on review, edits and approval as first-class events in the next version. That would show whether faster suggestions actually reduce operator effort after corrections. The portal run used the split operational chain, while the two iterations tested the combined main prompt. Their quality scales and timings cover different tasks. [Workflow validation](validation_fairness_audit.md)
