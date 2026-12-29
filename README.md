# Nexora Agent Studio — enterprise multi-agent orchestration

Original portfolio demo by Hrishabh Dubey. A fictional consulting company uses a single request interface to route business questions to research, proposal and cross-sell specialists. All records and case studies are synthetic.

## What works

- LangGraph `StateGraph` supervisor, conditional routing, specialist nodes, a bounded supervisor loop, structural evaluation and final response.
- Programmatic tools: client lookup, sector-based case retrieval, service matching and source evidence.
- Multi-intent requests, session-scoped client context (last 10 turns, in memory), execution trace and explicit validation.
- Browser UI and FastAPI API, with offline deterministic outputs; optional OpenAI-based intent selection and proposal drafting.
- Unknown client handling and source reference checks. The evaluator checks structure/provenance only, not factual accuracy.
- If LangGraph is unavailable, the **local-fallback** runner executes the same node functions and reports that runtime explicitly in the UI/API. This is not itself LangGraph.

## Setup (Python 3.11 or 3.12 recommended)

From this directory:

**Windows PowerShell**
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

If PowerShell blocks activation, run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then `.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8001`.

**macOS/Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Open http://localhost:8001. Swagger API: http://localhost:8001/docs.

For the minimal offline runner only, install `requirements-demo.txt` instead. The server automatically selects LangGraph when installed; otherwise the UI says **local-fallback**. Set `AGENT_RUNTIME=langgraph` to require the real graph (startup fails if unavailable), or `AGENT_RUNTIME=local` to use the fallback explicitly.

### Optional model mode

Copy `.env.example` to `.env` (the full requirements include python-dotenv). Set:
```
AI_MODE=openai
OPENAI_API_KEY=your-own-key
OPENAI_MODEL=gpt-4o-mini
AGENT_RUNTIME=langgraph
```
Use a chat-completions model available to your API account. Provider calls incur usage charges. Local mode makes no network calls. Restart the server after changing configuration. No API key is included. If using minimal requirements, set environment variables directly instead of relying on .env.

## Demo walkthrough

1. Enter **Generate a proposal for BluePeak Retail and recommend cross-selling opportunities.**
2. Observe the supervisor dispatch both agents. The proposal uses the Retail case history and the service catalog; cross-sell matching excludes existing engagements.
3. Expand evidence records, inspect the node sequence and validation checks.
4. Ask **Summarize the client background** in the same session; the client context is reused.
5. Start a new session and ask **Draft a proposal**; the system requests a client instead of guessing.

## Graph

```mermaid
flowchart TD
  A[User request] --> S[Supervisor: plan / route]
  S -->|research pending| R[Research + lookup tools]
  S -->|proposal pending| P[Proposal + service tools]
  S -->|cross-sell pending| C[Cross-sell + matching tools]
  R --> S
  P --> S
  C --> S
  S -->|no pending agents| V[Structural validation]
  V --> F[Final response with evidence]
```

## REST API

```bash
curl -X POST http://localhost:8001/api/run -H "Content-Type: application/json" -d '{"query":"Research BluePeak Retail and draft a proposal"}'
```

Send the returned `session_id` with follow-up requests. `GET /api/health` reports the actual runtime and AI mode. `GET /api/clients` lists synthetic clients.

## Render deployment

Deploy as a Python web service using the Free compute plan, with build command `pip install -r requirements.txt`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and health path `/api/health`. Set `AGENT_RUNTIME=langgraph` and `AI_MODE=local`. No database or API key is needed. The instance may sleep after inactivity; session context is not persistent.

## Tests

```bash
python -m unittest discover -s tests -v
```
Offline tests cover dispatch, evidence, cross-sell exclusion, context, missing clients and HTTP behavior. The LangGraph equivalence test runs only when LangGraph is installed. The OpenAI mode requires a real key and is not exercised by automated tests.

## Project structure

- `app/engine.py`: graph, specialists, tools, evaluator and local runner.
- `app/main.py`: FastAPI routes and bounded session memory.
- `data/consulting.json`: fictional client, service and engagement data.
- `web/`: responsive browser UI, no frontend build tooling.
- `tests/`: API and engine tests.
- `PORTFOLIO.md`: suggested Upwork case-study copy.

## Limitations / production hardening

This is a synthetic-data portfolio demo, not a production deployment. Do not enter personal or confidential information. Public hosting uses the real LangGraph runtime with offline deterministic routing and drafting; no paid model API is required. Session state is transient and single-process; add authenticated, durable per-user state, role-based tool access, rate limiting, observability, model-output validation, prompt-injection testing, human review and proper evaluation datasets before deploying to real users. Optional model-generated proposals can contain unsupported statements even with source checks. Review them. No actual commercial quotes or client results are claimed.
