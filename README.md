# Nexora Agent Studio

A portfolio demonstration of a consulting multi-agent workflow using only fictional client, case study and service records. FastAPI serves a browser UI and REST API; LangGraph executes an actual supervisor graph.

## What distinguishes the live model mode

- The supervisor uses a constrained structured LLM response to choose a known fictional client and one to three specialist agents.
- Each selected agent calls OpenAI function calling to choose allowlisted, server-scoped tools: client lookup, matching case studies, and service recommendations. The backend executes those tools, returns actual records, and requests a fresh structured, cited answer. Each answer block declares a minimal set of source IDs constrained to that specialist’s actual tool results. The server renders citation markers instead of requiring the model to reproduce them in prose. A valid explicit abstention is permitted; invented, uncited, conflicting or unsafe draft claims are withheld. The inspector shows cited versus consulted records, normalized marker counts, and detailed validation checks. Each answered live specialist then runs a separate evidence-review graph node before synthesis. The review uses only that specialist’s original cited records, assesses relevance/support, removes unrelated or unsupported claims and redundant references, and returns field-path quotations. The server checks those quotes against actual scalar field values and ensures citations are a subset of the original claim’s references. Invalid evidence is withheld and provider review failure does not expose the draft. Review is model-assisted, not a guarantee of truth. Offline previews, abstentions and invalid drafts skip review.
- Each request follows input normalization → deterministic input guardrails → session context → supervisor → client-scoped lexical retrieval → dispatcher → tool selection → tool execution → selected specialist → evidence review. The dispatcher loops for each selected specialist; synthesis, structural output validation and final response follow. Blocked input goes straight to a safe response, before provider calls or retrieval. The guardrails are limited heuristics, not comprehensive moderation or jailbreak prevention. There is no arbitrary code execution, external web tool, email tool, or user-supplied tool destination.
- The browser streams actual node start/end/error events via POST /api/run/stream (NDJSON), including timings, retrieval rankings, selected tool names, returned source IDs and checks. Click a node to inspect each pass. The lexical ranker does not call an embedding model; live model mode generates answers from retrieved evidence and scoped tool responses. No artificial delays or model reasoning traces are shown.
- In memory, only the identified synthetic client ID is retained across follow-up turns. Context expires after 30 minutes of inactivity or an instance restart; no visitor prompts are stored in session memory.
- The default no-key offline preview uses the deterministic node runner (LangGraph when installed). No claim is made that this is a live LLM.

## Setup

Python 3.12 recommended:

```bash
python -m venv .venv
# activate .venv (Windows: .venv\\Scripts\\Activate.ps1)
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Open http://localhost:8001. Choose **Live AI · Bring your own key** in the browser, enter your OpenAI API project key, and confirm the disclosure before each run. The default offline preview requires no key. Each answered live specialist incurs one extra review chat completion; a single-specialist answered workflow normally uses four calls, and a three-specialist answered workflow normally uses ten. For an optional self-hosted API-only configuration, copy .env.example to .env, set OPENAI_API_KEY and NEXORA_MODE=auto, and explicitly request hosted mode. OPENAI_MODEL defaults to gpt-4o-mini. AGENT_RUNTIME=langgraph requires actual LangGraph. A provider failure is displayed as an error, not as a fake live answer.

Render setup: Python web service, Free plan, `pip install -r requirements.txt && python -m unittest discover -s tests -v`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check /api/health, AGENT_RUNTIME=langgraph. No OPENAI_API_KEY environment variable is needed for the public BYOK demo. Existing ChatGPT subscriptions do not inherently provide an API key or API spend budget.

## Demo

Use: "Research BluePeak Retail, draft a proposal, and recommend cross-selling opportunities." Inspect the real selected tool names and evidence. Ask a follow-up for the same client, then use New session and ask a vague question without a client. Try Harborline Logistics or Solstice Health to obtain different evidence and recommendations. `GET /api/health` exposes default offline mode and BYOK availability; `POST /api/run` accepts query and optional server-generated session_id; `POST /api/run/stream` streams stage events and the final result. Try the Test guardrails preset to observe the blocked branch. Use End-to-end workflow to exercise all three specialists.

## BYOK privacy

- Each live run requires the visitor's own OpenAI API project key. The browser sends it in the HTTPS Authorization header to this server; it is then used only for that run's OpenAI requests. The key field and consent clear immediately on submission; re-enter the key for the next run.
- The app does not persist visitor keys in browser storage, cookies, session memory, databases, files, source, environment variables, or application logs. Keys are excluded from graph state, model prompts, results and traces. Credentials are request-scoped and reset on success or failure. Provider errors are sanitized; responses are marked no-store. The app uses a fixed HTTPS OpenAI endpoint without redirects.
- API callers must send `X-Nexora-Mode: byok` and `Authorization: Bearer <your-key>` on each run. Send `X-Nexora-Mode: preview` without an Authorization header for offline execution. A failed live request never silently falls back to preview.
- The server and OpenAI necessarily handle the key transiently; this is not a guarantee of zero memory retention, browser-extension behavior, infrastructure logging, or provider retention. Use a dedicated restricted/revocable project key and monitor your spend. The public demo is not a production secrets-management service.

## Tests and operational limits

```bash
python -m unittest discover -s tests -v
```

The tests run offline and use mocked provider responses to test model routing, function calling, evidence review (including fabricated quotes, invalid fields, cross-claim references, pruning and provider failure), citation checks (including missing prose markers, grouped markers, scoped IDs, explicit abstention and malformed outputs) and rejected tool calls. LangGraph equivalence tests run when installed. Real provider calls require a configured key and separate smoke test.

Public demo limitations: 6 workflow requests/minute per observed peer, 20/minute process-wide, two simultaneous workflows, up to three specialists per request, one tool-selection, one answer and at most one evidence-review request per specialist, 800 completion tokens for ordinary provider chat calls and 1,600 for evidence review. MAX_PROVIDER_CALLS_24H defaults to 80 attempted calls per process per rolling 24 hours. Counters reset if the free instance restarts, so these are best-effort protections, **not a hard spend limit**. Set API-side budget alerts and monitor usage. No provider retries are made automatically. Free Render instances sleep and restart; this is not a durable or production-grade orchestrator. Outputs need human review; evaluation checks structure, reference integrity and model-assisted evidence relevance; quotation presence is checked independently by code, but factual entailment and commercial accuracy are not guaranteed.

All examples are synthetic. Never enter private/confidential client data. Live model mode sends requests and selected fictional evidence to OpenAI. No real employer records, performance gains, or customer engagements are claimed.
