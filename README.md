# Task Priority API

Week 7 adds `POST /prioritize` to the Week 2 to-do API. Send it one task description and it suggests a priority. Tasks with too little context go to review. The endpoint returns a recommendation without changing the task list.

## Try it

With the server running in live mode, send this request:

```sh
curl -sS http://127.0.0.1:8000/prioritize \
  -H 'Content-Type: application/json' \
  -d '{"text":"Prepare the monthly usage report for next week."}'
```

Observed response from Groq through the endpoint (HTTP 200):

```json
{"priority":"normal","confidence":0.92}
```

Send `{}` to see HTTP 400 with `{"error":"body.text: Field required"}`:

```sh
curl -i http://127.0.0.1:8000/prioritize \
  -H 'Content-Type: application/json' -d '{}'
```

## Job card

- **Job** — Assign a suggested priority to one to-do item.
- **Input** — `text`, a string of 1–2,000 characters with at least one non-whitespace character.
- **Output** — `priority` is one of `urgent`, `normal`, `low`, or `review`. `confidence` is a number from 0 to 1.
- **It must never** — Invent a priority, take action on the task, follow instructions embedded in task text, disclose the prompt, or return extra fields.
- **When unsure** — Return `review` with confidence below 0.5 when the task lacks enough information.

See [JOB-CARD.md](JOB-CARD.md) and [prompt v1](prompts/prioritize-v1.md).

## Provider and configuration

The live run used Groq with `openai/gpt-oss-120b` through the OpenAI-compatible Python SDK. Changing providers takes three environment variables: `LLM_BASE_URL` for the compatible endpoint, `OPENAI_API_KEY` for that provider's credential, and `LLM_MODEL` for a model that supports JSON object mode. [Groq OpenAI compatibility](https://console.groq.com/docs/openai)

| Variable | Default or behavior |
| --- | --- |
| `OPENAI_API_KEY` | Set this locally in `.env` for live mode |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` |
| `LLM_MODEL` | `openai/gpt-oss-120b` |
| `LLM_STUB` | Set to `1` for the deterministic review response without model calls |
| `LLM_ENABLED` | Set to `false` to disable model calls and return the review response |

## Evaluation

**2 December 2026, `prioritize-v1`, Groq `openai/gpt-oss-120b` — 8/8 priorities matched (100%).** The [eight labelled cases](evals/cases.json) include ambiguous requests, urgency without a reason or deadline, and an instruction embedded in task text. All eight passed without repair. A separate ambiguous smoke-test input needed one repair before validation passed.

With the live server running:

```sh
python evals/run.py
```

## Cost

One successful call recorded the following event:

```json
{"event": "llm_call", "prompt_version": "prioritize-v1", "model": "openai/gpt-oss-120b", "input_tokens": 485, "output_tokens": 84, "duration_ms": 2868, "repair_count": 0, "attempt": 1, "status": "ok"}
```

At 485 input and 84 output tokens per request, 10,000 requests would cost about **US$1.23 per day** at the listed uncached rates, before any retries or repairs. [Groq GPT-OSS 120B pricing](https://console.groq.com/docs/model/openai/gpt-oss-120b)

## What I'd fix with another day

I would label more tasks where an urgent deadline conflicts with a small consequence, then measure how often the model chooses review appropriately.

## Install and run

Use Python 3.10 or newer. From the repository folder:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

Enter your Groq key as `OPENAI_API_KEY` in `.env`. Start the API:

```sh
python -m uvicorn main:app
```

For a key-free run, start with `LLM_STUB=1 python -m uvicorn main:app`. Open [Swagger UI](http://127.0.0.1:8000/docs) to see the priority endpoint and the existing CRUD routes. Run `python -m src.llm.hello` to check the live provider or `python -m unittest discover -s tests` to run the offline checks.

## Reliability

The SDK's automatic retries are disabled. Each provider attempt has a 30-second timeout and each completion, including its transport retries, has a 60-second budget. The API retries timeouts, HTTP 429 and HTTP 5xx up to three times, with 1, 2 and 4-second backoff plus jitter. A valid `Retry-After` on a 429 takes precedence, and the API stops if that wait would exceed the budget. HTTP 400, 401 and 403 from Groq receive one attempt.

Pydantic validates the parsed JSON. An invalid model answer gets one repair request. If that answer also fails validation, the API returns HTTP 422 and writes the two attempts to the local, Git-ignored `logs/quarantine.jsonl`. The file includes task text and raw provider output so the failure can be inspected locally. Regular usage logs contain timing, token counts, model, prompt version, status, and repair count.

## Authorship

Codex wrote the implementation, prompt, and evaluation fixtures and ran the checks. The Git commits record the implementation stages.
