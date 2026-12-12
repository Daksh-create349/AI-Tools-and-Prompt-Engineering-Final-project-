# CityCare backend API

Case Study 137, Variant B. This is a local academic prototype for invented sanitation complaints. The React portal uses the public `GET /api/health` for readiness. Public submission and receipt-based tracking are available at `/api/public/grievances`. Officer case, review, batch, export and analytics routes use local officer bearer credentials. All configured officers share access to the prototype's restricted queue. Officer identity is taken from the server's token lookup and is recorded with each action. Keep the server bound to loopback for this local authentication setup.

Start the backend from the project root.

```sh
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` and use the **Authorize** control with the token in the private `CITYCARE_OFFICER_TOKENS` mapping, or use an `Authorization: Bearer …` header. The setup uses the existing Gemini key in `.env` and the [environment template](../.env.example) for configuration. `GET /api/health` tests database access separately from any model call.

## Endpoints

| Method and path | Behavior |
| --- | --- |
| `POST /api/grievances` | Register and process a synthetic complaint by default. Supply a unique `case_id` in `CCG-0000` format, `complaint_text`, `language` (`english`, `hindi` or `hinglish`), `synthetic: true` and optional `model` (`fast` or `reasoning`). Use `?process=false` to queue it. Resubmitting the same case and fields returns the existing ticket. A changed payload for the same ID conflicts. |
| `POST /api/grievances/{case_id}/process` | Claim a queued case and run the chain. SQLite prevents two requests from claiming the same case. |
| `POST /api/grievances/{case_id}/retry-draft` | Reprocess only the draft once for an existing routed wording hold with no saved draft. Existing gates and route history are preserved. The new draft still awaits a decision. |
| `GET /api/grievances` and `GET /api/grievances/{case_id}` | List tickets with status filtering and pagination, or track one case with its urgency reason, queues, issue routes, current draft, gates and officer actions. |
| `POST /api/batches` and `GET /api/batches/{batch_id}` | Register a list of grievances in one transaction and inspect member status. |
| `POST /api/batches/{batch_id}/process?limit=3` | Process a bounded number of queued members sequentially. Repeat with the same batch ID to process remaining queued members. A rate limit checkpoints the pause and holds its affected case for review. |
| `POST /api/public/grievances/{case_id}/follow-ups` | Add a resident message with the same `X-Tracking-Key` used for tracking. Send `message` and a fresh `request_id` UUID. Retry the same request ID and text if the response is lost. The tracking endpoint includes the conversation. |
| `POST /api/grievances/{case_id}/follow-ups` | Send an officer message to a ticket with a public receipt. The message is visible immediately to the receipt holder. The body uses the same fields as the resident endpoint. |
| `POST /api/grievances/{case_id}/follow-ups/review` | Mark resident messages through a displayed `through_id` as reviewed. The officer queue supports `follow_up_pending=true`. Later messages remain unread. |
| `PUT /api/grievances/{case_id}/assessment` | Authorized manual adjudication for a held, returned or reviewable ticket. Supply `expected_version`, `reason` and the existing `classification_output`, `extraction_output`, and `sensitivity_output` objects under `classification`, `extraction` and `sensitivity`. The backend reruns the mechanical gates and CSV routing. A processing ticket left by an interrupted worker can be recovered here after 15 minutes without an update. |
| `PUT /api/grievances/{case_id}/draft` | Create or revise the current reply with `expected_version`, `message` and `reason`. The API validates the wording and records who edited the draft. The revision always awaits review. |
| `POST /api/grievances/{case_id}/decision` | Record explicit `approved`, `rejected` or `returned` with `expected_version` and `reason`. When a current draft exists, supply its `route_revision`, `draft_revision` and `draft_sha256` (the returned draft's `digest`). A stale revision returns HTTP 409. Rejection and return can also record a case decision before a draft exists. |
| `GET /api/grievances/{case_id}/audit` | Return the chronological case audit events, including escalation, gate failures, route changes and officer actions. |
| `GET /api/analytics` | Return operational status, urgency, language and ward counts, processing times, proposed departments and provisional issue urgency by category. |
| `GET /api/exports/{kind}.csv` | Export `tickets`, `routes`, `stages`, `drafts`, `officer-actions` or `audit`. These are local operational records. The ticket summary omits raw complaint text. Stage exports contain synthetic prediction evidence and reported token usage. |

## Gates and approval

The service uses the [split v1 chain](../prompts/README.md#chain-interfaces-and-validation-gates), with contracts checked on both sides of each model call. It validates exact evidence substrings, issue alignment, the urgency summary and fairness finding references. The backend applies the [routing CSV](../data/routing_rules.csv) to each issue. A concrete priority cue can alert the duty queue while later stages are still pending. An input cue alone does not assign a model urgency. Contact-like input is held before storage of complaint text or any model call. A synthetically attested input still depends on the operator using invented complaints.

The automatic chain shares **one repair retry per case**. Invalid gates become explicit manual holds when the retry is used, or immediately for nonrepairable failures, quota pauses and substantive fairness findings. Mechanical checks verify evidence references. An officer still judges semantic correctness. Automated drafts use approved generic wording in the requested language, which bounds the claims they can make. Officer edits are checked for format and common unsafe claims and require a fresh decision.

Ticket tracking shows the approved reply. The website and Telegram include the AI-drafting disclosure when an AI-authored draft is approved as written. If an officer changes the wording and saves a new revision, the public reply omits that line. The officer workspace and audit log retain the draft provenance. `handoff_ready` is a simulated release indicator for a resolved route, with a dispatchable location and a classified issue. An officer can approve a clarification reply on an unresolved route while the field handoff stays held. CityCare stores the versions and the review decision in SQLite and has no external delivery connector.

## Verification

Run the software tests separately from evaluations.

```sh
.venv/bin/python -m unittest discover -s tests -v
```

The tests use temporary databases and model doubles. A separate integration smoke ran the live fast model on one synthetic development case, `CCG-0045`, in a temporary database. All seven pre-review gates passed, a draft was saved, and the API returned `awaiting_review` with field handoff held. This was a connectivity and workflow check. The [dataset evaluation protocol](dataset_review.md) covers the later held-out evaluation.

FastAPI lifespan and local test handling follow the [FastAPI testing documentation](https://fastapi.tiangolo.com/advanced/testing-events/). SQLite connections use explicit transaction boundaries for case claims and officer writes. [Python sqlite3 transaction control](https://docs.python.org/3.12/library/sqlite3.html#transaction-control)
