const $=id=>document.getElementById(id);
let sessionId=null,busy=false;
const samples=[
 ["Research a client","Summarize the client background and relevant case studies for BluePeak Retail."],
 ["Draft a proposal","Generate a proposal for Harborline Logistics."],
 ["Find cross-sell opportunities","Recommend cross-sell opportunities for Solstice Health."],
 ["Coordinate multiple agents","Generate a proposal for BluePeak Retail and recommend cross-selling opportunities."]
];
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n}
for(const [label,q] of samples){const b=el("button","example",label);b.type="button";b.onclick=()=>{$("query").value=q;$("query").focus()};$("examples").append(b)}
async function health(){try{const r=await fetch("/api/health");if(!r.ok)throw Error();const d=await r.json();$("mode").textContent=d.live_llm?"Live AI · "+d.model:"Offline preview · API key needed";$("mode").classList.toggle("live",!!d.live_llm)}catch{$("mode").textContent="Connection unavailable"}}
function graph(state,plan=[]){
 const status=$("graph-status");status.className="graph-status"+(state==="running"?" running":state==="complete"?" complete":"");
 status.textContent=state==="running"?"Executing…":state==="complete"?"Run complete":state==="error"?"Run failed":"Awaiting run";
 $("graph-note").textContent=state==="complete"?"Based on the latest run.":"Routes update after execution.";
 document.querySelectorAll("[data-node]").forEach(node=>{
  const name=node.dataset.node,executed=state==="complete"&&(name==="supervisor"||plan.includes(name));
  node.classList.toggle("executed",executed);node.classList.toggle("skipped",state==="complete"&&!executed);node.classList.toggle("working",state==="running"&&name==="supervisor");
  node.querySelector(".node-state").textContent=executed?"Executed":state==="complete"?"Not selected":state==="running"&&name==="supervisor"?"Routing":name==="supervisor"?"Ready":"Available";
 });
}
function emptyTrace(){const box=el("div","trace-empty");box.append(el("span","","◷"),el("p","","No execution yet."),el("small","","Node events and tool invocations will appear after a run."));$("trace").replaceChildren(box);$("trace-count").textContent="0 events"}
$("reset").onclick=()=>{if(busy)return;sessionId=null;$("session-label").textContent="New conversation";$("query").value="";$("output").hidden=true;$("empty").hidden=false;emptyTrace();$("checks").textContent="Checks will appear after each run.";$("error").hidden=true;graph("idle")};
$("run-form").onsubmit=async e=>{e.preventDefault();if(busy)return;const query=$("query").value.trim();if(!query)return;busy=true;$("run-btn").disabled=true;$("reset").disabled=true;$("run-btn").textContent="Running…";$("error").hidden=true;graph("running");
try{const r=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query,session_id:sessionId})});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Request failed.");sessionId=d.session_id;$("session-label").textContent="Session active · context retained";render(d)}catch(e){$("error").textContent=e.message;$("error").hidden=false;graph("error")}finally{busy=false;$("run-btn").disabled=false;$("reset").disabled=false;$("run-btn").textContent="Run workflow ↗"}};
function render(d){
 const usage=d.usage||{};$("run-metrics").replaceChildren();
 for(const [name,value] of [["Execution mode",d.ai_mode==="openai"?"Live AI":"Offline preview"],["Provider calls",usage.calls||0],["Tokens (in / out)",(usage.input_tokens||0)+" / "+(usage.output_tokens||0)],["Elapsed",(d.elapsed_ms/1000).toFixed(2)+"s"]]){const tile=el("div","metric");tile.append(el("small","",name),el("strong","",value));$("run-metrics").append(tile)}
 $("empty").hidden=true;$("output").hidden=false;$("results").replaceChildren();$("quality").textContent=d.evaluation.passed?"✓ Validation passed":"Review needed";$("quality").className="chip "+(d.evaluation.passed?"success":"warning");
 for(const r of d.results){const item=el("article","result");item.append(el("h3","",r.label));if(r.tools?.length)item.append(el("small","muted","Tools: "+r.tools.join(", ")));item.append(el("div","content",r.content.replaceAll("**","")));$("results").append(item)}
 $("sources").replaceChildren();$("source-count").textContent=d.evidence.length+" records";for(const s of d.evidence){const item=el("details","source");item.append(el("summary","",s.label+" · "+s.id),el("pre","",JSON.stringify(s.record,null,2)));$("sources").append(item)}
 $("trace").replaceChildren();$("trace-count").textContent=d.trace.length+" events";for(const t of d.trace){const row=el("div","trace-row");row.append(el("b","",t.node.replaceAll("_"," ")+" · "+t.action),el("small","",t.detail));$("trace").append(row)}
 $("checks").replaceChildren();for(const c of d.evaluation.checks){const row=el("div","check");row.append(el("span",c.passed?"pass":"fail",c.passed?"✓":"!"),el("span","",c.name));$("checks").append(row)}
 graph("complete",(d.results||[]).map(r=>r.agent));
}
health();
