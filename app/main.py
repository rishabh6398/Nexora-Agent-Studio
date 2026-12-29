from __future__ import annotations
import os
import threading
import time
from uuid import uuid4
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .engine import Orchestrator, DATA
from .guard import Guard, BodyLimit
from . import llm

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE = Path(__file__).parents[1]
engine = Orchestrator(runtime=os.getenv("AGENT_RUNTIME","auto"),mode=llm.mode())
app = FastAPI(title="Nexora Agent Studio", version="2.0.0")
app.add_middleware(BodyLimit,limit=16384)
app.mount("/assets", StaticFiles(directory=BASE/"web"), name="assets")
sessions: dict[str,tuple[float,list[dict]]] = {}
lock = threading.Lock()
guard = Guard(per_minute=6,global_minute=20)
TTL=1800

class RunRequest(BaseModel):
    query: str = Field(min_length=1,max_length=2000)
    session_id: str | None = Field(default=None,max_length=100)

@app.get("/")
def home():
    return FileResponse(BASE/"web"/"index.html")

@app.get("/api/health")
def health():
    return {"status":"ok","runtime":engine.runtime,"ai_mode":engine.mode,"dataset":"synthetic",
            "model":llm.model() if engine.mode=="openai" else None,
            "live_llm":engine.mode=="openai",
            "provider_calls_remaining":llm.remaining() if engine.mode=="openai" else None}

@app.get("/api/clients")
def clients():
    return DATA["clients"]

@app.post("/api/run")
def run(body: RunRequest,request:Request):
    query = body.query.strip()
    if not query:
        raise HTTPException(400,"Please enter a request.")
    guard.check(request)
    now=time.monotonic()
    with lock:
        for key,(expires,_) in list(sessions.items()):
            if expires<=now:sessions.pop(key,None)
        session_id = body.session_id if body.session_id in sessions else str(uuid4())
        memory = list(sessions.get(session_id,(0,[]))[1])
    started=time.monotonic()
    with guard, llm.track() as usage:
        try:
            state = engine.run(query,memory)
        except llm.QuotaExceeded as exc:
            raise HTTPException(429,str(exc))
        except llm.ProviderError as exc:
            raise HTTPException(502,str(exc))
        except Exception as exc:
            # Log exception type only; never prompts, provider response or credentials.
            print("Agent execution failed:",type(exc).__name__,flush=True)
            raise HTTPException(502,"Agent execution failed. Check server configuration and logs.")
    client = state.get("client")
    turn = {"client_id":client["id"] if client else None}
    with lock:
        if session_id not in sessions and len(sessions) >= 64:
            sessions.pop(next(iter(sessions)))
        sessions[session_id] = (time.monotonic()+TTL,[*sessions.get(session_id,(0,[]))[1],turn][-10:])
    return {"session_id":session_id,"runtime":engine.runtime,"ai_mode":engine.mode,
            "client":client,"plan":state["plan"],"answer":state["answer"],"results":state["results"],
            "evidence":state["evidence"],"trace":state["trace"],"evaluation":state["evaluation"],
            "usage":usage,"elapsed_ms":round((time.monotonic()-started)*1000)}
