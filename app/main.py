from __future__ import annotations
import os
import json
import queue
import threading
import time
from uuid import uuid4
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .engine import Orchestrator, DATA
from .guard import Guard, BodyLimit
from . import llm
from .byok import Credentials, resolve, SecurityHeaders

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE = Path(__file__).parents[1]
engines = {m:Orchestrator(runtime=os.getenv("AGENT_RUNTIME","auto"),mode=m) for m in ("local","openai")}
engine=engines["local"]
app = FastAPI(title="Nexora Agent Studio", version="4.2.0")
app.add_middleware(BodyLimit,limit=16384)
app.add_middleware(SecurityHeaders)
@app.exception_handler(RequestValidationError)
async def validation_error(request,exc):
    # Avoid echoing raw invalid request fields or credentials.
    return JSONResponse(status_code=422,content={"detail":"Invalid request fields. Check the request and try again."})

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
            "live_llm":False,"byok_available":True,"hosted_available":llm.mode()=="openai","pipeline_streaming":True,"pipeline_version":5,
            "provider_calls_remaining":llm.remaining() if engine.mode=="openai" else None}

@app.get("/api/clients")
def clients():
    return DATA["clients"]

def execute(body: RunRequest,credentials:Credentials,on_event=None):
    query = body.query.strip()
    if not query:
        raise HTTPException(400,"Please enter a request.")
    now=time.monotonic()
    with lock:
        for key,(expires,_) in list(sessions.items()):
            if expires<=now:sessions.pop(key,None)
        session_id = body.session_id if body.session_id in sessions else str(uuid4())
        memory = list(sessions.get(session_id,(0,[]))[1])
    selected_engine=engines[credentials.mode]
    started=time.monotonic()
    with guard, llm.use_key(credentials.key), llm.track() as usage:
        try:
            state = selected_engine.run(query,memory,on_event=on_event)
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
        if not state.get("blocked") and session_id not in sessions and len(sessions) >= 64:
            sessions.pop(next(iter(sessions)))
        if not state.get("blocked"):
            sessions[session_id] = (time.monotonic()+TTL,[*sessions.get(session_id,(0,[]))[1],turn][-10:])
    return {"session_id":session_id,"runtime":selected_engine.runtime,"ai_mode":selected_engine.mode,"credential_mode":credentials.source,
            "client":client,"plan":state["plan"],"answer":state["answer"],"results":state["results"],
            "evidence":state["evidence"],"trace":state["trace"],"evaluation":state["evaluation"],
            "usage":usage,"elapsed_ms":round((time.monotonic()-started)*1000),"blocked":bool(state.get("blocked")),"retrieved":state.get("retrieved",[])}

@app.post("/api/run")
def run(body:RunRequest,request:Request):
    credentials=resolve(request)
    guard.check(request)
    return execute(body,credentials)

@app.post("/api/run/stream")
def run_stream(body:RunRequest,request:Request):
    """NDJSON: actual event records, periodic heartbeats, then a final result."""
    if not body.query.strip():raise HTTPException(400,"Please enter a request.")
    credentials=resolve(request)
    guard.check(request)
    events=queue.Queue()
    disconnected=threading.Event()
    def publish(event):
        if disconnected.is_set():raise RuntimeError("stream disconnected")
        events.put({"type":"stage",**event})
    def worker():
        nonlocal credentials
        try:events.put({"type":"result","data":execute(body,credentials,on_event=publish)})
        except HTTPException as exc:events.put({"type":"error","detail":exc.detail,"status":exc.status_code})
        except Exception:events.put({"type":"error","detail":"The workflow could not complete.","status":502})
        finally:
            credentials=None
            events.put(None)
    def generate():
        thread=threading.Thread(target=worker,daemon=True)
        thread.start()
        try:
            while True:
                try:item=events.get(timeout=8)
                except queue.Empty:item={"type":"heartbeat"}
                if item is None:return
                yield json.dumps(item,ensure_ascii=False)+"\n"
        finally:disconnected.set()
    return StreamingResponse(generate(),media_type="application/x-ndjson",headers={"Cache-Control":"no-cache, no-transform","X-Accel-Buffering":"no"})
