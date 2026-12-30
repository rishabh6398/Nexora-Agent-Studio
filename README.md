# Nexora Agent Studio

A portfolio demonstration of a consulting multi-agent workflow using only fictional client, case study and service records. FastAPI serves a browser UI and REST API; LangGraph executes an actual supervisor graph.

## What distinguishes the live model mode

- The supervisor uses a constrained structured LLM response to choose a known fictional client and one to three specialist agents.
- Each selected agent calls OpenAI function calling to choose allowlisted, server-scoped tools: client lookup, matching case studies, and service recommendations. The backend executes those tools, returns actual records, and requests a fresh structured, cited answer.
- Each request follows input normalization → deterministic input guardrails → session context → supervisor → client-scoped lexical retrieval → dispatcher → tool selection → tool execution → selected specialist. The dispatcher loops for each selected specialist; synthesis, structural output validation and final response follow. Blocked input goes straight to a safe response, before provider calls or retrieval. The guardrails are limited heuristics, not comprehensive moderation or jailbreak prevention. There is no arbitrary code execution, external web tool, email tool, or user-supplied tool destination.
- The browser streams actual node start/end/error events via POST /api/run/stream (NDJSON), including timings, retrieval rankings, selected tool names, returned source IDs and checks. Click a node to inspect each pass. The lexical ranker does not call an embedding model; live model mode generates answers from retrieved evidence and scoped tool responses. No artificial delays or model reasoning traces are shown.
- In memory, only the identified synthetic client ID is retained across follow-up turns. Context expires after 30 minutes of inactivity or an instance restart; no visitor prompts are stored in session memory.
- If no API key is configured, an explicitly labeled offline preview uses the deterministic node runner (LangGraph when installed). No claim is made that this is a live LLM.

## Setup

Python 3.12 recommended:

```bash
python -m venv .venv
# activate .venv (Windows: .venv\\Scripts\\Activate.ps1)
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Open http://localhost:8001. For live model mode, copy .env.example to .env and set OPENAI_API_KEY using your own OpenAI API project. NEXORA_MODE=auto enables live requests when the key is present. Set NEXORA_MODE=local to force the no-key preview. OPENAI_MODEL defaults to gpt-4o-mini. AGENT_RUNTIME=langgraph requires actual LangGraph. A provider failure is displayed as an error, not as a fake live answer.

Render setup: Python web service, Free plan, `pip install -r requirements.txt && python -m unittest discover -s tests -v`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check /api/health, AGENT_RUNTIME=langgraph. Add OPENAI_API_KEY under the service Environment tab; do not include it in source, the browser, or screenshots. Existing ChatGPT subscriptions do not inherently provide an API key or API spend budget.

## Demo

Use: "Research BluePeak Retail, draft a proposal, and recommend cross-selling opportunities." Inspect the real selected tool names and evidence. Ask a follow-up for the same client, then use New session and ask a vague question without a client. Try Harborline Logistics or Solstice Health to obtain different evidence and recommendations. `GET /api/health` exposes configured AI mode; `POST /api/run` accepts query and optional server-generated session_id; `POST /api/run/stream` streams stage events and the final result. Try the Test guardrails preset to observe the blocked branch. Use End-to-end workflow to exercise all three specialists.

## Tests and operational limits

```bash
python -m unittest discover -s tests -v
```

The tests run offline and use mocked provider responses to test model routing, function calling, citation checks and rejected tool calls. LangGraph equivalence tests run when installed. Real provider calls require a configured key and separate smoke test.

Public demo limitations: 6 workflow requests/minute per observed peer, 20/minute process-wide, two simultaneous workflows, up to three specialists per request, one tool-selection and one answer request per specialist, and 800 completion tokens per provider chat call. MAX_PROVIDER_CALLS_24H defaults to 80 attempted calls per process per rolling 24 hours. Counters reset if the free instance restarts, so these are best-effort protections, **not a hard spend limit**. Set API-side budget alerts and monitor usage. No provider retries are made automatically. Free Render instances sleep and restart; this is not a durable or production-grade orchestrator. Outputs need human review; evaluation checks structure and references, not factual entailment or commercial accuracy.

All examples are synthetic. Never enter private/confidential client data. Live model mode sends requests and selected fictional evidence to OpenAI. No real employer records, performance gains, or customer engagements are claimed.
