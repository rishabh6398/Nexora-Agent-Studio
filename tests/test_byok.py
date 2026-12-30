"""Exercise request-only credentials at the actual HTTP transport boundary."""
import io
import json
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import llm
from app.main import app,sessions
from app.guard import Guard
from test_live_contract import completion_for

A="sk-test-"+ "A"*24
B="sk-test-"+ "B"*24
QUERY="Research BluePeak Retail and draft a proposal with cross-sell ideas."

def auth(key):
    return {"X-Nexora-Mode":"byok","Authorization":"Bearer "+key}

class BYOKTests(unittest.TestCase):
    def setUp(self):
        self.guard=patch("app.main.guard",Guard(per_minute=50,global_minute=100))
        self.guard.start()
        self.addCleanup(self.guard.stop)
    def test_concurrent_keys_stream_and_regular(self):
        seen={A:0,B:0}
        lock=threading.Lock()
        barrier=threading.Barrier(2)
        def provider(req):
            key=req.get_header("Authorization").removeprefix("Bearer ")
            self.assertIn(key,seen)
            self.assertEqual(llm.effective_key(),key)
            raw=req.data.decode()
            self.assertNotIn(A,raw)
            self.assertNotIn(B,raw)
            with lock:
                seen[key]+=1
                first=seen[key]==1
            if first:barrier.wait(timeout=15)
            return io.BytesIO(json.dumps(completion_for(req.full_url.split("/v1/")[-1],json.loads(raw))).encode())
        def run(key,stream):
            with TestClient(app) as client:
                response=client.post("/api/run/stream" if stream else "/api/run",json={"query":QUERY},headers=auth(key))
                self.assertEqual(response.status_code,200,response.text)
                self.assertNotIn(A,response.text)
                self.assertNotIn(B,response.text)
                self.assertNotIn(key,str(response.headers))
                data=next(e["data"] for e in map(json.loads,response.text.splitlines()) if e["type"]=="result") if stream else response.json()
                self.assertEqual(data["credential_mode"],"byok")
                self.assertEqual(data["ai_mode"],"openai")
                self.assertTrue(data["evaluation"]["passed"])
                self.assertEqual(data["usage"]["calls"],10)
                self.assertTrue(all(r["evidence_review"]["outcome"]=="complete" for r in data["results"]))
                return data
        # Raise quota for deterministic independent tests.
        with patch.dict(os.environ,{"MAX_PROVIDER_CALLS_24H":"500"}),patch("app.llm.open_provider",side_effect=provider):
            with ThreadPoolExecutor(2) as pool:
                a=pool.submit(run,A,True)
                b=pool.submit(run,B,False)
                a.result(timeout=50)
                b.result(timeout=50)
        self.assertEqual(seen,{A:10,B:10})
        self.assertNotIn(A,str(sessions))
        self.assertNotIn(B,str(sessions))
        self.assertFalse(llm.effective_key())
    def test_preview_invalid_and_missing(self):
        with TestClient(app) as c,patch("app.llm.open_provider") as provider,patch.dict(os.environ,{"OPENAI_API_KEY":A,"NEXORA_MODE":"auto"}):
            r=c.post("/api/run",json={"query":QUERY},headers={"X-Nexora-Mode":"preview"})
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["credential_mode"],"preview")
            self.assertIn("no-store",r.headers["cache-control"])
            self.assertIn("connect-src 'self'",c.get("/").headers["content-security-policy"])
            for h in ({"X-Nexora-Mode":"byok"},auth("not-a-key"),{"X-Nexora-Mode":"preview","Authorization":"Bearer "+A}):
                r=c.post("/api/run",json={"query":QUERY},headers=h)
                self.assertEqual(r.status_code,400)
                self.assertNotIn(A,r.text)
                self.assertNotIn("not-a-key",r.text)
            provider.assert_not_called()
