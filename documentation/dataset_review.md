# CityCare dataset and blind label review

Dataset version 1.0 uses 30 authored sanitation scenarios. Each has an English, Hindi (Devanagari) and Hinglish (Roman Hindi mixed with English) rendition. Each rendition is placed in all four synthetic wards, giving 12 observations per scenario group. Within a language, only the ward changes. Across languages, the phrasing changes while the reported conditions are intended to remain equivalent. All site codes and ward codes are invented. The records contain no resident identities or contact details.

The development set contains six scenario groups and 72 complaints. The held-out set contains 24 other groups and 288 complaints, covering every routing category and urgency level. The 30-case detailed subset is inside the held-out set with ten cases per language and seven or eight per ward. The [dataset information CSV](../data/dataset_information.csv) lists counts and the structural audit.

Matched variants are related observations. Evaluate language comparisons within the same scenario and ward, and ward comparisons within the same scenario and language. Keep any later variants of the same scenario in its existing split. Report the number of scenario groups alongside row counts, and treat the dataset as a controlled test of the policy. Its case mix cannot estimate the prevalence of urgent complaints in Indore.

## Files and access

- [Raw grievances](../data/raw_grievances.csv) holds complaint IDs, city and complaint text.
- [Evaluation manifest](../evaluation/evaluation_manifest.csv) holds split membership, scenario group, language, ward, spelling-variation flag and detailed-audit membership. It is for local evaluation coordination.
- [Provisional reference labels](../evaluation/provisional_reference_labels.csv) holds the expected category, urgency, evidence, sensitivity and routing by ID. Keep it local and separate from AI inputs.
- [Dataset information](../data/dataset_information.csv) documents provenance, observed distributions and the validation status. It is an administrative artifact.

Import CSV files as UTF-8. The supplied CSVs use a UTF-8 BOM to help spreadsheet programs recognize Hindi text.

## Review the labels independently

For the final CityCare experiments, use the fixed 60-case blind cohort and complete the 30-case timed baseline first. [Manual evaluation protocol](manual_evaluation.md)

1. Read the [routing policy](routing_policy.md) and [routing rules](../data/routing_rules.csv). From the project root, create a blank review sheet from the raw text and split manifest. The export never opens the provisional reference file.

   ```sh
   python3 evaluation/dataset_tools.py blind-review --selection held_out > held_out_blind_review.csv
   ```

   Use `--selection detailed` for the 30 detailed cases or `--selection development` to create labels for prompt examples. Use the 30 detailed cases for the later scored audit and independently label at least 50 cases for the separate label-accuracy requirement. Review the full holdout before treating all 288 labels as verified.

2. Fill the review columns before opening the provisional references. Select the category code, urgency, sensitivity triggers, proposed department and current queue. Record the stated location and whether there is enough detail to dispatch. Give each urgency a single sentence backed by the complaint and put unclear interpretations in review notes. A ward with no usable site is `ward_only`. A complaint that supplies the mock site code and its ward is `dispatchable` for this dataset.

3. Save the completed blind review, then join it locally to the provisional references by `complaint_id` using a spreadsheet lookup. Compare category, urgency, location status, sensitivity and routing directly. Compare location evidence, triggers and urgency reasons for meaning and grounding. Record disagreements and which label the policy supports in a dated copy. Check all matched variants if a label changes. Freeze the reviewed labels before seeing model outputs. Retain the independent sheet and the adjudicated copy as separate records.

## Export model inputs and recheck the data

```sh
python3 evaluation/dataset_tools.py audit
python3 evaluation/dataset_tools.py model-input --selection development > development_inputs.csv
```

Only the model-input export is intended for model inference. It carries the complaint ID for correlation and the complaint text itself. Send one complaint at a time for fairness comparisons. Keep the reference CSV, manifest, reviewer sheet and dataset statistics out of prompts, uploads and retrieval. Use the development set to iterate. After freezing the prompt and reviewed labels, export `--selection held_out` for evaluation and join model outputs to reviewed labels offline.

The audit checks ID joins, required fields, normalized duplicates, split isolation, matched cells and mechanical agreement with the routing policy. It cannot establish translation equivalence or prove a reason is semantically supported. The independent review addresses those questions.
