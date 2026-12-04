# CityCare web portal

Case Study 137, Variant B. CityCare is a local academic prototype for synthetic sanitation reports in Indore. The resident site and officer workbench use React, TypeScript, Vite and the existing FastAPI and SQLite backend.

## Run it locally

Start FastAPI in one terminal and Vite in another, both from the project root.

```sh
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```sh
npm --prefix frontend ci
npm --prefix frontend run dev -- --host 127.0.0.1
```

Vite serves the UI at `http://127.0.0.1:5173` by default and proxies API requests to FastAPI on port 8000. The production build and local preview use the same API proxy. [Vite preview proxy documentation](https://vite.dev/config/preview-options.html#preview-proxy)

## Resident and officer flows

- **Submit and track.** Residents confirm the report is invented and choose English, Hindi or Hinglish. FastAPI assigns the ID, hashes a random private tracking key and queues the ticket. The latest receipt stays in the current browser tab and can be saved as a text file. The tracking key travels in a request header. The public response contains status and an officer-approved reply when available.
- **Officer queue and review.** The workbench signs in with the existing local officer token from the private environment configuration. The token lives in page memory. Search tickets by ID, complaint or queue, filter them and page through backend results. A review shows the reported issue, urgency reason, proposal, validation gates and current draft. Officers can start processing, correct an assessment, edit the draft, return it, reject it or approve its saved revision. An unsaved edit disables approval in the browser. FastAPI verifies the current version and digest on approval.
- **Batches.** Download a CSV template, upload from disk and check the preview. The UI validates case IDs, languages, duplicate IDs and model options before registering the batch. Select the size of each processing run and resume queued cases under the same batch ID.
- **Evidence and logs.** The model page shows the pinned settings, a same-case development integration observation and recorded API attempts. The fairness view groups recorded case-level checks by language and ward and shows planned held-out coverage from the manifest. Matching-group fairness and held-out model accuracy remain pending. Urgency analytics and officer decisions use current SQLite records. Tickets, issue routes, fairness cases, model checks, officer decisions and the audit trail can be downloaded as CSV.

## Media credit

The homepage photograph is [Rajwada Palace, Indore, by Bernard Gagnon](https://commons.wikimedia.org/wiki/File:Rajwada_Palace,_Indore.jpg), licensed [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). It is resized and cropped in the interface. The building icon is the prototype's own interface icon from Lucide.

## Verification

The production build and Python tests run with `npm --prefix frontend run build` and `.venv/bin/python -m unittest discover -s tests -v`. The browser workflow test uses a real FastAPI HTTP server and temporary SQLite storage with a deterministic model double. It verifies resident submission and private tracking, officer token handling, search and pagination, processing, editing and approval, public reply release, batch upload, officer assessment, return and rejection, all reports, and a CSV download. Browser layouts were checked at 1,440 px, 375 px and 320 px. A separate live browser smoke used the fast Gemini model on one invented development complaint in temporary SQLite storage. It recovered from an HTTP 503 on classification with the existing bounded retry, passed the seven pre-review gates and saved a draft awaiting officer review. No officer action was taken in that live smoke.
