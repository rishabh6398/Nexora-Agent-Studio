const $=id=>document.getElementById(id);
let sessionId=null,busy=false;
const samples=[
 ["Research client","Summarize the client background and relevant case studies for BluePeak Retail."],
 ["Draft a proposal","Generate a proposal for Harborline Logistics."],
 ["Identify opportunities","Recommend cross-sell opportunities for Solstice Health."],
 ["Run two specialists","Generate a proposal for BluePeak Retail and recommend cross-selling opportunities."]
];
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n}
for(const [label,q] of samples){const b=el("button","example",label);b.onclick=()=>{$("query").value=q;$("query").focus()};$("examples").append(b)}
async function health(){try {const d=await (await fetch("/api/health")).json();$("mode").textContent=d.runtime+" · "+(d.live_llm?"Live AI: "+d.model:"Offline preview — model key needed")}catch{$("mode").textContent="Offline"}}
health();
$("reset").onclick=()=>{if(busy)return;sessionId=null;$("session-label").textContent="New conversation";$("query").value="";$("output").hidden=true;$("empty").hidden=false;$("trace").replaceChildren(el("p","muted empty-small","No execution yet."));$("checks").textContent="Checks will appear after each run.";$("error").hidden=true};
$("run-form").onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;$("run-btn").disabled=true;$("reset").disabled=true;$("run-btn").textContent="Running…";$("error").hidden=true;
try{const r=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:$("query").value,session_id:sessionId})});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Request failed.");sessionId=d.session_id;$("session-label").textContent="Session active · context retained";render(d)}catch(e){$("error").textContent=e.message;$("error").hidden=false}finally{busy=false;$("run-btn").disabled=false;$("reset").disabled=false;$("run-btn").textContent="Run workflow →"}};
function render(d){$("run-metrics").textContent=(d.ai_mode==="openai"?"Live AI":"Offline preview")+" · "+(d.usage?.calls||0)+" provider calls · "+(d.usage?.input_tokens||0)+" input / "+(d.usage?.output_tokens||0)+" output tokens · "+(d.elapsed_ms/1000).toFixed(2)+"s";$("empty").hidden=true;$("output").hidden=false;$("results").replaceChildren();$("quality").textContent=d.evaluation.passed?"Validation passed":"Review needed";for(const r of d.results){const item=el("article","result");item.append(el("h3","",r.label));if(r.tools?.length)item.append(el("small","muted","Tools: "+r.tools.join(", ")));item.append(el("div","content",r.content.replaceAll("**","")));$("results").append(item)}
$("sources").replaceChildren();$("source-count").textContent=d.evidence.length+" records";for(const s of d.evidence){const item=el("details","source");item.append(el("summary","",s.label+" · "+s.id),el("pre","",JSON.stringify(s.record,null,2)));$("sources").append(item)}
$("trace").replaceChildren();for(const t of d.trace){const row=el("div","trace-row");row.append(el("b","",t.node.replaceAll("_"," ")+" · "+t.action),el("small","",t.detail));$("trace").append(row)}$("checks").replaceChildren();for(const c of d.evaluation.checks){const row=el("div","check");row.append(el("span",c.passed?"pass":"fail",c.passed?"✓":"!"),el("span","",c.name));$("checks").append(row)}}
