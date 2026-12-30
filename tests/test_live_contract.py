"""No real API requests: exercise actual provider payloads and tool flow."""
import json
import unittest
from unittest.mock import patch
from app.engine import Orchestrator
from app import llm

def answer(message,finish="stop"):
    return {"choices":[{"finish_reason":finish,"message":message}]}

def review_fixture(payload):
    context=json.loads(payload["messages"][-1]["content"])
    sources={s["source_id"]:s["fields"] for s in context["sources"]}
    records=[]
    for claim in context["claims"]:
        evidence=[]
        for ref in claim["source_ids"]:
            values=sources[ref];field=next(iter(values))
            evidence.append({"source_id":ref,"field":field,"quote":values[field][:240]})
        records.append({"claim_id":claim["claim_id"],"decision":"keep","reason":"supported","text":claim["text"],"evidence":evidence})
    return answer({"content":json.dumps({"reviews":records})})

def completion_for(endpoint, payload):
    assert endpoint=="chat/completions"
    assert payload["store"] is False
    if payload.get("response_format",{}).get("json_schema",{}).get("name")=="specialist_evidence_review":
        assert payload["max_completion_tokens"]==1600
        return review_fixture(payload)
    assert payload["max_completion_tokens"]==800
    messages=payload["messages"]
    if payload.get("tool_choice")=="required":
        toolnames=[t["function"]["name"] for t in payload["tools"]]
        chosen=["get_client_profile", "match_services"] if "match_services" in toolnames else toolnames[:1]
        return answer({"content":None,"tool_calls":[{"id":f"call_{i}","type":"function","function":{"name":t,"arguments":"{}"}} for i,t in enumerate(chosen)]},"tool_calls")
    schema=payload["response_format"]["json_schema"]["name"]
    if schema=="routing_plan":
        return answer({"content":json.dumps({"agents":["research","proposal","cross_sell"],"client_id":"C001"})})
    assert schema=="specialist_answer"
    evidence=[record for m in messages if m["role"]=="tool" for record in json.loads(m["content"])]
    ids=[r["id"] for r in evidence][:2]
    allowed=payload["response_format"]["json_schema"]["schema"]["properties"]["claims"]["items"]["properties"]["source_ids"]["items"]["enum"]
    assert sorted(allowed)==sorted({r["id"] for r in evidence})
    return answer({"content":json.dumps({"status":"answered","claims":[{"text":"Model-produced test answer","source_ids":ids}]})})

class LiveContractTests(unittest.TestCase):
    def test_model_routing_tool_calls_citations(self):
        with patch("app.llm.request",side_effect=completion_for) as provider:
            a=Orchestrator(runtime="auto",mode="openai").run("Research BluePeak Retail and draft a proposal with cross-sell ideas.")
        self.assertEqual(provider.call_count,10)
        self.assertEqual(a["plan"],["research","proposal","cross_sell"])
        self.assertTrue(a["evaluation"]["passed"])
        self.assertTrue(all(r["tools"]==["get_client_profile","match_services"] for r in a["results"]))
        self.assertNotIn("service-catalog-audit",{r["id"] for r in a["evidence"]})
    def test_reject_unapproved_tool(self):
        def bad(endpoint,payload):
            if payload.get("tool_choice")=="required":
                return answer({"content":None,"tool_calls":[{"id":"bad","type":"function","function":{"name":"run_shell","arguments":"{}"}}]},"tool_calls")
            return completion_for(endpoint,payload)
        with patch("app.llm.request",side_effect=bad):
            with self.assertRaises(llm.ProviderError):
                Orchestrator(runtime="local",mode="openai").run("Research BluePeak Retail.")
    def test_bad_citations_flagged(self):
        def bad(endpoint,payload):
            if payload.get("response_format",{}).get("json_schema",{}).get("name")=="specialist_answer":
                return answer({"content":json.dumps({"status":"answered","claims":[{"text":"Invented [fake-id]","source_ids":["fake-id"]}]})})
            return completion_for(endpoint,payload)
        with patch("app.llm.request",side_effect=bad):
            a=Orchestrator(runtime="local",mode="openai").run("Research BluePeak Retail.")
        self.assertFalse(a["evaluation"]["passed"])
        self.assertIn("Review required",a["answer"])
