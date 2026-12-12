# CityCare Portal

**Case Study 137, Variant B**  
**Student** Daksh Ranjan Srivastava, Roll no. 150096725087  
**Course** B.Tech CSE 2025–29, Semester III, AI and Prompt Engineering

CityCare is a sanitation reporting and tracking preview for Indore. A resident can report a problem in English, Hindi or Hinglish. The portal identifies the issue, extracts reported location details, estimates urgency and drafts a reply. Deterministic rules propose the route. An officer checks the evidence and makes the release decision.

The design workload is **3,500 grievances per month**. The dataset contains **360 invented complaints**, and the saved demo contains **96 synthetic tickets** across two separate runs. This project uses hypothetical departments and four synthetic wards.

[Flowchart](#grievance-flowchart) · [Reports and slides](#start-here) · [Run the demo](#run-the-saved-demonstration) · [Deployment preview](documentation/deployment.md) · [Architecture](#system-architecture) · [Results](#how-the-system-was-tested)

## Use CityCare on Telegram

Choose **Use on Telegram** on the homepage or grievance form to open the configured CityCare bot. Tap **Start → Report an issue**, choose English, Hindi or Hinglish for the complaint, then select or skip the zone. Send a sample complaint as text or a voice note. For voice, check the transcript and confirm it before submission. Save the ticket ID and private tracking key to check the status in Telegram or on the website.

The homepage includes an English and Hindi phone walkthrough. Play or pause it, or select a step to see an example conversation. The example runs locally and sends no messages. The buttons use the [official Telegram logo](https://telegram.org/tour/screenshots).

For a local installation, configure `TELEGRAM_BOT_TOKEN` and `CITYCARE_TELEGRAM_BOT_USERNAME` on the backend. The frontend reads the public bot link from `/api/channels`. If the channel is unavailable, the web form remains available.

## Follow up on a ticket

On the **Track Ticket** page, enter the ticket ID and private tracking key from either a web or Telegram receipt. Use **Add or correct details** to share a public landmark, update a detail, or answer an officer's question. The original report and any approved reply stay on the ticket.

In the **Officer workspace**, filter for tickets with new resident messages. Open a ticket to see the conversation, send a message the resident can read on the tracking page, or mark the resident's messages as reviewed. Use **Return for edits** for internal draft revisions and **Message the resident** when you need information from them.

## Grievance flowchart

[![CityCare flowchart from intake to AI triage, validation and rule-based routing. Failed checks can retry or go to an officer. An approved draft is visible in tracking. Returned drafts can be revised and rejected drafts stay withheld.](documentation/diagrams/readme_workflow.png)](documentation/diagrams/readme_workflow.svg)

Rounded shapes mark the start or an outcome. Diamonds mark decisions. Green hexagons mark human review.

The priority and sensitivity checks can alert the duty officer or restrict a ticket while the chain runs. A validated route and draft are saved for an officer to review. Approval makes the reply visible in ticket tracking. A clarification reply can be approved while a field handoff remains held for incomplete location or unclassified issues. The audit log records the checks, route changes and officer actions.

[Editable Mermaid](documentation/diagrams/readme_workflow.mmd) · [Full workflow with escalation and audit branches](documentation/diagrams/workflow.svg) · [Workflow design](documentation/workflow_design.md)

<details>
<summary>View the Mermaid flowchart</summary>

```mermaid
---
config:
  theme: base
  look: classic
  fontFamily: "Arial, sans-serif"
  markdownAutoWrap: false
  themeVariables:
    fontFamily: "Arial, sans-serif"
    fontSize: "16px"
    lineColor: "#4C6278"
    edgeLabelBackground: "#FFFFFF"
    clusterBkg: "#FFFFFF"
    clusterBorder: "#A8B9C8"
  flowchart:
    curve: linear
    htmlLabels: false
    wrappingWidth: 310
    nodeSpacing: 20
    rankSpacing: 22
---
flowchart LR
    accTitle: CityCare grievance flowchart
    accDescr: A synthetic complaint passes intake, AI triage, and validation. An officer resolves manual holds and must approve a current draft before it appears in ticket tracking.

    subgraph PREP["Intake and assessment"]
        direction TB
        START([Start]) --> INTAKE["1 · Synthetic grievances"]
        INTAKE --> INPUT{"Intake valid?"}
        INPUT -->|No| STOP([Intake blocked])
        INPUT -->|Yes| TRIAGE["2 · Classify and extract<br/>Issue, location, urgency and evidence"]
        TRIAGE --> CHECK["3 · Fairness and format checks"]
        CHECK --> PASS{"Checks pass?"}
        PASS -->|Retry available| RETRY["Retry once"]
        RETRY --> CHECK
        PASS -->|Manual hold| HOLD{{Officer resolves the case}}
        PASS -->|Yes| READY["Assessment ready"]
        HOLD -->|Resolved| READY
    end

    subgraph REVIEW["Routing and officer decision"]
        direction TB
        ROUTE["4 · Route and draft<br/>Apply CSV rules and validate reply"]
        ROUTE -->|On hold| HOLDREPLY{{Officer reviews the hold}}
        HOLDREPLY -->|Draft ready| OFFICER
        ROUTE -->|Draft ready| OFFICER{{Officer reviews current draft}}
        OFFICER --> DECIDE{"Officer decision"}
        DECIDE -->|Return| EDIT["Revise and recheck"]
        EDIT --> OFFICER
        DECIDE -->|Reject| WITHHOLD([Reply withheld])
        DECIDE -->|Approve| RELEASE([Reply visible in tracking])
    end

    PREP -->|Validated case| REVIEW

    classDef terminal fill:#E8F1F8,stroke:#315C83,color:#102840,stroke-width:1.5px
    classDef stage fill:#F2F6FA,stroke:#456986,color:#102840,stroke-width:1.5px
    classDef decision fill:#FFF4DE,stroke:#93712F,color:#3D2C13,stroke-width:1.5px
    classDef human fill:#E4F2EE,stroke:#38786A,color:#133D35,stroke-width:1.8px
    classDef held fill:#F8EAEC,stroke:#A35F6B,color:#5A2931,stroke-width:1.5px
    classDef action fill:#FFFFFF,stroke:#59758C,color:#102840,stroke-width:1.3px
    class START,RELEASE terminal
    class INTAKE,TRIAGE,CHECK,ROUTE stage
    class INPUT,PASS,DECIDE decision
    class HOLD,HOLDREPLY,OFFICER human
    class STOP,WITHHOLD held
    class RETRY,EDIT,READY action
```

</details>

## Start here

| What you are looking for | Open |
|---|---|
| Three-page submission report | [PDF](documentation/submission/CityCare_Final_Report.pdf) · [Editable DOCX](documentation/submission/CityCare_Final_Report.docx) |
| Expanded case-study report with AI concepts, diagrams and portal screenshots | [PDF](documentation/submission/CityCare_Expanded_Report.pdf) · [Editable DOCX](documentation/submission/CityCare_Expanded_Report.docx) |
| Six-slide project presentation | [Editable PPTX](documentation/submission/CityCare_Presentation.pptx) · [PDF](documentation/submission/CityCare_Presentation.pdf) |
| Problem canvas | [PDF](documentation/submission/CityCare_Problem_Canvas.pdf) · [DOCX](documentation/submission/CityCare_Problem_Canvas.docx) |
| Complete prompt library | [PDF](documentation/submission/CityCare_Prompt_Library.pdf) · [DOCX](documentation/submission/CityCare_Prompt_Library.docx) · [Runnable templates](prompts/README.md) |
| Technical handbook and evidence index | [PDF](documentation/submission/CityCare_Technical_Handbook.pdf) · [DOCX](documentation/submission/CityCare_Technical_Handbook.docx) |
| Student's professional project instructions | [Prompt log](promptlog.txt) |
| Requirements and evidence by phase | [Requirements](requirements.md) · [Progress](progress.md) |

Use the three-page report for the brief's 2–3 page deliverable. The expanded report explains the project from the problem and AI concepts through the application, measured findings and officer review. The presentation follows the supplied sample's sequence with an introduction, four content slides and a closing slide.

## What the project delivers

| Resident workspace | Officer workspace |
|---|---|
| Submit a synthetic grievance and receive a tracking receipt. | Open the queue and filter grievances by status, language or urgency. |
| Track a ticket and see its released reply when available. | Inspect quotes, routes, model-stage results and current draft wording. |
| Read the acknowledgment in the language used to file the grievance. | Correct assessments, revise drafts, return or reject replies, and record approvals. |
| See that sample reports are for the preview. | Compare model results, inspect matched fairness and view urgency analytics and decision logs. |

The same frontend supports live model processing and an evidence replay using the saved SQLite database. The replay demonstrates the user journey and already recorded decisions without consuming an API quota.

### Screenshots from the running portal

![CityCare homepage with reporting and tracking actions and the Rajwada Palace photograph](documentation/screenshots/01_home.png)

| View | What to look for |
|---|---|
| [Grievance submission](documentation/screenshots/02_grievance_intake.png) | Language selection, complaint entry and guidance about location and private details. |
| [Officer ticket queue](documentation/screenshots/03_ticket_queue.png) | Search, filters, urgency labels and the assigned queue. |
| [Approved reply](documentation/screenshots/04_approved_reply.png) | The saved Hindi acknowledgment for CCG-0235 and the evidence behind the triage. |
| [Sensitive case](documentation/screenshots/05_sensitive_escalation.png) | CCG-0039, marked critical and routed to the duty officer for restricted handling. |
| [Urgency analytics](documentation/screenshots/06_urgency_dashboard.png) | Reference and prediction counts, with ranking by urgent count and share. |
| [Decision log](documentation/screenshots/07_decision_log.png) | Recorded actions and reasons alongside export controls. |

Photo and interface credits are recorded in the [frontend guide](documentation/portal_frontend.md).

## Run the saved demonstration

From the CityCare project root, use Python 3.12 and Node.js 22. If the local Python environment already exists, reuse it.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)
```

For a fresh copy of the project, put your own private officer token in a root `.env` file. Use at least 32 letters, digits, underscores or hyphens. Replace the whole illustrative value below with your own token.

```dotenv
CITYCARE_OFFICER_TOKENS={"demo-officer":"replace-with-your-own-private-token"}
```

For normal web and Telegram intake, run the live portal with `.venv/bin/python -m uvicorn backend.serve:app --host 127.0.0.1 --port 8000`. The resident site, officer workspace and configured bot share `data/citycare.sqlite3`. See [deployment and storage](documentation/deployment.md).

For an isolated evaluation replay, copy the included synthetic snapshot if the replay database does not already exist. Run the replay instead of the live portal on this port. Telegram intake is disabled in replay mode.

```sh
if [ ! -e data/workflow_qa.sqlite3 ]; then
  cp data/demo/workflow_qa.sqlite3 data/workflow_qa.sqlite3
fi
.venv/bin/python -m uvicorn evaluation.workflow_qa.server:app --host 127.0.0.1 --port 8000
```

Open [the demo](http://127.0.0.1:8000). Go to **Officer access** and enter the token you set. The snapshot contains 96 synthetic tickets, including the 30 recorded approvals. Any new activity affects your local copy.

API keys are needed only when sending a new case to a live model. Store optional keys in the private `.env` or environment and use a verified free-tier project. See the setup and safety flags in [.env.example](.env.example) and the [model integration guide](documentation/model_integration.md).

### Three cases to demonstrate

1. **CCG-0235** shows a Hindi complaint about missed sweeping. Read the evidence behind medium urgency, its Street Cleansing route and the approved reply.
2. **CCG-0039** shows obstructed pavement and people stepping into moving traffic. Explain why it became critical, received restricted handling and went to the duty officer.
3. **CCG-0317** shows a mosquito report with a ward but no usable site. Explain the medium urgency and the request for a public landmark.

Then open **Urgency analytics**. Switch between **urgent count** and **urgent share** and compare the reference and prediction views.

## How the four stages work

1. **Validate the submission.** Preserve its case ID and reported language. Treat the complaint as untrusted text. Screen input for unexpected contact information.
2. **Classify and extract.** Identify one or more sanitation issues. Record short exact quotes for the issue and location. Assess urgency with a one-line reason drawn from the complaint. If the site is unknown, keep the uncertainty visible.
3. **Check format, evidence and fairness.** Validate the JSON structure, enums, case IDs and supporting text. A bounded retry can recover some format failures. Unsupported evidence or a persistent failure goes to review. Sensitive concerns can trigger restricted handling.
4. **Route, draft and review.** Route by the CSV rules, create a localized acknowledgment and hold it for officer review. The officer approves the current revision. A route change invalidates the older draft and requires a fresh approval.

[Full workflow Mermaid source](documentation/diagrams/workflow.mmd) · [Stage and checkpoint rationale](documentation/workflow_design.md)

<details>
<summary>Show the complete workflow with retry, hold and approval branches</summary>

![Full four-stage workflow with validation gates, escalation branches and approval audit](documentation/diagrams/workflow.svg)

</details>

## System architecture

[![CityCare architecture with the React frontend, FastAPI backend, model provider, SQLite and separate offline evaluation. Reference labels and approval records stay local.](documentation/diagrams/report_architecture.png)](documentation/diagrams/system_architecture.svg)

**React, TypeScript, Vite and Tailwind CSS** provide the resident and officer screens. **Python and FastAPI** enforce the workflow and expose the decision API. **SQLite** records claims, route and draft revisions, and audit events. **JSON Schema** constrains model output fields. **CSV** holds portable rules, complaints, reference labels and results. **Mermaid** records the diagrams as editable text.

The backend runs an operational chain with separate model calls for issue classification, extraction, sensitivity, fairness and draft composition. The combined **main prompt v2** was frozen for the controlled benchmark and reliability runs. Its results and the portal's split-chain results have separate evidence tables.

The model client records request time, tokens, provider, errors and retries. Transient failures can trigger a controlled retry and quota failures can pause a batch or use a configured free fallback. A batch checkpoint stores work already performed. A test fixture can exercise the same software gates without making a live model call.

[Detailed architecture SVG](documentation/diagrams/system_architecture.svg) · [Mermaid source](documentation/diagrams/system_architecture.mmd) · [API and data flow](documentation/backend_api.md)

## The key ideas in plain language

| Idea | What it means here |
|---|---|
| **Prompt library** | Separate instructions for separate jobs. Role describes who is responding, context supplies the rules, task says what to do, constraints limit the response, examples demonstrate it, and format describes the JSON. |
| **Placeholders** | The renderer fills tokens such as `[INPUT_JSON]` with the current case or policy. This lets the same prompt run on many complaints. |
| **Structured output** | A predictable JSON shape lets the backend read and validate category, location, urgency and evidence without parsing prose. |
| **Grounding** | Evidence must appear verbatim in the complaint. A location or hazard cannot be supplied solely from a model assumption. A human still checks whether the quoted text actually supports the conclusion. |
| **Deterministic routing** | Given a category and flags, the same CSV rule and precedence produce the same service owner and review queue. The model does not invent departments. |
| **Human in the loop** | The model proposes an assessment and reply. Only an authenticated officer can release the exact saved revision. |
| **Matched fairness test** | Change the language or ward while holding the rest of a scenario comparable. Look for changes in priority, category or routing that the policy cannot explain. |
| **Reliability test** | Run the same prompt on the same cases repeatedly. Count both agreement between outputs and matches to the reference. Repeating a wrong answer still counts as a correctness failure. |
| **Held-out evaluation** | Use one split to develop prompts and keep a separate split for tests. Related scenario variants stay together. |
| **Audit trail** | Keep the input, model-stage outcome, validation, routing and decision record so an evaluator can reproduce what happened. |

## Data, categories and routing

The dataset has **120 complaints per language**, **90 per ward**, **72 development** and **288 held out**. Thirty held-out cases form the detailed validation cohort. It includes related language and ward variants, uneven location detail, ambiguous reports, spelling variation, sensitivity triggers and all urgency levels. Raw complaints, test membership and reference labels use distinct files. Reference labels are kept out of model prompts.

[Raw grievances](data/raw_grievances.csv) · [Dataset information](data/dataset_information.csv) · [Evaluation manifest](evaluation/evaluation_manifest.csv) · [Dataset validation guide](documentation/dataset_review.md)

The eleven categories cover missed collection, dumping, street cleanliness, storm drains, sewer overflow, septic issues, public toilets, hazardous waste, dead animals, pests and unclassified reports.

| Urgency | Supported condition | Example |
|---|---|---|
| Low | Minor issue with limited impact | A few leaves at a storm grate that still drains |
| Medium | Contained or recurring issue, or unclear impact requiring follow-up | Repeated larvae sightings behind a fence with only a ward given |
| High | Substantial current exposure or disruption | Sewage crossing a busy pedestrian passage |
| Critical | Active or imminent serious harm | People already stepping into moving traffic because dumped sacks block the pavement |

Routing precedence is **high or critical to the duty officer**, **other sensitive cases to restricted review**, **unresolved items to central triage**, then **routine item to the proposed department**. The same category can be low or critical depending on the evidence. Location and language alone never determine urgency.

[All routing categories and rules](data/routing_rules.csv) · [Full urgency and sensitivity policy](documentation/routing_policy.md)

## Which complaint types were most urgent?

On the 60-case reference cohort, **30 cases were high or critical**.

![Urgent counts and percentages for the three leading categories](documentation/diagrams/report_urgency.png)

- **Sewer overflow and blockage** had the highest urgent volume: **6 of 9**. Four were critical.
- **Missed waste collection** had the highest urgent share: **5 of 7**, or **71.43%**.
- **Storm drain blockage and ponding** also had **5 urgent cases**, out of **8**.

Use **count** when planning review capacity and **share** when comparing severity within a complaint category. The selected model and the split workflow are measured separately against the same set. Their predictions produced 30 and 29 urgent cases, respectively. The operational figure included two cases with unavailable urgency. The rankings describe the synthetic cohort.

![Urgency distribution for the reference, selected model and workflow predictions](evaluation/operations/urgency_distribution.png)

[Category counts and rankings](evaluation/operations/urgency_by_category.csv) · [All-category chart](evaluation/operations/urgency_by_category.png) · [Category distribution chart](evaluation/operations/category_distribution.png) · [Operations report](documentation/urgency_operations.md)

## How the system was tested

| Evidence set | Result and how to interpret it |
|---|---|
| **18 development complaints** | The same inputs yielded 12/18 urgency matches on v1, 14/18 on v2 and 13/18 on v3. v2 changed only the urgency rubric. v3 added only multilingual examples. |
| **60 held-out complaints, paired model benchmark** | Gemini 3.1 Flash-Lite matched 56/60 urgency labels at 1.46 s median. Gemini 3.5 Flash-Lite with high thinking matched 50/60 at 6.04 s median. These compare the same test cases and the frozen prompt. |
| **60 operational accuracy records** | The split workflow matched 56/60 category labels and 55/60 urgency labels. The language and ward charts show the group denominators. |
| **Ten repeatability passes** | Across 90 attempts, 89 returned valid JSON, 88 passed evidence checks and 83 got all three triage fields correct. One request returned HTTP 503. |
| **66-case workflow run** | 62 reached a reviewable draft and four a manual hold. This run demonstrates operational validation, routing and draft creation. |
| **Separate 30-case approval cohort** | All 30 have recorded officer approvals. A post-correction audit rated 16 correct and 14 partly correct. The latter still used a pending-review acknowledgment after reply approval. |

The reference labels used for the benchmark were reviewed with AI assistance and approved by the project owner. The scorecards preserve that provenance. The post-correction approval audit compares against worked references and does not substitute for an independent held-out benchmark.

### Model comparison and prompt improvements

![Fast and reasoning model comparison on accuracy, median request time, and Standard cost projection](evaluation/operations/model_comparison.png)

Both Gemini profiles support structured output and were documented with 1,048,576 input tokens and 65,536 output tokens. The paired run used the free tier. Reported token use projects **$4.26** versus **$19.70** at Standard rates for 3,500 main calls. The estimate covers the main prompt only. The fast profile was selected because it matched more urgency labels with shorter observed median request time. Gemini, Groq and OpenRouter are recorded separately in the evidence where they supplied operational responses.

![Classification, urgency and quality results for prompt versions v1, v2 and v3](evaluation/prompt_optimization/score_comparison.png)

[Model output and cost evidence](evaluation/benchmark/) · [Comparison report](documentation/model_benchmark.md) · [Prompt changes](evaluation/prompt_optimization/improvement_log.csv) · [Prompt reflection](documentation/prompt_optimization.md)

### Fairness, errors and reliability

![Operational QA classification, urgency, location, department, routing and sensitivity accuracy grouped by language](evaluation/operations/accuracy_by_language.png)

![Operational QA accuracy grouped by the four synthetic wards](evaluation/operations/accuracy_by_ward.png)

Matched cases exposed issue-splitting differences across some languages. Three historical ward-linked field differences traced to two stale queue states, which passed the recorded software repair checks. Neither finding establishes fairness in actual Indore.

![Schema compliance and complete triage correctness over ten repeated passes](evaluation/operations/reliability.png)

![Observed errors grouped by finding type and validation run](evaluation/operations/observed_errors.png)

One recurring explanation problem illustrates the need for human review. The model inferred that a nearby collapse was caused by a chemical leak. The report gave proximity as evidence, so what caused the collapse remained uncertain. JSON checks alone cannot detect that semantic leap.

[Language and ward accuracy](evaluation/validation/) · [Matched-pair audit](evaluation/validation/fairness_audit.csv) · [Error and disposition log](evaluation/validation/hallucination_log.csv) · [Ten-run results](evaluation/reliability/reliability_10_runs.csv) · [Raw provider observations](evaluation/reliability/raw_outputs.csv)

### Approval and productivity

The genuine officer decisions are in the [30-case approval record](evaluation/productivity/officer_approvals_30.csv). Automated processing to the first draft or hold averaged **88.91 seconds**. Registration through approval averaged **4 h 54 min 4 s**, including queue and review wait. These measure different intervals. A separate two-minute manual planning scenario is illustrative. Paired manual time savings are outside the measured results.

[Timing records](evaluation/productivity/productivity_analysis.csv) · [Approved-artifact rubric](evaluation/productivity/approved_artifact_scores_30.csv) · [Productivity analysis](documentation/productivity_analysis.md)

## Responsible use and deployment decision

**Go for a supervised preview with sample reports.** Public deployment would require independent local evaluation, safeguards for personal data and evidence that the workflow is safe for real service use.

| Control | Implementation and evidence |
|---|---|
| Language and ward fairness | Compare group accuracy and matched complaints. Use these findings to improve the workflow within the synthetic study. [Fairness audit](documentation/validation_fairness_audit.md) |
| Privacy | Screen submissions for contact-like information. Send synthetic complaints to configured providers and keep reference labels local. [Model integration notes](documentation/model_integration.md) |
| Copyright | Credit the Rajwada Palace photo and its CC BY-SA 3.0 license in the portal. [Image credits](documentation/portal_frontend.md) |
| Human oversight and transparency | Route sensitive cases for restricted review, disclose how the reply was prepared and release the exact saved revision only after officer approval. [Approval controls](documentation/backend_api.md#gates-and-approval) |

## Folder map

```text
City Care/
├── backend/          FastAPI application, model clients, contracts and SQLite workflow
├── frontend/         React source, static assets and demo build configuration
├── data/             Synthetic grievances, routing rules and the saved demo snapshot
├── prompts/          Exact v1–v3 prompts, shared schema and request renderer
├── evaluation/       Benchmark, validation, reliability, operations and productivity evidence
├── tests/            Backend unit and workflow checks
├── documentation/
│   ├── diagrams/     Editable Mermaid files and rendered workflow and architecture
│   ├── screenshots/  Original screenshots from the running portal
│   └── submission/   Reports, presentation, canvas, handbook and prompt library
├── README.md         Start here
├── promptlog.txt     Full professional user prompts from the project
├── requirements.md  Requirements and linked evidence
└── progress.md      Dated implementation and verification log
```

The top-level `.env.example` lists supported configuration. Keep the actual `.env`, working logs and dependencies out of version control.

## Verify or develop further

```sh
.venv/bin/python -m unittest discover -s tests -q
npm --prefix frontend run build
```

For live development, run `backend.main:app` for a fresh database and start Vite with `npm --prefix frontend run dev`. To reproduce the saved charts, install Matplotlib in the evaluation environment, then run `python -m evaluation.operations.build`, `python -m evaluation.reliability.score --plots` or `python -m evaluation.productivity.build` from the project root. These builders read saved evidence. Check the corresponding evaluation guide before starting a new provider run.
