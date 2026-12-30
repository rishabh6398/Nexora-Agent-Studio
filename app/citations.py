"""Schema-bound, server-rendered citations for specialist outputs.

Validation establishes reference integrity, not factual entailment.
"""
from dataclasses import dataclass, field
import re
from . import llm

# The model produces plain claim text. If it also emits bracketed citation
# markers, normalize only ones consistent with its explicit structured refs.
MARKER=re.compile(r"\[([^\[\]\n]+)\]")

@dataclass
class CitationResult:
    text: str
    source_ids: list[str] = field(default_factory=list)
    valid: bool = True
    status: str = "answered"
    metadata: dict = field(default_factory=dict)
    claims: list[dict] = field(default_factory=list)

def schema(ids):
    return llm.object_schema({
        "status":{"type":"string","enum":["answered","insufficient_evidence"]},
        "claims":{"type":"array","items":llm.object_schema({
            "text":{"type":"string"},
            "source_ids":{"type":"array","items":{"type":"string","enum":sorted(ids)}}
        })}
    })

def abstain(available):
    return CitationResult("Insufficient evidence from the consulted records to answer this request. Please narrow the question or inspect the evidence.",
        status="insufficient_evidence",metadata={"available_source_ids":sorted(available),"cited_source_ids":[],
        "checks":{"explicit_abstention":True,"no_unsupported_claims":True},"normalized_inline_markers":0,"validated_blocks":0})

def validate(parsed, available):
    available=set(available)
    status=parsed.get("status") if isinstance(parsed,dict) else None
    blocks=parsed.get("claims") if isinstance(parsed,dict) else None
    checks={}
    rendered=[];cleaned=[];refs_seen=[];normalized=0
    if status=="insufficient_evidence":
        if isinstance(blocks,list) and not blocks:return abstain(available)
        checks={"explicit_abstention":True,"no_unsupported_claims":False}
    else:
        shape=isinstance(blocks,list) and 1<=len(blocks)<=12 and all(isinstance(c,dict) for c in blocks)
        checks={"answered_status":status=="answered","valid_claim_blocks":shape,
                "nonempty_claims":shape,"references_present":shape,"references_in_tool_results":shape,
                "inline_references_consistent":shape,"no_obvious_credential":shape}
        if shape:
            for claim in blocks:
                text=claim.get("text");refs=claim.get("source_ids")
                text_ok=isinstance(text,str) and bool(text.strip()) and len(text)<=8000
                refs_typed=isinstance(refs,list) and bool(refs) and all(isinstance(r,str) for r in refs)
                refs_ok=refs_typed and set(refs)<=available
                checks["nonempty_claims"] &= text_ok
                checks["references_present"] &= refs_typed
                checks["references_in_tool_results"] &= refs_ok
                checks["no_obvious_credential"] &= text_ok and not llm.contains_credential(text) and not re.search(r"(?i)\b(?:sk-[a-z0-9_-]{18,}|gh[pousr]_[a-z0-9]{20,}|AKIA[A-Z0-9]{16})\b",text)
                if not text_ok or not refs_ok:continue
                text=text.strip()
                # Also accept the common grouped-marker form [id, id] or
                # adjacent citations. Never infer IDs from unstructured prose.
                markers=list(MARKER.finditer(text))
                consistent=all(set(re.split(r"[,;\s]+",m.group(1).strip()))<=set(refs) for m in markers)
                stripped=MARKER.sub("",text) if consistent else text
                # Unmatched/nested brackets are not supported as citation text.
                consistent=consistent and "[" not in stripped and "]" not in stripped
                checks["inline_references_consistent"] &= consistent
                if consistent:
                    text=re.sub(r" +([.,;:!?])",r"\1",stripped)
                    text=re.sub(r" {2,}"," ",text).strip()
                    normalized+=len(markers)
                if not text:checks["nonempty_claims"]=False
                unique=list(dict.fromkeys(refs))
                cleaned.append({"text":text,"source_ids":unique})
                rendered.append(text+" "+" ".join(f"[{ref}]" for ref in unique))
                refs_seen.extend(unique)
    valid=all(checks.values())
    cited=list(dict.fromkeys(refs_seen)) if valid else []
    metadata={"available_source_ids":sorted(available),"cited_source_ids":cited,
        "validated_blocks":len(rendered) if valid else 0,"normalized_inline_markers":normalized,"checks":checks}
    if not valid:
        return CitationResult("Review required: specialist evidence validation failed. The unvalidated draft was withheld. Inspect tool results and the specialist's citation checks.",
            valid=False,status="needs_review",metadata=metadata)
    return CitationResult("\n\n".join(rendered),cited,metadata=metadata,claims=cleaned)
