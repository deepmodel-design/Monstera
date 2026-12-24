"use strict";
const $=id=>document.getElementById(id);
const names={bheema:"Bheema",arjuna:"Arjuna",bhisma:"Bhisma",yudhishtir:"Yudhishtir",vidura:"Vidura"};
const styles={bheema:"Very aggressive",arjuna:"Aggressive",bhisma:"Balanced",yudhishtir:"Safe",vidura:"Nifty 500 proxy"};
const colors={bheema:"#9af0b6",arjuna:"#74cfec",bhisma:"#dfc17b",yudhishtir:"#baa8ff",vidura:"#c3c7c8"};
const horizons={intraday:"Intraday",swing:"Swing",short_term:"Short term",long_term:"Long term"};
const agents=[["data","Data"],["news","News"],["fundamental","Fundamental"],["technical","Technical"],["macro_sector","Macro / sector"],["quant","Quant"],["bear_case","Bear case"],["risk","Risk veto"],["committee","Committee"]];
let state=null, board=null, csrf="", selectedJob=null, stream=null, events=[], loading=false;
const fmt=new Intl.NumberFormat("en-IN",{maximumFractionDigits:0});
const precise=new Intl.NumberFormat("en-IN",{minimumFractionDigits:2,maximumFractionDigits:2});
const stamp=new Intl.DateTimeFormat("en-IN",{timeZone:"Asia/Kolkata",dateStyle:"medium",timeStyle:"medium"});
function money(v,digits=0){return v===null||v===undefined?"—":"₹"+(digits?precise:fmt).format(Number(v));}
function percent(v){return v===null||v===undefined?"—":(100*Number(v)).toFixed(2)+"%";}
function dt(v){return v?stamp.format(new Date(v)):"—";}
function el(tag,cls="",text=""){let n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined&&text!==null)n.textContent=String(text);return n;}
function clear(n){n.replaceChildren();return n;}
function err(e){$("error").textContent=e.message||String(e);$("error").classList.remove("hidden");}
function ok(){ $("error").classList.add("hidden"); }
async function api(path,body){const opt=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Monstera-CSRF":csrf},body:JSON.stringify(body)};
  let r=await fetch(path,opt),v=await r.json();if(!r.ok)throw new Error(v.error||"Request failed");return v;}
function badge(value,kind="muted"){return el("span","badge "+kind,value);}
function cell(tr,v){tr.append(el("td","",v??"—"));}
function empty(container,txt){container.append(el("div","empty",txt));}
function tableEmpty(t,n,txt){let tr=el("tr"),td=el("td","",txt);td.colSpan=n;tr.append(td);t.append(tr);}
function show(page){document.querySelectorAll(".page").forEach(n=>n.classList.toggle("hidden",n.id!==page));document.querySelectorAll(".nav").forEach(n=>n.classList.toggle("selected",n.dataset.page===page));if(page==="arena")drawChart();if(page==="workflow")renderGraph();if(page==="league")refreshLeague();if(page==="lab")refreshLab();if(page==="funnel")refreshFunnel();if(page==="mis")loadMIS();}
document.querySelectorAll(".nav").forEach(n=>n.addEventListener("click",()=>show(n.dataset.page)));
async function refresh(){
  if(loading)return;loading=true;
  try{state=await api("/api/state");csrf=state.csrf;renderJobs();renderActual();renderIdeas();renderControls();}
  catch(e){err(e)}finally{loading=false}
}
async function loadBoard(){try{ok();board=await api("/api/scoreboard?horizon="+$("arena-horizon").value+"&fold="+$("fold").value);renderBoard();}catch(e){err(e)}}
$("arena-horizon").addEventListener("change",loadBoard);$("fold").addEventListener("change",loadBoard);
function renderBoard(){
  $("arena-notice").textContent=board.notice;
  let meta=clear($("arena-meta"));for(let [label,val] of [["Initial capital",money(board.capital)],["Period",dt(board.start)+" – "+dt(board.end)],["Source","Synthetic offline replay"]]){let n=el("span");n.append(document.createTextNode(label+"  "),el("strong","",val));meta.append(n);}
  let cards=clear($("profile-cards")),table=clear($("score-table")),key=clear($("chart-key")),valid=clear($("validation-cards"));
  for(let p of board.profiles){
    let m=p.metrics,c=el("article","card profile-"+p.profile);
    c.append(el("h3","",names[p.profile]),el("div","style",styles[p.profile]),el("div","value",money(p.value)),
      el("strong",Number(m.net_return)>=0?"positive":"negative",percent(m.net_return)+" net"),el("div","loss","Max fall "+percent(m.max_drawdown)),badge(p.stage,p.profile==="vidura"?"muted":"locked"));
    cards.append(c);key.append(el("span","key profile-"+p.profile,names[p.profile]));
    let row=el("tr");[names[p.profile],percent(m.net_return),percent(m.real_cagr),percent(m.max_drawdown),m.trades,percent(m.win_rate),
    (m.average_win==null&&m.average_loss==null)?"—":money(m.average_win,1)+" / "+money(m.average_loss,1),p.risk_adjusted_rank,p.open_positions.length].forEach(x=>cell(row,x));table.append(row);
    let section=el("div","validation-entry");section.append(el("strong","",names[p.profile]+" · "+p.stage));let limits=state?.profiles.find(x=>x.id===p.profile)?.limits;if(limits)section.append(el("p","fine","Proposed limits (not actual-capital approved): risk/trade "+percent(limits.risk_trade)+" · max drawdown "+percent(limits.drawdown)+" · stock cap "+percent(limits.stock_cap)+" · sector cap "+percent(limits.sector_cap)+" · positions "+limits.max_positions));
    let calibrated=p.calibration?.count??0;section.append(el("p","fine",p.profile==="vidura"?"Synthetic benchmark proxy; no active model.":p.training_samples+" matured training labels · "+calibrated+" unseen calibrated observations · Brier "+(p.calibration?.brier==null?"unavailable":Number(p.calibration.brier).toFixed(4))));
    let list=el("ul");for(let s of p.reasons)list.append(el("li","",s));section.append(list);valid.append(section);
  }
  drawChart();
}
function svg(tag,attrs={}){let n=document.createElementNS("http://www.w3.org/2000/svg",tag);for(let [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));return n;}
function drawChart(){
  if(!board||$("arena").classList.contains("hidden"))return;
  drawCurve($("chart"),board.profiles);
}
function drawCurve(container,profiles){
  let wrap=clear(container),W=Math.max(280,wrap.clientWidth||800),H=Math.max(180,wrap.clientHeight||300),left=W<450?64:76,right=14,top=12,bottom=30;
  let all=profiles.flatMap(p=>p.series.map(x=>[Date.parse(x[0]),Number(x[1])]));
  if(!all.length){empty(wrap,"No marks in this fold.");return;}
  let t0=Math.min(...all.map(x=>x[0])),t1=Math.max(...all.map(x=>x[0])),v0=Math.min(...all.map(x=>x[1])),v1=Math.max(...all.map(x=>x[1]));
  let pad=Math.max((v1-v0)*.09,1000);v0-=pad;v1+=pad;
  const x=t=>left+(t-t0)/Math.max(1,t1-t0)*(W-left-right),y=v=>top+(v1-v)/(v1-v0)*(H-top-bottom);
  let s=svg("svg",{viewBox:"0 0 "+W+" "+H,role:"img","aria-label":"Fictional equity curves for five competitors"});
  for(let i=0;i<5;i++){let v=v0+(v1-v0)*i/4,yy=y(v);s.append(svg("line",{x1:left,y1:yy,x2:W-right,y2:yy,stroke:"#354940","stroke-dasharray":"3 4"}));let tx=svg("text",{x:left-8,y:yy+4,"text-anchor":"end"});tx.textContent=money(v);s.append(tx);}
  for(let i=0;i<3;i++){let t=t0+(t1-t0)*i/2,tx=svg("text",{x:x(t),y:H-8,"text-anchor":i===0?"start":i===2?"end":"middle"});tx.textContent=new Date(t).toLocaleDateString("en-IN",{day:"numeric",month:"short",year:"2-digit",timeZone:"Asia/Kolkata"});s.append(tx);}
  for(let p of profiles){let pts=p.series.map(([t,v])=>x(Date.parse(t))+","+y(Number(v))).join(" "),line=svg("polyline",{points:pts,fill:"none",stroke:colors[p.profile],"stroke-width":p.profile==="vidura"?2:2.5,"stroke-dasharray":p.profile==="vidura"?"5 4":"none","stroke-linecap":"round","stroke-linejoin":"round"}),title=svg("title");title.textContent=names[p.profile]+" · "+money(p.value);line.append(title);s.append(line);}
  wrap.append(s);
}
window.addEventListener("resize",()=>requestAnimationFrame(()=>{drawChart();if(league&&!$("league").classList.contains("hidden"))drawLeagueCurve();}));
function renderJobs(){
  if(!state)return;let select=$("run-history"),previous=selectedJob||select.value;clear(select);
  select.append(el("option","","Select archived run"));select.firstChild.value="";
  for(let j of state.jobs.filter(j=>j.kind!=="strategy")){let o=el("option","",names[j.profile]+" · "+horizons[j.horizon]+" · "+j.kind+" · "+j.status+" · "+dt(j.created_at));o.value=j.id;select.append(o);}
  if(previous&&state.jobs.some(j=>j.id===previous))select.value=previous;
  const busy=state.jobs.some(j=>["queued","running"].includes(j.status));let h=$("run-horizon").value;let blocked=state.controls.demo_paused||!state.controls.demo_horizons.includes(h);
  $("run").disabled=busy||blocked;$("replay").disabled=busy||blocked;
  if(selectedJob){let j=state.jobs.find(o=>o.id===selectedJob);if(j)showJob(j);}
}
function showJob(j){$("run-status").textContent=j.status.toUpperCase();$("run-status").className="badge "+(j.status==="complete"?"ok":j.status==="error"||j.status==="interrupted"?"locked":"warn");
  $("run-info").textContent=names[j.profile]+" · "+horizons[j.horizon]+" · "+j.kind+" · "+j.symbol+" · "+(j.data_cutoff?"Fixture cutoff "+dt(j.data_cutoff)+" · ":"")+(j.decision||j.error||j.status)+" · NOT READY";}
function renderGraph(){
 let graph=clear($("graph")),latest={};events.forEach(e=>latest[e.agent]=e);
 agents.forEach(([id,name],index)=>{let e=latest[id],status=e?.status||"queued",n=el("article","node "+status);
  n.append(el("span","status",String(index+1).padStart(2,"0")+" / "+status),el("h3","",name),el("p","",e?.reason||"Awaiting recorded event"));if(e){let d=el("details","node-detail");d.append(el("summary","","Event provenance"),el("p","",dt(e.processed_at)+" · fixture cutoff "+dt(e.data_cutoff)),el("p","",e.evidence_hashes.length?e.evidence_hashes.join(" · "):"No evidence IDs on this event"));n.append(d);}graph.append(n);});
 $("node-progress").textContent=Object.keys(latest).length+" / 9 observed";
 let log=clear($("event-log"));for(let e of events){let tr=el("tr");[e.seq,agents.find(x=>x[0]===e.agent)?.[1]||e.agent,e.status,dt(e.processed_at),dt(e.data_cutoff),e.reason+(e.evidence_hashes.length?" · evidence: "+e.evidence_hashes.map(h=>h.slice(0,12)).join(", "):"")].forEach(v=>cell(tr,v));log.append(tr);}
 if(!events.length)tableEmpty(log,6,"No engine events recorded for this selection.");
 $("event-count").textContent=events.length+" events";
}
function connect(id,after=0){
 if(stream)stream.close();
 if(!id)return;
 let s=new EventSource("/api/events?id="+encodeURIComponent(id)+"&after="+after);stream=s;
 s.addEventListener("workflow",e=>{let v=JSON.parse(e.data);if(selectedJob===id&&!events.some(a=>a.seq===v.seq)){events.push(v);renderGraph();}});
 s.addEventListener("done",async e=>{s.close();if(selectedJob!==id)return;showJob(JSON.parse(e.data));await refresh();await loadBoard();});
 s.addEventListener("reconnect",e=>{s.close();if(selectedJob===id)connect(id,JSON.parse(e.data).after);});
 s.onerror=()=>{s.close();if(selectedJob===id){let seen=events.at(-1)?.seq||0;setTimeout(()=>{if(selectedJob===id)connect(id,seen)},1500);}};
}
async function chooseJob(id){selectedJob=id||null;events=[];renderGraph();if(stream)stream.close();if(!id)return;
 try{let j=await api("/api/job?id="+id);showJob(j);connect(id);}catch(e){err(e);}}
$("run-history").addEventListener("change",()=>chooseJob($("run-history").value));$("run-horizon").addEventListener("change",renderJobs);
async function run(kind){try{ok();$("run").disabled=true;$("replay").disabled=true;let j=await api("/api/run",{profile:$("run-profile").value,horizon:$("run-horizon").value,kind});await refresh();await chooseJob(j.id);$("run-history").value=j.id;}catch(e){err(e);await refresh();}}
$("run").addEventListener("click",()=>run("agents"));$("replay").addEventListener("click",()=>run("replay"));
function renderIdeas(){let root=clear($("idea-list"));if(!state.alerts.length){empty(root,"No research ideas recorded. Run the fixture agents to create an audited proposal or rejection.");return;}
 for(let record of state.alerts){let a=record.alert,p=el("article","panel");let heading=el("div","idea-heading");heading.append(el("h2","",a.symbol+" · "+names[a.profile]),badge(record.status,"locked"));p.append(heading,el("p","fine",horizons[a.horizon]+" · "+a.duration_sessions+" sessions · generated "+dt(a.generated_at)+" · expires "+dt(a.expires_at)));
 let numbers=el("div","idea-nums");for(let [label,value] of [["Entry",money(a.entry_low,1)+" – "+money(a.entry_high,1)],["Stop",money(a.stop,1)],["Target",money(a.target,1)],["Target probability","Unavailable"],["Virtual quantity",a.quantity],["Stage","NOT READY"]]){let n=el("div","",label);n.append(el("strong","",value));numbers.append(n);}p.append(numbers);
 for(let [label,items] of [["Supporting case",a.pro],["Bear case",a.contra]]){p.append(el("strong","",label));let ul=el("ul");for(let v of items)ul.append(el("li","",v));p.append(ul);}
 p.append(el("strong","","Dated fixture sources"));for(let e of a.sources)p.append(el("p","source",e.source+" · "+dt(e.available_at)+" · "+e.url));
 p.append(el("strong","fine","Follow-up history"));for(let f of record.followups)p.append(el("p","source",f.kind+" · "+dt(f.at)+" · "+f.reason));let preview=el("details");preview.append(el("summary","fine","Private Telegram text preview (not sent)"),el("pre","telegram-preview",record.telegram_preview));p.append(preview);root.append(p);}
}
function renderActual(){let a=state.actual,k=clear($("actual-kpis"));
 for(let [name,val] of [["Recorded positions",a.holdings.length],["Realized P/L before tax",money(a.realized_before_tax,1)],["Recorded charges",money(a.recorded_fees,1)],["Live NAV","Unavailable"]]){let d=el("div","kpi",name);d.append(el("strong","",val));k.append(d);}
 let split=clear($("actual-split"));for(let [h,v] of Object.entries(a.horizon_cost_basis)){let n=el("span");n.append(document.createTextNode(horizons[h]+" cost basis  "),el("strong","",money(v,1)));split.append(n);}
 let t=clear($("holdings"));for(let h of a.holdings){let tr=el("tr");[h.symbol+" / "+h.isin,h.exchange,horizons[h.horizon],h.quantity,money(h.average_cost,1),money(h.cost_basis,1),"Unavailable"].forEach(v=>cell(tr,v));t.append(tr);}if(!a.holdings.length)tableEmpty(t,7,"No actual positions recorded.");
 let hist=clear($("actual-history"));for(let e of a.history){let tr=el("tr"),p=e.payload;[e.seq,e.kind,p.reference,e.kind==="manual_fill"?p.side+" "+p.qty+" "+p.symbol+" @ "+money(p.price,1)+" · "+dt(p.at):p.reason].forEach(v=>cell(tr,v));hist.append(tr);}if(!a.history.length)tableEmpty(hist,4,"Your actual manual record is empty.");
}
$("fill-form").addEventListener("submit",async ev=>{ev.preventDefault();try{ok();let f=Object.fromEntries(new FormData(ev.target));if(!f.confirmed)throw new Error("Confirm this transaction already occurred.");delete f.confirmed;f.qty=Number(f.qty);f.at=new Date(f.at).toISOString();f.isin=f.isin.toUpperCase();f.symbol=f.symbol.toUpperCase();if(!confirm("Save this completed transaction to the private audit ledger? This does not place an order."))return;await api("/api/actual/record",f);ev.target.reset();await refresh();}catch(e){err(e)}});
$("void-form").addEventListener("submit",async ev=>{ev.preventDefault();try{ok();if(!confirm("Append a correction without deleting the original record?"))return;await api("/api/actual/void",Object.fromEntries(new FormData(ev.target)));ev.target.reset();await refresh();}catch(e){err(e)}});
function renderControls(){let c=state.controls;$("pause").textContent=c.demo_paused?"Resume demo":"Pause demo";let root=clear($("horizon-controls"));
 for(let [h,name] of Object.entries(horizons)){let n=el("div","control"),d=el("div");d.append(el("strong","",name),el("p","","Fixture research only; real signals disabled."));let b=el("button","secondary",c.demo_horizons.includes(h)?"Disable demo":"Enable demo");b.addEventListener("click",async()=>{try{ok();await api("/api/control",{horizon:h,enabled:!c.demo_horizons.includes(h)});await refresh();}catch(e){err(e)}});n.append(d,b);root.append(n);}
}
$("pause").addEventListener("click",async()=>{try{ok();await api("/api/control",{paused:!state.controls.demo_paused});await refresh();}catch(e){err(e)}});
(async()=>{renderGraph();await refresh();await loadBoard();if(state?.jobs.some(j=>j.kind!=="strategy")){let recent=state.jobs.find(j=>j.kind!=="strategy");await chooseJob(recent.id);$("run-history").value=recent.id;}setInterval(refresh,2500);})();

let league=null,leagueBusy=false;
async function refreshLeague(){
  if(leagueBusy)return;
  try{league=await api("/api/league");renderLeague();}catch(e){err(e);}
}
function drawLeagueCurve(){if(!league)return;let key=clear($("league-key"));for(let p of league.profiles)key.append(el("span","key profile-"+p.profile,names[p.profile]));drawCurve($("league-chart"),league.profiles.map(p=>({...p,series:p.curve})));}
function renderLeague(){
  const l=league;if(!l)return;const status=l.status.status||"not_started";
  $("league-status").textContent=(l.status.stale?"STALE / ":"")+status.toUpperCase();
  $("league-status").className="badge "+(l.status.stale||status==="error"?"locked":status==="processing"?"warn":"muted");
  $("league-tick").disabled=l.control.paused||(["processing","waiting"].includes(status)&&!l.status.stale)||status==="fixture_exhausted"||leagueBusy;
  $("league-pause").textContent=l.control.paused?"Resume runner":"Pause runner";
  let meta=clear($("league-meta"));
  for(let [label,v] of [["Virtual starting capital",money(l.virtual_capital)],["Complete sessions",l.completed],["Partial session",l.partial_cycle||"—"],["Actual elapsed observation days",Number(l.wall_observed_days).toFixed(3)],["Last receipt (IST)",dt(l.last_receipt)],["Heartbeat (IST)",dt(l.status.heartbeat)],["Real paper requirement","NOT MET"]]){
    let n=el("span");n.append(document.createTextNode(label+"  "),el("strong","",v));meta.append(n);
  }
  let hc=clear($("league-control-horizons"));for(let [h,name] of Object.entries(horizons)){let b=el("button","secondary",name+": "+(l.control.horizons.includes(h)?"enabled":"disabled"));b.addEventListener("click",()=>leagueControl({horizon:h,enabled:!l.control.horizons.includes(h)}));hc.append(b);}
  let cards=clear($("league-cards")),table=clear($("league-table")),ex=clear($("league-exposures")),positions=clear($("league-positions"));
  for(let p of l.profiles){
    let c=el("article","card profile-"+p.profile);c.append(el("h3","",names[p.profile]),el("div","style",styles[p.profile]),el("div","value",money(p.value)),el("strong",Number(p.net_return)>=0?"positive":"negative",percent(p.net_return)+" marked"),el("div","loss","Max fall "+percent(p.max_drawdown)),badge(p.stage,p.profile==="vidura"?"muted":"locked"));cards.append(c);
    let tr=el("tr");[names[p.profile],money(p.cash),money(p.net_profit),p.profit_rank??(p.competition_status==="benchmark"?"Benchmark":p.competition_status==="drawdown_limit_reached"?"Ineligible":"—"),percent(p.net_return),percent(p.max_drawdown),p.trades,percent(p.win_rate),money(p.average_win,1)+" / "+money(p.average_loss,1),p.risk_adjusted_rank,p.open_positions.length+" / "+p.pending].forEach(v=>cell(tr,v));table.append(tr);
    let xt=el("tr");[names[p.profile],...Object.keys(horizons).map(h=>money(p.horizon_exposure[h]))].forEach(v=>cell(xt,v));ex.append(xt);
    for(let v of p.open_positions){let row=el("tr");[names[p.profile],v.symbol,horizons[v.horizon],v.qty,money(v.entry,1),money(v.mark,1),money(v.stop,1),money(v.target,1)].forEach(x=>cell(row,x));positions.append(row);}
  }
  if(!positions.children.length)tableEmpty(positions,8,"No open active positions in the completed fixture sessions.");
  $("league-cycle").max=String(Math.max(1,l.completed));
  $("league-audit").disabled=!l.completed;drawLeagueCurve();
}
async function leagueControl(body){try{ok();await api("/api/league/control",body);await refreshLeague();}catch(e){err(e)}}
$("league-pause").addEventListener("click",()=>leagueControl({paused:!league.control.paused}));
$("league-tick").addEventListener("click",async()=>{if(leagueBusy)return;try{ok();leagueBusy=true;$("league-tick").disabled=true;$("league-status").textContent="PROCESSING FIXTURE";await api("/api/league/tick",{});}catch(e){err(e)}finally{leagueBusy=false;await refreshLeague();}});
$("league-audit").addEventListener("click",async()=>{try{ok();const profile=$("league-profile").value,cycle=Number($("league-cycle").value);let record=await api("/api/league/history?profile="+profile+"&cycle="+cycle),root=clear($("league-audit-data")),r=record.result;
  root.append(el("p","fine","Cycle "+record.cycle+" · "+names[profile]+" · raw input "+record.raw_hash+" · actual receipt "+dt(record.recorded_at)));
  for(let e of r.events)root.append(el("p","fine",dt(e.at)+" · "+e.kind+" · "+(e.isin||"")+" · "+(e.reason||e.idea_id||"")));
  for(let s of r.scans){let d=el("details","validation-entry");d.append(el("summary","",horizons[s.horizon]+" · "+s.symbol+" · "+(s.result?.disposition||"REJECTED")));for(let e of s.events)d.append(el("p","fine",e.seq+" · "+e.agent+" · "+e.status+" · "+e.reason+" · "+dt(e.processed_at)));root.append(d);}
 }catch(e){err(e)}});
setInterval(()=>{if(!$("league").classList.contains("hidden"))refreshLeague()},3000);

let labRequested=false,labLoading=false;
async function refreshLab(){
  if(labLoading)return;labLoading=true;
  const profile=$("lab-profile").value,horizon=$("lab-horizon").value;
  try{
    const l=await api("/api/strategy-lab?profile="+encodeURIComponent(profile)+"&horizon="+encodeURIComponent(horizon));
    if(profile===$("lab-profile").value&&horizon===$("lab-horizon").value)renderLab(l);
  }catch(e){err(e)}finally{labLoading=false;}
}
function renderLab(l){
  const status=l.job?.status||"not_started";
  $("lab-job-status").textContent=status.toUpperCase();
  $("lab-job-status").className="badge "+(status==="complete"?"ok":status==="error"||status==="interrupted"?"locked":status==="running"?"warn":"muted");
  $("lab-run").disabled=labRequested||l.busy||l.paused||l.next_generation>5;
  $("lab-run").textContent=l.next_generation>5?"Fictional generations exhausted":"Run fictional generation "+l.next_generation;
  let meta=clear($("lab-meta"));
  for(let [label,v] of [["Completed batches",l.completed.length],["Reserved / incomplete",l.pending],["Archived failures",l.graveyard.length],["Operational promotion","BLOCKED"],["Recent receipt (IST)",dt(l.job?.finished_at)]]){
    let n=el("span");n.append(document.createTextNode(label+"  "),el("strong","",v));meta.append(n);
  }
  if(l.job?.error)meta.append(el("span","fine",l.job.error));
  let root=clear($("lab-results")),grave=clear($("lab-graveyard"));
  if(!l.completed.length)empty(root,"No completed strategy trial for this competitor and horizon. Run a fictional generation to begin.");
  for(let batch of l.completed.slice().reverse()){
    const block=el("article","validation-entry");
    block.append(el("h3","", "Generation "+(batch.trial_plan.fixture_generation??"custom")+" · "+dt(batch.completed_at)),
      el("p","fine","Batch "+batch.batch_id.slice(0,16)+" · dataset "+batch.trial_plan.dataset_hash.slice(0,16)+" · capital "+money(batch.trial_plan.capital)+" · fresh confirmation required"));
    for(let result of batch.results){
      const c=result.card,decision=batch.selection.decisions.find(d=>d.card_id===c.card_id);
      let d=el("details","validation-entry");
      d.append(el("summary","",c.title+" · "+decision.status+(batch.selection.research_leader===c.card_id?" · research reference":"")),
        el("p","fine","Version "+c.version+" · "+c.card_id.slice(0,16)+(c.parent?" · parent "+c.parent.slice(0,16):"")+" · "+c.hypothesis),
        el("p","fine",c.data_source+" · "+c.limitations),
        el("p","fine",c.entry_rule+" · threshold "+percent(c.threshold)+" · stop ATR "+c.stop_atr+" · reward/risk "+c.target_reward_risk+" · max "+c.max_duration_bars+" bars"),
        el("p","fine","Base weights: "+Object.entries(c.features).map(([k,v])=>k+"="+v).join(" · ")),
        el("p","fine","Regimes: "+c.regimes.join(", ")+" · overrides "+(Object.keys(c.regime_overrides).length?JSON.stringify(c.regime_overrides):"none")),
        el("p","fine","Risk/trade "+percent(c.risk_limits.risk_trade)+" · max fall "+percent(c.risk_limits.drawdown)+" · stock cap "+percent(c.risk_limits.stock_cap)+" · "+c.exit_rule));
      for(let f of result.folds){
        const m=f.result,n=f.calibration;
        d.append(el("p","fine","Test "+dt(f.fold.test_start)+" to "+dt(f.fold.test_end)+" · trained labels "+f.training_samples+" · net "+percent(m.net_return)+" · benchmark "+percent(m.benchmark_net_return)+" · drawdown "+percent(m.max_drawdown)+" · stressed "+percent(f.stress_net_return)+" · trades "+m.trades+" · costs "+money(m.cost,1)+" · taxes "+money(m.tax,1)+" · calibrated "+n.count+" · Brier "+(n.brier==null?"unavailable":Number(n.brier).toFixed(4))+" · calibration error "+percent(n.ece)));
        for(let [reg,v] of Object.entries(f.regime_results))d.append(el("p","fine",reg+": "+v.feature_observations+" observed, "+v.resolved+" resolved trades, "+money(v.net_trade_pnl,1)+" net trade P&L (entry regime)"));
      }
      let list=el("ul");for(let reason of decision.reasons)list.append(el("li","",reason));d.append(list);block.append(d);
    }
    root.append(block);
  }
  if(!l.graveyard.length)empty(grave,"No archived failures in this selection.");
  for(let g of l.graveyard.slice().reverse()){
    let card=l.completed.find(b=>b.batch_id===g.batch_id)?.results.find(r=>r.card_id===g.card_id)?.card;
    let d=el("details","validation-entry");d.append(el("summary","", (card?.title||g.card_id.slice(0,16))+" · "+g.status),el("p","fine","Batch "+g.batch_id.slice(0,16)));
    let ul=el("ul");for(let reason of g.reasons)ul.append(el("li","",reason));d.append(ul);grave.append(d);
  }
}
$("lab-profile").addEventListener("change",refreshLab);$("lab-horizon").addEventListener("change",refreshLab);$("lab-refresh").addEventListener("click",refreshLab);
$("lab-run").addEventListener("click",async()=>{if(labRequested)return;labRequested=true;$("lab-run").disabled=true;
 try{ok();await api("/api/run",{profile:$("lab-profile").value,horizon:$("lab-horizon").value,kind:"strategy"});}
 catch(e){err(e)}finally{labRequested=false;await refreshLab();}
});
setInterval(()=>{if(!$("lab").classList.contains("hidden"))refreshLab()},2500);

let funnelLoading=false,funnelQueued=false;
const gateNames={input:"Observed input",enabled:"Enabled horizons",data:"Data & eligibility",news:"News",fundamental:"Fundamentals",technical:"Technical",macro_sector:"Macro / sector",quant:"Quant",bear_case:"Bear case",risk:"Risk veto",committee:"Committee"};
async function refreshFunnel(){
  if(funnelLoading){funnelQueued=true;return;}funnelLoading=true;
  const profile=$("funnel-profile").value,mode=$("funnel-mode").value,cycle=mode==="archive"?$("funnel-cycle").value:mode;
  $("funnel-cycle").disabled=mode!=="archive";
  try{
    const f=await api("/api/funnel?profile="+encodeURIComponent(profile)+"&cycle="+encodeURIComponent(cycle));
    if(profile===$("funnel-profile").value&&mode===$("funnel-mode").value)renderFunnel(f);
  }catch(e){err(e)}finally{funnelLoading=false;if(funnelQueued){funnelQueued=false;refreshFunnel();}}
}
function renderFunnel(f){
  $("funnel-status").textContent=f.status.toUpperCase();
  $("funnel-status").className="badge "+(f.committed?"ok":f.status==="processing"?"warn":"muted");
  let openKeys=new Set([...$("funnel-candidates").querySelectorAll("details[open]")].map(d=>d.dataset.candidate));
  let meta=clear($("funnel-meta")),bars=clear($("funnel-bars")),table=clear($("funnel-table")),details=clear($("funnel-candidates"));
  for(let [label,v] of [["Cycle",f.cycle??"—"],["Commit",f.committed?"Verified":"Not committed"],["Fixture date",f.fixture_day??"—"],["Last observed active callback",names[f.last_observed_profile]??"—"],["Last receipt",dt(f.updated_at)],["Coverage",f.coverage]]){
    let n=el("span");n.append(document.createTextNode(label+"  "),el("strong","",v));meta.append(n);
  }
  if(!f.gates.length){empty(bars,"No recorded fixture cycle. Advance a fictional session in Paper operations.");tableEmpty(table,6,"No counts recorded.");return;}
  const max=Math.max(1,f.gates[0].candidate_count);
  for(let g of f.gates){
    let item=el("div","funnel-step"),p=el("progress","");p.max=max;p.value=g.candidate_count;p.setAttribute("aria-label",gateNames[g.stage]+" surviving candidates");
    item.append(el("strong","",gateNames[g.stage]),p,el("span","",g.unique_stock_count+" stocks / "+g.candidate_count+" candidates"));bars.append(item);
    let tr=el("tr");[gateNames[g.stage],g.unique_stock_count,g.candidate_count,g.evaluated,g.pending,g.failures].forEach(x=>cell(tr,x));table.append(tr);
  }
  for(let c of f.candidates){
    const d=el("details","validation-entry");d.dataset.candidate=c.key;d.open=openKeys.has(c.key);d.append(el("summary","",c.symbol+" · "+horizons[c.horizon]+" · "+c.state),
      el("p","fine",c.isin+" · "+c.sector+" · "+c.source+" · run "+(c.run_id??"not started")));
    if(c.first_nonpass)d.append(el("p","fine","First non-pass: "+gateNames[c.first_nonpass.agent]+" · "+c.first_nonpass.status+" · "+c.first_nonpass.reason));
    if(!c.events.length)d.append(el("p","fine","No recorded agent events."));
    for(let e of c.events)d.append(el("p","fine",e.seq+" · "+gateNames[e.agent]+" · "+e.status+" · "+dt(e.processed_at)+" · "+e.reason+" · evidence "+(e.evidence_hashes.length?e.evidence_hashes.map(h=>h.slice(0,12)).join(", "):"none recorded")));
    details.append(d);
  }
}
for(let id of ["funnel-profile","funnel-mode","funnel-cycle"])$(id).addEventListener("change",refreshFunnel);
$("funnel-refresh").addEventListener("click",refreshFunnel);
setInterval(()=>{if(!$("funnel").classList.contains("hidden")&&$("funnel-mode").value==="live")refreshFunnel()},3000);

let misLoading=false,misQueued=false,misQuery=null,misVersion=0;
function makeMISQuery(){
  let q=new URLSearchParams({profile:$("mis-profile").value,horizon:$("mis-horizon").value,sector:$("mis-sector").value,model:$("mis-model").value});
  const dateMode=$("mis-from-date").value||$("mis-to-date").value;
  if(dateMode){if($("mis-from-date").value)q.set("from_date",$("mis-from-date").value);if($("mis-to-date").value)q.set("to_date",$("mis-to-date").value);}
  else{q.set("start",$("mis-start").value||"1");if($("mis-end").value)q.set("end",$("mis-end").value);}
  return q;
}
async function loadMIS(){
  if(misLoading){misQueued=true;return;}misLoading=true;misQuery=null;$("mis-export").disabled=true;const version=misVersion;
  try{ok();const q=makeMISQuery(),m=await api("/api/mis?"+q.toString());
    if(version===misVersion){renderMIS(m);misQuery=q;$("mis-export").disabled=!m.reconciled;}
  }catch(e){err(e);$("mis-status").textContent="NOT VERIFIED";}finally{misLoading=false;if(misQueued){misQueued=false;loadMIS();}}
}
function selectOptions(id,values){
  let s=$(id),prev=s.value;clear(s);let all=el("option","","All");all.value="all";s.append(all);
  for(let v of values){let o=el("option","",v);o.value=v;s.append(o);}
  if(prev!=="all"&&!values.includes(prev)){let o=el("option","",prev+" (no matches in period)");o.value=prev;s.append(o);}
  s.value=prev||"all";
}
function renderMIS(m){
  $("mis-status").textContent=m.reconciled?"RECONCILED":"NO COMPLETED SESSIONS";
  $("mis-status").className="badge "+(m.reconciled?"ok":"muted");
  selectOptions("mis-sector",m.options.sectors);selectOptions("mis-model",m.options.models);
  const k=clear($("mis-kpis"));
  for(let [name,value] of [["Open NAV",money(m.opening_nav,1)],["Closing NAV",money(m.closing_nav,1)],["Total marked P&L",money(m.totals?.net_pnl,1)],["Selected P&L",money(m.selected_totals?.net_pnl,1)],["Recorded fees",money(m.totals?.fees,1)],["Recorded taxes",money(m.totals?.taxes,1)]]){
    let box=el("div","kpi",name);box.append(el("strong","",value));k.append(box);
  }
  let daily=clear($("mis-daily")),trades=clear($("mis-trades")),breakdown=clear($("mis-breakdown")),positions=clear($("mis-positions"));
  for(let d of m.daily){let tr=el("tr");[d.cycle+" / "+d.fixture_day,money(d.opening_nav,1),money(d.closing_nav,1),money(d.opening_cash,1),money(d.closing_cash,1),money(d.realized,1),money(d.unrealized_change,1),money(d.portfolio_nav_change,1),money(d.selected?.net_pnl,1),money(d.fees,1),money(d.taxes,1),money(d.reconciliation_residual,1)].forEach(v=>cell(tr,v));daily.append(tr);}
  for(let x of m.breakdown){let tr=el("tr");[x.symbol,x.sector,horizons[x.horizon],x.model_id,money(x.realized,1),money(x.unrealized_change,1),money(x.net_pnl,1),money(x.fees,1),money(x.taxes,1),x.entries+" / "+x.exits].forEach(v=>cell(tr,v));breakdown.append(tr);}
  for(let x of m.trades){let tr=el("tr");[x.cycle,dt(x.at),x.symbol,x.side,x.qty,money(x.price,1),money(x.fee,1),money(x.tax,1),money(x.realized_net_trade_pnl,1),horizons[x.horizon]+" / "+x.model_id,x.reason,x.run_id.slice(0,12)+" / "+x.idea_id.slice(0,12)].forEach(v=>cell(tr,v));trades.append(tr);}
  for(let x of m.positions){let tr=el("tr");[x.symbol,x.sector,horizons[x.horizon],x.model_id,x.qty,money(x.entry,1),money(x.mark,1),money(x.value,1),money(x.unrealized,1)].forEach(v=>cell(tr,v));positions.append(tr);}
  if(!daily.children.length)tableEmpty(daily,12,m.notice);
  if(!trades.children.length)tableEmpty(trades,12,"No selected virtual fills in this period.");
  if(!breakdown.children.length)tableEmpty(breakdown,10,"No selected strategy attribution.");
  if(!positions.children.length)tableEmpty(positions,9,"No selected open virtual positions.");
}
$("mis-profile").addEventListener("change",()=>{misVersion++;$("mis-horizon").value="all";$("mis-sector").value="all";$("mis-model").value="all";loadMIS();});
$("mis-load").addEventListener("click",loadMIS);
for(let id of ["mis-start","mis-end","mis-from-date","mis-to-date","mis-horizon","mis-sector","mis-model"])$(id).addEventListener("change",()=>{misVersion++;misQuery=null;$("mis-export").disabled=true;});
$("mis-export").addEventListener("click",()=>{
 if(!misQuery)return;let q=new URLSearchParams(misQuery);q.set("format","csv");q.set("report",$("mis-export-kind").value);
 let a=el("a");a.href="/api/mis?"+q.toString();a.download="monstera-fictional-"+$("mis-export-kind").value+".csv";document.body.append(a);a.click();a.remove();
});
