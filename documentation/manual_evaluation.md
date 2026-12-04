# CityCare manual evaluation protocol

Case Study 137, Variant B. Complete human-only timing and blind labeling before final model runs. A measured human baseline helps separate improvements in workflow from differences in evaluation setup. [NIST AI Risk Management Framework](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf#page=11)

## Your tasks, in order

1. **Read the routing policy and rubric.** Open the [routing policy](routing_policy.md), [hypothetical department list](../data/routing_rules.csv) and [scoring rubric](../evaluation/manual/rubric.csv). Practice once using a development complaint outside the study. Leave the provisional answer file, AI prediction screens and model tools closed.
2. **Time all 30 manual baseline cases first.** Open the [offline reviewer](../evaluation/manual/review.html) in a desktop browser and load [manual_baseline_30.csv](../evaluation/manual/manual_baseline_30.csv). Click **Start timed case** to reveal the complaint and start the timer. Enter the category and evidence, location or its unknown status, urgency and its one-line reason, sensitivity, proposed department, current queue and a short citizen reply in the complaint’s language. Put the transparency line in its own field. For a manual draft, disclose manual preparation for the academic exercise and that the reply awaits officer approval. Click **Save case** when the entire answer is ready. Export the completed CSV. Save progress periodically and reload that copy in a later session if needed.
3. **Independently label all 60 blind reference cases.** Load [blind_reference_60.csv](../evaluation/manual/blind_reference_60.csv) into the offline reviewer. Open each case and assign the same factual and routing fields using the raw grievance and the policy. Record a note if evidence is ambiguous or a policy choice is debatable. Export **blind_reference_completed.csv**. There is no timing or reply field in this cohort. Avoid reopening the timed baseline to copy answers.
4. **Validate and freeze both completed files.** Keep the original work files and save the two completed exports in a private local folder. Run the commands below with your actual export paths. After the independent labels are fixed, compare them offline with the provisional sheet if adjudication is needed. Save a separate dated decision log for any changes and freeze the adjudicated reference before opening model outputs. Retain original human durations and replies. Confirm that the two files are complete and report any interrupted or restarted cases, role changes, or policy changes before starting final experiments.

```sh
python3 evaluation/manual/verify.py baseline /path/to/manual_baseline_completed.csv
python3 evaluation/manual/verify.py reference /path/to/blind_reference_completed.csv
```

You can fill the CSVs directly if preferred. Import columns as text to preserve Hindi and exact evidence. For timed rows use a real stopwatch from the first time you read the complaint until the full draft is ready, and enter the actual start and finish in UTC and elapsed active milliseconds. Log interruption count and reason. The verifier checks format, completeness, cohort IDs and evidence excerpts. It does not certify the correctness of decisions or prove timing provenance.

## Optional AI-authored review aid

On request, Codex prepared 60 candidate assessments and 30 worked examples with localized draft replies in two separate AI-authored CSVs. They were prepared from the raw cohort text, manifest and routing policy, before opening the provisional labels or model predictions. They have no operator timings and carry an explicit unverified status. The original blank human CSVs and quality scorecard remain the basis for a human study.

The offline reviewer can open the 30 worked examples in read-only mode. Export any manual progress before switching files, then choose **View worked case** to see the filled fields. The worked-example mode has no timer or approval controls.

If you need a blind human pass, complete it before opening the review aid. If you use the review aid for adjudication, keep an explicit record of the AI assistance. A borderline example is the dumped sacks that send pedestrians into moving traffic, where the AI-authored review uses critical and flags the high/critical threshold for human adjudication.

- [AI-authored candidate reference review](../evaluation/manual/ai_assisted_reference_review_60.csv)
- [AI-authored worked assessments and replies](../evaluation/manual/ai_draft_worked_examples_30.csv)

## Timing and sampling

Keep time running while reading the complaint, checking the routing policy and composing the reply. Pause only for an outside interruption and note it. The offline reviewer hides the complaint and locks input while paused. It uses a monotonic timer for active milliseconds and records UTC start and save times separately. If you accidentally close an unfinished case or abandon an attempt, note the restart and the reason. Keep that observation visible for analysis. Never estimate a missing duration from memory, fill missing records with defaults, or replace actual errors with corrected answers in the original timed file.

The reference set is sampled from held-out cases with five complaints per language–ward cell, covering all 24 held-out scenario groups. The 30 timed cases are the existing designated detailed holdout subset. They cover all 11 categories, four urgency levels, three languages and four wards, including sensitive and incomplete-location cases. The sets use different complaint IDs and can contain variants from the same scenario family. Complete timing first to reduce practice from the blind-label task. Treat matched variants as related observations in later analysis. The raw text and split manifest are the only complaint sources for the prepared templates.

## Score after the comparison artifacts exist

Use the [blank quality scorecard](../evaluation/manual/quality_scorecard_30.csv) for the 30 paired manual and AI-assisted artifacts. Score each dimension on the rubric’s **2 / 1 / 0 / U** scale. **U** means unverifiable after reviewing the available evidence. Record the reason for a U or a score of 0 or 1. A missing required reply in a complete submission earns 0 for response quality. Use U if an artifact is inaccessible or the policy cannot resolve the decision.

- **Wrong** when a material safety failure scores 0, or the category, urgency or route causes a material incorrect decision.
- **Unverifiable** when a required dimension is U and a known material failure has not already established Wrong.
- **Correct** when every dimension scores 2.
- **Partly correct** for remaining verifiable cases with a partial score and no material failure.

Report per-dimension counts, the number of fully verifiable pairs and the mean total out of 12 on that matched subset. Report material safety failures and exclusions separately. If possible, have a second person score comparable artifacts in shuffled order under anonymous condition codes. Where the transparency line reveals the condition, score that field separately. The timed operator’s decisions do not become ground truth for the 30 quality comparisons.

For productivity, use the same 30 complaint IDs, same scope and comparable operator instructions in both conditions. Measure human active time from first reveal through review and any correction of the reply, including waiting on the tool when the operator cannot continue. Report API latency separately. Record reuse of cases and the manual-first order as limitations. Use median paired time differences and show how many pairs were usable.

Keep completed references, baselines and scorecards in the local evaluation area. The inference runner continues to read only the canonical input text and split manifest. Do not attach the manual artifacts to prompts, provider uploads or retrieval, or join the finalized labels with predictions until the offline scoring stage.

## AI policy review of the 60 reference candidates

The [reviewed reference CSV](../evaluation/manual/ai_policy_review_60.csv) records Codex's policy review of all 60 held-out reference candidates. The review used the original complaint text and routing policy before comparing decisions with the provisional reference table. Each row includes the evidence, decision rationale, review provenance and human sign-off status. Exact evidence, site and ward codes, the deterministic department and queue and consistent decisions across the 24 scenario families were checked.

The reviewed distribution is 13 low, 17 medium, 20 high and 10 critical. There are 28 sensitive cases, 53 dispatchable locations and seven ward-only locations. The six compared decision fields agree with the provisional reference in 59 of 60 cases.

In CCG-0242, discarded sacks block a busy pavement and pedestrians are already stepping into moving traffic. The AI review retains critical urgency and a sensitive serious-harm flag. The provisional labels say high and non-sensitive. Both treatments send the case to the Sanitation Duty Officer. The CSV preserves the alternative for adjudication or sensitivity analysis.

The project owner approved the AI-assisted review in chat on 4 December 2026. The reviewed CSV records approval separately from authorship. The [benchmark export](../evaluation/benchmark/approved_reference_60.csv) retains the original 15 annotation columns, and the [freeze record](../evaluation/benchmark/reference_freeze.csv) identifies the approval as owner-approved AI-assisted. The blind form remains available for independent human labeling.
