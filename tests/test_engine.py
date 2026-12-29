import importlib.util
import unittest
from app.engine import Orchestrator, DATA
from fastapi.testclient import TestClient
import os
os.environ["NEXORA_MODE"]="local"
from app.main import app

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = Orchestrator(runtime="local",mode="local")
    def test_multi_agent_and_evidence(self):
        s = self.engine.run("Generate a proposal for BluePeak Retail and recommend cross-selling opportunities.")
        self.assertEqual(s["plan"],["proposal","cross_sell"])
        self.assertTrue(s["evaluation"]["passed"])
        self.assertEqual(len(s["results"]),2)
        self.assertIn("Data privacy assessment",s["answer"])
        self.assertIn("client-profile-bluepeak",{x["id"] for x in s["evidence"]})
    def test_excludes_existing_service(self):
        s = self.engine.run("Cross-sell for Solstice Health")
        self.assertNotIn("service-catalog-risk-assessment",{x["id"] for x in s["evidence"]})
    def test_memory(self):
        s = self.engine.run("Recommend additional services", [{"query":"Research BluePeak","client_id":"C001"}])
        self.assertEqual(s["client"]["id"],"C001")
    def test_missing_client(self):
        s = self.engine.run("Draft a proposal")
        self.assertFalse(s["evaluation"]["passed"])
        self.assertIn("Please specify a client",s["answer"])
    @unittest.skipUnless(importlib.util.find_spec("langgraph"),"LangGraph package not installed")
    def test_actual_langgraph(self):
        a = Orchestrator(runtime="langgraph").run("Research BluePeak Retail and draft a proposal")
        b = self.engine.run("Research BluePeak Retail and draft a proposal")
        self.assertEqual(a["plan"],b["plan"])
        self.assertEqual(a["answer"],b["answer"])
        self.assertTrue(a["evaluation"]["passed"])
    def test_api(self):
        c=TestClient(app)
        self.assertEqual(c.get("/").status_code,200)
        self.assertEqual(c.get("/api/health").status_code,200)
        res=c.post("/api/run",json={"query":"Research Harborline Logistics"}).json()
        follow=c.post("/api/run",json={"query":"Draft a proposal","session_id":res["session_id"]}).json()
        self.assertEqual(follow["client"]["id"],"C002")
        self.assertEqual(c.post("/api/run",json={"query":" "}).status_code,400)
if __name__=="__main__": unittest.main()
