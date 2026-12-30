"""Claim relevance and quote membership regressions using fictional records."""
import json
import unittest
from unittest.mock import patch
from app import citations, evidence_review, llm
from app.engine import Orchestrator, tool_records, DATA
from test_live_contract import answer, completion_for

CLIENT=DATA["clients"][1]
SOURCES=tool_records("get_client_profile",CLIENT)+tool_records("match_services",CLIENT)+tool_records("find_case_studies",CLIENT)
A="client-profile-harborline"; B="service-catalog-analytics"; C="case-logistics"; D="service-catalog-risk"
IDS={s["id"] for s in SOURCES}
def draft(*claims):
    return citations.validate({"status":"answered","claims":[{"text":t,"source_ids":r} for t,r in claims]},IDS)
def keep(cid,text,*pairs):
    return {"claim_id":cid,"decision":"keep","reason":"supported","text":text,
            "evidence":[{"source_id":ref,"field":field,"quote":quote} for ref,field,quote in pairs]}
def drop(cid,reason="off_topic"):
    return {"claim_id":cid,"decision":"drop","reason":reason,"text":"","evidence":[]}
def review(*records):return {"reviews":list(records)}
def apply(d,*records):return evidence_review.apply_review(d,review(*records),SOURCES)

class ReviewTests(unittest.TestCase):
    def test_prune_redundant_and_off_topic(self):
        d=draft(("Harborline needs shipment visibility.",[A,C]),("The case reviewed dispatch handoffs.",[C]))
        checked,proof=apply(d,keep(1,"Harborline needs shipment visibility.",(A,"record.needs[0]","shipment visibility")),drop(2))
        self.assertEqual(checked.text,f"Harborline needs shipment visibility. [{A}]")
        self.assertEqual(checked.metadata["removed_source_ids"],[C])
        self.assertEqual(proof[0]["evidence"][0]["field"],"record.needs[0]")
    def test_joint_evidence_for_proposed_service(self):
        d=draft(("Propose operational analytics for shipment visibility.",[A,B]))
        checked,proof=apply(d,keep(1,d.claims[0]["text"],(A,"record.needs[0]","shipment visibility"),
            (B,"record.name","Operational analytics"),(B,"matched_needs[1]","shipment visibility")))
        self.assertTrue(checked.valid,checked.metadata)
        self.assertEqual(checked.source_ids,[A,B])
        self.assertEqual(len(proof[0]["evidence"]),3)
    def test_cross_claim_or_wrong_field_or_quote_rejected(self):
        d=draft(("Harborline needs shipment visibility.",[A]),("An analytics service exists.",[B]))
        for entry in ((B,"record.name","Operational analytics"),(A,"record.current_services[0]","shipment visibility"),
                      (A,"record.needs[0]","warehouse robotics"),(A,"record.source",A),
                      (A,"record.needs[0]","s")):
            checked,proof=apply(d,keep(1,"Harborline needs shipment visibility.",entry),drop(2))
            self.assertFalse(checked.valid,entry)
            self.assertEqual(proof,[])
            self.assertNotIn("shipment visibility",checked.text)
    def test_complete_unique_decisions(self):
        d=draft(("Harborline needs visibility.",[A]),("Unrelated detail.",[C]))
        for entries in ((drop(1),),(drop(1),drop(1)),(drop(1),drop(3))):
            checked,proof=apply(d,*entries)
            self.assertFalse(checked.valid);self.assertFalse(proof)
    def test_dropped_unsupported_claim_abstains(self):
        checked,proof=apply(draft(("The client earned 100 million dollars.",[A])),drop(1,"unsupported"))
        self.assertTrue(checked.valid);self.assertEqual(checked.status,"insufficient_evidence");self.assertFalse(proof)
    def test_partial_keeps_only_valid_claim(self):
        d=draft(("Harborline needs visibility.",[A]),("Unsupported case outcome.",[C]))
        checked,proof=apply(d,keep(1,"Harborline needs shipment visibility.",(A,"record.needs[0]","shipment visibility")),
                            keep(2,"Unsupported case outcome.",(C,"record.summary","invented success metric")))
        self.assertTrue(checked.valid);self.assertEqual(checked.metadata["review_outcome"],"partial")
        self.assertEqual(checked.source_ids,[A]);self.assertEqual(len(proof),1)
        self.assertNotIn("Unsupported case outcome",checked.text)
    def test_harborline_real_node_provider_contract(self):
        calls=[];events=[]
        def provider(endpoint,payload):
            kind=payload.get("response_format",{}).get("json_schema",{}).get("name")
            calls.append(kind or "tool_plan")
            if kind=="routing_plan":
                return answer({"content":json.dumps({"agents":["proposal"],"client_id":"C002"})})
            if payload.get("tool_choice")=="required":
                tools=[t["function"]["name"] for t in payload["tools"]]
                return answer({"content":None,"tool_calls":[{"id":f"call_{i}","type":"function","function":{"name":t,"arguments":"{}"}} for i,t in enumerate(tools)]},"tool_calls")
            if kind=="specialist_answer":
                return answer({"content":json.dumps({"status":"answered","claims":[
                    {"text":"Propose analytics for shipment visibility.","source_ids":[A,B,C]},
                    {"text":"Unrelated historical case.","source_ids":[C]}]})})
            self.assertEqual(kind,"specialist_evidence_review")
            context=json.loads(payload["messages"][-1]["content"])
            self.assertEqual(context["specialist"],"proposal")
            self.assertEqual({s["source_id"] for s in context["sources"]},{A,B,C})
            self.assertNotIn(D,json.dumps(context))
            self.assertFalse(payload["store"])
            return answer({"content":json.dumps(review(keep(1,"Propose operational analytics for shipment visibility.",
                (A,"record.needs[0]","shipment visibility"),(B,"record.name","Operational analytics")),drop(2)))})
        for runtime in ("local","auto"):
            calls.clear();events.clear()
            with patch("app.llm.request",side_effect=provider):
                result=Orchestrator(runtime=runtime,mode="openai").run("Draft a proposal for Harborline Logistics.",on_event=events.append)
            self.assertEqual(calls,["routing_plan","tool_plan","specialist_answer","specialist_evidence_review"])
            self.assertTrue(result["evaluation"]["passed"],result["evaluation"])
            r=result["results"][0];self.assertEqual(r["source_ids"],[A,B]);self.assertNotIn("historical case",result["answer"])
            self.assertEqual(r["evidence_review"]["removed_claims"],1)
            self.assertEqual(r["evidence_review"]["removed_source_ids"],[C])
            complete=[e["node"] for e in events if e["phase"]=="complete"]
            self.assertLess(complete.index("proposal"),complete.index("evidence_review"))
            self.assertLess(complete.index("evidence_review"),complete.index("synthesis"))
            self.assertEqual(result["draft_claims"],[])
    def test_review_failure_never_publishes_draft(self):
        def provider(endpoint,payload):
            if payload.get("response_format",{}).get("json_schema",{}).get("name")=="specialist_evidence_review":
                raise llm.ProviderError("private provider error")
            return completion_for(endpoint,payload)
        with patch("app.llm.request",side_effect=provider):
            result=Orchestrator(runtime="auto",mode="openai").run("Research BluePeak Retail and draft a proposal.")
        self.assertFalse(result["evaluation"]["passed"])
        self.assertNotIn("Model-produced test answer",result["answer"])
        self.assertNotIn("private provider error",json.dumps(result["results"]))
        self.assertTrue(all(r["evidence_review"]["outcome"]=="provider_failure" for r in result["results"]))
        self.assertTrue(all(not r["source_ids"] for r in result["results"]))
if __name__=="__main__":unittest.main()
