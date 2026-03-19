# Mini Agent Orchestrator

A lightweight, event-driven order-processing agent built with **Python / FastAPI**.  
It exposes a single API endpoint that accepts natural-language requests, uses an LLM
(OpenAI) to plan a sequence of actions, and executes them asynchronously with
built-in guardrails.

```
"Cancel my order #9921 and email me the confirmation at user@example.com."
```

---

## Architecture

```
POST /process  ──►  Planner (OpenAI)  ──►  DAG Orchestrator  ──►  Tools
                        │                        │
                   NL → steps               step state machine
                   (JSON DAG)            pending → running → completed
                                                          └→ failed
                                         dependent steps → skipped
```

### Components

| Module | Responsibility |
|---|---|
| `app/planner.py` | Calls OpenAI to decompose a natural-language request into a DAG of typed steps |
| `app/orchestrator.py` | Executes the DAG respecting dependencies; each step transitions through a state machine (`pending → running → completed / failed / skipped`) |
| `app/tools.py` | Mock async tool implementations (`cancel_order`, `send_email`) with a tool registry |
| `app/schemas.py` | Pydantic models for request, response, steps, and results |
| `app/config.py` | Environment-based settings via `pydantic-settings` |

### Data flow

1. **`POST /process`** receives a natural-language string.
2. **Planner** sends the string to OpenAI (`gpt-4o-mini` by default) with a system prompt describing the available tools. The LLM returns a JSON object containing a list of steps, each with an `id`, `tool`, `params`, and `depends_on` (dependency references to other step IDs).
3. **Orchestrator** initialises every step as `pending`, then iterates:
   - Steps whose dependencies are all `completed` are moved to `running` and executed concurrently via `asyncio.gather`.
   - On success → `completed`. On failure → `failed`.
   - Any `pending` step that depends on a `failed` or `skipped` step is immediately marked `skipped`.
4. The response includes a UUID `request_id`, overall `success` flag, a human-readable `message`, and the full execution trace (status, result, and duration of each step).

---

## State Handling

All state is **request-scoped and in-memory**. There is no database or persistent queue.

Each request creates a dict of `StepResult` objects keyed by step ID. The orchestrator mutates these in-place as it progresses through the DAG. This keeps the system simple and stateless between requests — every call to `POST /process` is fully independent.

The step state machine has five states:

| State | Meaning |
|---|---|
| `pending` | Not yet started; waiting for dependencies |
| `running` | Currently being executed |
| `completed` | Tool returned success |
| `failed` | Tool returned failure or raised an exception |
| `skipped` | Not executed because a dependency failed |

---

## Async Design

- **FastAPI async route**: The endpoint handler is `async def`, so it never blocks the event loop.
- **`openai.AsyncOpenAI`**: The planner uses the async OpenAI client for non-blocking LLM calls.
- **Async tools**: Both `cancel_order` and `send_email` use `asyncio.sleep` to simulate I/O without blocking.
- **Concurrent execution**: The orchestrator uses `asyncio.gather` to run all "ready" steps (those whose dependencies are satisfied) in parallel within each iteration. For the `cancel_order → send_email` workflow this is sequential, but the design supports parallel execution of independent steps without code changes.

---

## LLM Unreliability

| Risk | Mitigation |
|---|---|
| API timeout / transient error | Retry once with exponential backoff (2 s) |
| Bad JSON or markdown wrapping | `response_format: {"type": "json_object"}` forces the model to return valid JSON |
| Schema mismatch | Every step is validated with Pydantic; invalid output triggers one retry |
| Retries exhausted | A `PlanningError` exception returns HTTP 422 with a clear message |

---

## Guardrails

`cancel_order` has a **20 % simulated failure rate** (random). When it fails:

1. The step is marked `failed` in the execution trace.
2. All dependent steps (e.g. `send_email`) are marked `skipped` — they are **never called**.
3. The response returns `success: false` with a message describing which step failed and which were skipped.

---

## Getting Started

### Prerequisites

- Python 3.11+
- An OpenAI API key

### Install

```bash
pip install -r requirements.txt
```

### Configure

Create a `.env` file (or copy the template):

```bash
cp .env.example .env
```

Edit `.env` and set your key:

```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

### Run

```bash
uvicorn app.main:app --reload --port 8000
```

### Try it

```bash
curl -s -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{"request": "Cancel my order #9921 and email me the confirmation at user@example.com."}' | python3 -m json.tool
```

**Success response** (80 % of the time):

```json
{
  "request_id": "a1b2c3d4-...",
  "success": true,
  "message": "All steps completed successfully.",
  "steps": [
    {"step_id": "step_1", "tool": "cancel_order", "status": "completed", "duration_ms": 502.1, ...},
    {"step_id": "step_2", "tool": "send_email",   "status": "completed", "duration_ms": 1001.3, ...}
  ]
}
```

**Failure response** (20 % of the time):

```json
{
  "request_id": "e5f6g7h8-...",
  "success": false,
  "message": "Step 'step_1' (cancel_order) failed: Order cancellation failed. Service unavailable. | Skipped dependent step(s): step_2",
  "steps": [
    {"step_id": "step_1", "tool": "cancel_order", "status": "failed", ...},
    {"step_id": "step_2", "tool": "send_email",   "status": "skipped", ...}
  ]
}
```

### Run Tests

```bash
pytest tests/ -v
```

---

## Project Structure

```
├── app/
│   ├── __init__.py
│   ├── main.py            # FastAPI app, POST /process endpoint
│   ├── planner.py         # OpenAI chat completion → DAG of steps
│   ├── orchestrator.py    # DAG runner with step state machine
│   ├── tools.py           # cancel_order, send_email (async mocks)
│   ├── schemas.py         # Pydantic models
│   └── config.py          # Settings (OPENAI_API_KEY, OPENAI_MODEL)
├── tests/
│   ├── conftest.py        # Dummy API key for test env
│   ├── test_tools.py
│   ├── test_orchestrator.py
│   └── test_endpoint.py
├── .env.example
├── requirements.txt
└── README.md
```
