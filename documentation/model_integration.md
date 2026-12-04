# Gemini API integration

Verified against Google’s official documentation on **4 December 2026**. These configurations were compared on the same 60 held-out cases. The [held-out benchmark](model_benchmark.md) selected Gemini 3.1 Flash-Lite with minimal thinking for main v2 triage.

| Configuration | Stable model identifier and reasoning level | Published token limits | Standard text pricing in USD per million tokens |
| --- | --- | --- | --- |
| Fast | `gemini-3.1-flash-lite`, `MINIMAL` | 1,048,576 input and 65,536 output | Free tier $0 input and $0 output. Paid $0.25 input and $1.50 output. [Model](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite) · [Pricing](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite) |
| Reasoning | `gemini-3.5-flash-lite`, `HIGH` | 1,048,576 input and 65,536 output | Free tier $0 input and $0 output. Paid $0.30 input and $2.50 output. [Model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) · [Pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) |

Output pricing includes thinking tokens. Both models document native structured output support. The client sends a structural JSON schema and then validates against the full Draft 2020-12 contract locally, including CityCare conditions that the provider subset does not enforce. For main v1, batches also verify verbatim evidence, case and issue IDs, ward evidence and the summary selector. These checks still leave semantic review to the evaluator. [Structured output](https://aistudio.google.com/docs/structured-output) · [Thinking levels](https://aistudio.google.com/docs/thinking) · [REST request and usage fields](https://aistudio.google.com/api-reference/generate-content/generate-content)

Google applies request-per-minute, input-token-per-minute and request-per-day limits **per project**, with daily quotas resetting at midnight Pacific time. Check the active quotas for both model IDs in AI Studio. The official docs identify the dashboard as the source for project-specific numbers and note that available capacity can vary. The key authenticates model access. The project-specific quotas also require a signed-in dashboard view and were not independently checked. [Rate-limit documentation](https://aistudio.google.com/docs/rate-limits) · [Project limits dashboard](https://aistudio.google.com/rate-limit)

For India’s unpaid API use, Google’s terms permit using inputs and outputs to improve its products and allow human review. Submit only the invented academic complaints and the documented development examples. Keep credentials, real personal information, confidential material, and the private evaluation files local. Requests set `store: false` for the endpoint’s request logging setting. The unpaid data terms still apply. [Gemini API terms](https://aistudio.google.com/docs/terms#data-use-unpaid) · [REST request logging field](https://aistudio.google.com/api-reference/generate-content/generate-content)

## Credentials and first connection

One **Google AI Studio Gemini API key** can authenticate both models, subject to the project’s access and quotas. Verify that its project shows Free tier and has no active Cloud Billing link. Create or retrieve the key in AI Studio and store it only in the project-root `.env` (copied from [the example](../.env.example)) or inject it into the process environment. Set `CITYCARE_GEMINI_FREE_TIER_CONFIRMED=yes` in the same source as the key after verifying the project. The confirmation is a local guard. The generation response does not independently verify the key’s project billing status. The client has no billing-management or paid fallback path. It sends standard non-streaming generation requests to the two pinned IDs and disables redirects, grounding and tool use by omitting those features. [API keys](https://aistudio.google.com/docs/api-key) · [Free-tier billing](https://aistudio.google.com/docs/billing)

```sh
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m evaluation.model_batch smoke
```

The smoke command sends one neutral structured probe per model and prints sanitized status, timing and the provider-reported usage fields. It sends no dataset rows. The existing local key authenticated after you confirmed the project is Free tier with Cloud Billing disabled. The [connectivity evidence CSV](../evaluation/model_connection_checks.csv) records the actual probes, including HTTP 503 responses and timeouts on the earlier Gemini 3.8 Flash and 3.6 Flash candidates. We pinned Gemini 3.5 Flash-Lite with high thinking after its live JSON probe returned HTTP 200 with reported thinking tokens. The fast and reasoning configurations each passed a live neutral JSON probe with the same key. Both pinned configurations also passed main v1's JSON schema and evidence checks on the same invented development case, `CCG-0045`. These observations are connectivity and integration checks. Local automated tests use transport and checkpoint doubles and produce no model evaluation records.

## Resumable local batches

```sh
.venv/bin/python -m evaluation.model_batch run --run dev-fast --split development --model fast --max-cases 5
.venv/bin/python -m evaluation.model_batch run --run dev-reasoning --split development --model reasoning --max-cases 5
.venv/bin/python -m evaluation.model_batch export --run dev-fast > dev-fast-results.csv
.venv/bin/python -m evaluation.model_batch export --run dev-fast --attempts > dev-fast-attempts.csv
```

- [The batch CLI](../evaluation/model_batch.py) runs the main v1 prompt on the selected split, one complaint at a time. Only the current case ID and complaint text travel as runtime data. The manifest is used locally for split selection, and the CLI does not read reference labels. Use `--split held_out` only after blind label review and prompt freeze. These are local batches of standard requests, not provider Batch API jobs.
- Repeat the same command and run name to process the next pending cases. A local SQLite checkpoint in `.citycare-runs/` stores the run fingerprint, recorded attempts and terminal outcomes. A lock prevents simultaneous workers on the same run. It refuses to resume under changed model, model settings, inputs, prompt or rules. Failed cases are retained as failures. A crashed in-flight case has an unknown server outcome and remains blocked until explicitly resubmitted via `--requeue-interrupted`. An intentional resubmission can repeat a provider call.
- Each process paces request starts at least five seconds apart. This is a local pacing choice, not a verified Google quota. The client uses a 45-second request deadline, with up to one retry on a timeout, selected server errors, a repairable invalid output, or a short rate-limit wait. It honors `Retry-After` and Google `RetryInfo`; longer quota waits checkpoint and pause the batch. A timeout retry can repeat work on the server. Authentication, configuration and unsupported-model errors pause without a retry or a provider switch.
- CSV exports record per-case elapsed time and per-attempt HTTP status, elapsed time, reported prompt, output, thinking, cached and total tokens. Blank usage means the provider did not report that count. Application logs include only the pinned model, attempt number, failure code, HTTP status and timing. Keep checkpoints and exported synthetic predictions local. No usage or output is synthesized for a failed call.

## Operational fallback providers

The portal tries Gemini first, then Groq, OpenRouter, and OpenAI Platform when their routes are enabled. It switches providers only for connection errors, unavailability, rate limits, or provider access errors. Schema and evidence failures still follow the original validation and officer-review rules. A successful fallback is preferred for the remaining stages of that case. The audit records the actual model, provider and attempt status. The original Gemini benchmark uses its pinned client directly and does not switch models.

| Provider | Default model | How to enable |
| --- | --- | --- |
| Groq | `qwen/qwen3.8-27b`, reasoning off | Set `GROQ_API_KEY` and set `CITYCARE_GROQ_FREE_TIER_CONFIRMED=yes` only after checking that the key belongs to the Free plan. |
| OpenRouter | `baidu/ernie-5.5-flash-preview:free`, reasoning off | Set `OPENROUTER_API_KEY`. The app requires a `:free` model slug and sends a zero-price ceiling. |
| OpenAI Platform | `gpt-6-luna`, reasoning off | Set `OPENAI_API_KEY`. Paid API requests are disabled until `CITYCARE_OPENAI_PAID_ENABLED=yes` is explicitly set. |

Set credentials in the private project-root `.env`, using [the template](../.env.example) for names. Both the provider and model are recorded per attempt. All three use JSON mode plus the existing strict local JSON Schema and evidence gates. Synthetic complaints are the only authorized dataset for this prototype. [OpenRouter free model](https://openrouter.ai/baidu/ernie-5.5-flash-preview:free) · [OpenRouter routing and price caps](https://openrouter.ai/docs/guides/routing/provider-selection) · [Groq limits](https://console.groq.com/docs/rate-limits) · [OpenAI model](https://developers.openai.com/api/docs/models/gpt-6-luna)

Groq is the first fallback because its published Free-plan allowance for this model is 1,000 requests per day and 8,000 tokens per minute. OpenRouter publishes 50 free requests per day for accounts that have purchased under $10 in credits. The provider can apply additional limits to an account or endpoint. The Groq route paces requests using recent reported usage and a 7,500-token local rolling budget. Normal fallback completions have a 1,536-token ceiling. Requests with more than 3,500 bytes of runtime input keep the 4,096-token ceiling so longer tickets can return complete structured outputs. These are caps, so actual token counts come from the audit. [Groq Free-plan limits](https://console.groq.com/docs/rate-limits) · [OpenRouter free limits](https://openrouter.ai/docs/api_reference/limits)

After configuring a fallback, resume the existing validation batch with the command below. It honors the stored Gemini wait while permitting an available alternative. Audit any such continuation as a mixed-provider workflow. Report Gemini-only measurements separately.

```sh
.venv/bin/python -m evaluation.validation.run --fallback-during-gemini-pause
```
