# CityCare end-to-end workflow QA

## Live review queue

Open the [officer ticket queue](http://127.0.0.1:5173/#/officer/tickets) and sign in with the configured local officer token from `CITYCARE_OFFICER_TOKENS` in the project-root `.env`. Filter by **Awaiting officer review** for saved drafts and **Manual review** for stopped or unresolved tickets.

1. Open a ticket and compare its complaint, urgency reason, evidence excerpts and proposed routing.
2. Enter a reason for your action. To revise the reply, edit its wording and save the draft. Review the new revision before deciding.
3. Use **Approve reply**, **Return for edits** or **Reject**. A manual hold without a route requires an officer assessment before a reply can be written. A failed draft on a routed ticket can be replaced directly.
4. Approval binds the current route, draft revision and digest. Release follows that explicit decision. Public tracking for resident submissions shows the reply after approval. Batch-imported tickets are accessible in the authenticated officer workspace.

The live QA batch uses persistent `data/workflow_qa.sqlite3`. The dashboard and export commands read this same database. Fixture approvals from software tests used disposable databases.

## Live method

The primary batch used 60 raw synthetic complaints from the fixed cohort, with 20 examples in each language and five examples in each language–ward cell. It covers 24 scenario families, including ambiguous standing water, missing site details, spelling variation, suspected contamination and worker safety. Six [supplemental complaints](../evaluation/workflow_qa/supplement.csv) added one fully missing-location case and one located routine case in each language. Labels stayed offline. Requests used the selected `gemini-3.1-flash-lite` model with minimal thinking and the operational split prompts. The separately benchmarked combined main v2 prompt covers triage only. The live portal adds sensitivity, fairness, deterministic routing and reply drafting.

The worker submits the fixed cohort through FastAPI, then processes one queued member per API call. SQLite persists intake, model and validation outcomes, retries, route revisions, draft revisions and officer events. The batch keeps its original queue when resumed. An early provider rate limit caused a pause, after which local pacing changed from 2.5 to 4.5 seconds between outbound starts. Provider quotas apply per project. [Gemini rate limits](https://aistudio.google.com/docs/rate-limits)

## Observed live results

| Measure | Count |
| --- | ---: |
| Grievances processed | 66 |
| English, Hindi and Hinglish | 22 each |
| Drafts awaiting officer review | 62 |
| Cases held for manual review | 4 |
| Actual officer decisions and finalized replies | 0 |
| Stage validation records | 469 |
| Recorded provider attempts | 341 |
| Combined validation, audit and routing records | 1,461 |

All 66 passed intake and classification. Location and urgency passed for 64, and the sensitivity stage flagged 34 of those cases. The 64 successful extractions comprised 54 dispatchable sites, seven ward-only locations and three without a location. The three no-location cases all went to Central Sanitation Triage with draft requests for a public landmark. All six earlier wording holds passed targeted draft-only reprocessing and retained their original failure records.

Final holds were CCG-0052 and CCG-0036 for provider rate limits, CCG-0270 for unsupported extraction evidence and CCG-0259 for the fairness review gate. Other provider failures included two HTTP 503 responses and two timeouts. An offline cross-check of successful urgency extractions against the approved reference sheet found three changed urgency labels in the primary cohort. Officer review remains necessary for semantic correctness.

The live run used the unbilled Free tier. Malformed JSON and forced failure cases were tested with software fixtures. Those fixtures are separate from the live CSVs and made no officer decisions in the real QA queue.

## Readiness check for the 66-ticket review queue

The [readiness checklist](../evaluation/workflow_qa/officer_review_readiness.csv) covers the saved 66-case QA cohort. The check replayed current JSON contracts, exact complaint excerpts, the CSV route, the saved queue, and draft revision, digest, language and disclosure checks against the local SQLite records. All 62 existing drafts passed. This confirms mechanical readiness for review. The officer still judges whether the evidence supports the assessment and whether the wording is suitable for release.

The checklist puts the four existing holds first and records why each stopped. Of the 62 drafts, 29 still say the grievance is awaiting review, 27 use a priority-review acknowledgment, and six request a public landmark. The review notes identify the relevant checks for each ticket. The read-only audit made no provider calls and recorded no officer actions. The 30 signed replies in the separate designated cohort are documented in the [approval CSV](../evaluation/productivity/officer_approvals_30.csv).

## Software checks and fixes

- The officer review panel now exposes validated issue, location, urgency and sensitivity excerpts. The assessment form prefills the available evidence and sensitivity triggers when an officer corrects a case.
- Officer-entered revisions now show a disclosure that identifies who entered the wording. Model-authored drafts retain the corresponding AI-assisted disclosure. The release event records the displayed disclosure.
- The live run exposed reply wording errors, particularly in Hindi. The request now constrains decoding to the approved localized notice, while the local gate continues checking exact wording. An authenticated draft-only recovery reuses the existing validated route once for eligible earlier holds and records a new audit event.
- Twenty-one backend tests passed and the frontend production build succeeded. Local transport fixtures tested malformed provider JSON, HTTP 503, retry exhaustion, quota pauses and schema-valid fabricated evidence. The full flow held each unresolved failure for an officer. The missing-location case stayed in central triage. The approved clarification in the fixture left field handoff held.
- Browser fixtures tested resident submission and private tracking, officer authentication, ticket filtering, drafts, edits, approval, return, rejection, batch processing, reports, CSV export and the narrow layout. A live read-only browser check exercised officer login and the rule that unsaved edits disable approval.

## Exports and resuming

[Processed grievances](../evaluation/workflow_qa/processed_grievances.csv) records each case, current status, routing, validation summary and current reply. [Decision log](../evaluation/workflow_qa/decision_logs.csv) includes ordered gate results, audit events and rule-based route decisions. [Officer reviews](../evaluation/workflow_qa/officer_reviews.csv) contains actual recorded officer actions only, so it has just its column headers before the first action.

To reopen the same local queue, run the backend and frontend in separate terminals from the project root.

```sh
.venv/bin/python -m uvicorn evaluation.workflow_qa.server:app --host 127.0.0.1 --port 8000
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

From the project root, `.venv/bin/python -m evaluation.workflow_qa.run` resumes the primary batch. Add `--supplement` for the supplemental batch. Use `.venv/bin/python -m evaluation.workflow_qa.export` to refresh the three CSV snapshots. The portal's officer decision export reads current actions directly.
