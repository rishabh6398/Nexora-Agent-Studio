"""Regression tests for the reported BYOK citation-validation failure."""
import json
import unittest
from unittest.mock import patch
from app.citations import schema,validate
from app.engine import Orchestrator,model_answer
from test_live_contract import answer,completion_for,review_fixture

A="client-profile-harborline"
B="service-catalog-analytics"
C="service-catalog-risk"
def claims(*blocks):
    return {"status":"answered","claims":[{"text":t,"source_ids":r} for t,r in blocks]}

class CitationTests(unittest.TestCase):
    def test_structured_refs_without_inline_citations(self):
        result=validate(claims(("Propose operational analytics.",[A,B,B])),{A,B,C})
        self.assertTrue(result.valid)
        self.assertEqual(result.text,f"Propose operational analytics. [{A}] [{B}]")
        self.assertEqual(result.source_ids,[A,B])
    def test_grouped_and_adjacent_markers_normalized(self):
        for inline in (f"[{A}, {B}]",f"[{A}; {B}]",f"[{A}] [{B}]"):
            result=validate(claims(("Propose analytics. "+inline,[A,B])),{A,B})
            self.assertTrue(result.valid,result)
            self.assertEqual(result.text,f"Propose analytics. [{A}] [{B}]")
    def test_unknown_and_cross_block_refs_not_allowed(self):
        for parsed in (claims(("Invented.",["fake-id"])),claims(("Uncited.",[])),
            claims((f"Invented [{C}]",[A])),claims((f"Invented [fake-id]",[A])),
            claims(("",[A])),claims((f"[{A}]",[A])),
            {"status":"insufficient_evidence","claims":[{"text":"invented","source_ids":[A]}]}):
            result=validate(parsed,{A,B,C})
            self.assertFalse(result.valid,parsed)
            self.assertEqual(result.source_ids,[])
            self.assertNotIn("Invented",result.text)
    def test_explicit_abstention(self):
        result=validate({"status":"insufficient_evidence","claims":[]},{A})
        self.assertTrue(result.valid)
        self.assertEqual(result.status,"insufficient_evidence")
        self.assertEqual(result.source_ids,[])
    def test_schema_constrained_to_actual_records(self):
        self.assertEqual(schema({B,A})["properties"]["claims"]["items"]["properties"]["source_ids"]["items"]["enum"],[A,B])
    def test_no_tool_records_abstains_without_call(self):
        with patch("app.llm.structured") as provider:
            result=model_answer({"tool_sources":[],"messages":[]})
        self.assertEqual(result.status,"insufficient_evidence")
        provider.assert_not_called()
    def test_credential_output_withheld(self):
        secret="sk-test-"+"A"*24
        result=validate(claims(("Credential "+secret,[A])),{A})
        self.assertFalse(result.valid)
        self.assertNotIn(secret,result.text+json.dumps(result.metadata))
    def test_harborline_single_proposal_actual_four_call_contract(self):
        def provider(endpoint,payload):
            kind=payload.get("response_format",{}).get("json_schema",{}).get("name")
            if kind=="routing_plan":
                return answer({"content":json.dumps({"agents":["proposal"],"client_id":"C002"})})
            if payload.get("tool_choice")=="required":
                tools=[t["function"]["name"] for t in payload["tools"]]
                return answer({"content":None,"tool_calls":[{"id":f"call_{i}","type":"function","function":{"name":t,"arguments":"{}"}} for i,t in enumerate(tools)]},"tool_calls")
            if kind=="specialist_evidence_review":return review_fixture(payload)
            self.assertEqual(kind,"specialist_answer")
            allowed=payload["response_format"]["json_schema"]["schema"]["properties"]["claims"]["items"]["properties"]["source_ids"]["items"]["enum"]
            self.assertEqual(set(allowed),{A,B,C,"case-logistics"})
            # Reproduce the reported problem: structured references, no
            # duplicate inline marker list in the proposal text.
            return answer({"content":json.dumps(claims(("Propose operational analytics for shipment visibility.",[A,B])))})
        for runtime in ("local","auto"):
            with patch("app.llm.request",side_effect=provider) as mocked:
                result=Orchestrator(runtime=runtime,mode="openai").run("Draft an engagement proposal for Harborline Logistics.")
            self.assertEqual(mocked.call_count,4)
            self.assertTrue(result["evaluation"]["passed"],result["evaluation"])
            r=result["results"][0];self.assertEqual(r["source_ids"],[A,B])
            self.assertEqual(len(r["consulted_source_ids"]),4)
            self.assertIn(f"[{A}] [{B}]",result["answer"])
            self.assertNotIn("case-logistics",result["answer"])
    def test_invalid_refs_only_that_specialist_suppressed(self):
        def provider(endpoint,payload):
            if payload.get("response_format",{}).get("json_schema",{}).get("name")=="specialist_answer":
                return answer({"content":json.dumps(claims(("Unsupported claim.",["fake-id"])))})
            return completion_for(endpoint,payload)
        with patch("app.llm.request",side_effect=provider):
            result=Orchestrator(runtime="auto",mode="openai").run("Research BluePeak Retail and draft a proposal with cross-sell.")
        self.assertFalse(result["evaluation"]["passed"])
        self.assertNotIn("Unsupported claim",result["answer"])
        self.assertTrue(all(not r["source_ids"] for r in result["results"]))
if __name__=="__main__":unittest.main()
