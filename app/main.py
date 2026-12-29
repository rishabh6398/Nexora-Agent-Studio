from __future__ import annotations
import os
import threading
from uuid import uuid4
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .engine import Orchestrator, DATA

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE = Path(__file__).parents[1]
engine = Orchestrator(runtime=os.getenv("AGENT_RUNTIME","auto"),mode=os.getenv("AI_MODE","local"))
app = FastAPI(title="Nexora Agent Studio", version="1.0.0")
app.mount("/assets", StaticFiles(directory=BASE/"web"), name="assets")
sessions: dict[str,list[dict]] = {}
lock = threading.Lock()

class RunRequest(BaseModel):
    query: str = Field(min_length=1,max_length=2000)
    session_id: str | None = Field(default=None,max_length=100)

@app.get("/")
def home():
    return FileResponse(BASE/"web"/"index.html")

@app.get("/api/health")
def health():
    return {"status":"ok","runtime":engine.runtime,"ai_mode":engine.mode,"dataset":"synthetic"}

@app.get("/api/clients")
def clients():
    return DATA["clients"]

@app.post("/api/run")
def run(body: RunRequest):
    query = body.query.strip()
    if not query:
        raise HTTPException(400,"Please enter a request.")
    session_id = body.session_id or str(uuid4())
    with lock:
        memory = list(sessions.get(session_id,[]))
    try:
        state = engine.run(query,memory)
    except Exception:
        # Don't leak credentials/provider details into client responses.
        raise HTTPException(502,"Agent execution failed. Check server configuration and logs.")
    client = state.get("client")
    # Retain only the synthetic client identifier, not visitor prompts.
    turn = {"client_id":client["id"] if client else None}
    with lock:
        if session_id not in sessions and len(sessions) >= 200:
            sessions.pop(next(iter(sessions)))
        sessions[session_id] = [*sessions.get(session_id,[]), turn][-10:]
    return {"session_id":session_id,"runtime":engine.runtime,"ai_mode":engine.mode,
            "client":client,"plan":state["plan"],"answer":state["answer"],"results":state["results"],
            "evidence":state["evidence"],"trace":state["trace"],"evaluation":state["evaluation"]}
