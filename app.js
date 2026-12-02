const providers=[
 {name:"Kaggle Notebooks",initials:"Ka",type:"GPU · Notebook sessions",kind:["gpu","cpu"],status:"Free with limits",badge:"badge-limited",hardware:"Up to 30 GPU hours/week in official GPU tips; quota can float with demand. GPU sessions up to 9 hours; notebooks have a 12-hour execution cap and 20 GB saved output.",fit:"Notebook-only. Official MCP tools document status and cancellation, but the submit response does not expose the cancellation session ID; no official quota query is documented. Check your account for remaining quota.",url:"https://www.kaggle.com/docs/notebooks",action:"Open Kaggle"},
 {name:"Google Colab",initials:"Co",type:"GPU · Interactive notebooks",kind:["gpu","cpu"],status:"Free with limits",badge:"badge-limited",hardware:"Free CPU/GPU/TPU notebooks. GPU model and usage limits vary; free sessions can run up to 12 hours.",fit:"Manual notebook use; no guaranteed capacity or supported general job dispatch API.",url:"https://research.google.com/colaboratory/faq.html",action:"Open Colab"},
 {name:"Hugging Face ZeroGPU",initials:"HF",type:"GPU · Hosted Spaces",kind:["gpu"],status:"5 min/day",badge:"badge-limited",hardware:"Free account: 5 GPU minutes per rolling 24 hours. Shared large allocation is half an RTX Pro 6000 Blackwell (48 GB); xlarge uses twice the quota.",fit:"Quota can be read via the official hf CLI/API. Only compatible hosted Gradio Spaces, not arbitrary project code or training. Queue varies; an active call cannot be stopped by CloudPilot.",url:"https://huggingface.co/docs/hub/spaces-zerogpu",action:"View ZeroGPU docs"},
 {name:"Paperspace Gradient",initials:"Pa",type:"CPU + GPU · Notebooks",kind:["gpu","cpu"],status:"Free plan · capacity limits",badge:"badge-limited",hardware:"Free CPU C4 and GPU M4000 notebook options; up to 6 hours, one free notebook at a time; free machines are public.",fit:"Notebook-only free machines. Public-workspace constraint means do not send private code/data.",url:"https://docs.digitalocean.com/products/paperspace/pricing/",action:"Open Paperspace"},
 {name:"Lightning AI",initials:"Li",type:"CPU + GPU · Studios",kind:["gpu","cpu"],status:"Free studio + starter credits",badge:"badge-limited",hardware:"One free CPU Studio, 4-hour restarts. New accounts may receive starter GPU credits; some advertised credits require phone verification/card.",fit:"SDK/SSH-supported studios, but starter GPU access is limited and excess use can become billable. Keep excluded from auto-run until spend controls are verified.",url:"https://studio.lightning.ai/pricing/",action:"View pricing"},
 {name:"SageMaker Studio Lab",initials:"SL",type:"CPU + GPU · Jupyter",kind:["gpu","cpu"],status:"Existing users only",badge:"badge-closed",hardware:"GPU up to 4 hours per session and 4 hours per 24 hours; CPU up to 8 hours per 24 hours; 15 GB storage.",fit:"AWS says it is no longer open to new customers. Legacy accounts only; JupyterLab, not a new user integration.",url:"https://docs.aws.amazon.com/sagemaker/latest/dg/studio-lab-availability-change.html",action:"Check AWS status"},
 {name:"Modal Starter",initials:"Mo",type:"CPU + GPU · Serverless",kind:["gpu","cpu"],status:"$30 monthly included usage",badge:"badge-limited",hardware:"$30/month compute included on Starter; CPU/GPU usage is metered and charges may apply beyond the allowance.",fit:"Strong serverless job API for containerized tasks, but excluded from free-only mode due to possible overage.",url:"https://modal.com/pricing",action:"View pricing"},
 {name:"Oracle Cloud Always Free",initials:"Or",type:"CPU · General-purpose VM",kind:["cpu"],status:"Always Free quota",badge:"badge-free",hardware:"Up to 2 Arm OCPUs and 12 GB RAM total; object and block storage quotas are also listed.",fit:"Candidate small CPU backend; requires account setup and home-region capacity, and idle instances may be reclaimed.",url:"https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm",action:"View free tier"},
 {name:"GitHub Actions",initials:"GH",type:"CPU · Build/test jobs",kind:["cpu"],status:"Free for public repo standard runners",badge:"badge-free",hardware:"Standard hosted runners are free for public repositories. Private repositories receive monthly minutes and storage based on plan.",fit:"Integrated for this CloudPilot workflow only; public repositories only in free-only mode.",url:"https://docs.github.com/en/actions/concepts/billing-and-usage",action:"View Actions limits"},
 {name:"Cloudflare Workers",initials:"Cf",type:"CPU · Serverless functions",kind:["cpu"],status:"Free request quota",badge:"badge-free",hardware:"Free plan: 100,000 requests/day and 10 ms CPU per invocation; 128 MB memory.",fit:"Small control-plane endpoints only; not general-purpose job compute.",url:"https://developers.cloudflare.com/workers/platform/limits/",action:"View limits"}
];
const $=id=>document.getElementById(id);
let device={cores:navigator.hardwareConcurrency||null,ram:navigator.deviceMemory||null,gpu:false,gpuName:"Not exposed",battery:null,webgpu:false,cpuUsage:null,gpuUsage:null,ramUsed:null,ramAvailable:null,diskAvailable:null,gpuTemperature:null};
let dayPlanData=null,planFormLoaded=false,gpuCapacityData=null,planApprovalScope=null,planCloudApprovalScope=null;
let activity=[],agentOnline=false,selectedProject=null,cloudInfo=null,serverJobs=[],pendingJob=null,pollTimer=null,gpuCapacityTimer=null,activeFilter="all",providerQuery="";
function meter(id,value){$(id).style.width=Math.max(8,Math.min(100,Number(value)||0))+"%"}
function esc(value){return String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]))}
async function api(path,options={}){const response=await fetch(path,{...options,cache:"no-store",headers:{"Content-Type":"application/json",...(options.headers||{})}});const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.error||data.message||"The local companion request failed.");return data}
function renderPower(){const b=device.battery;if(!b||b.available===false){$("power-value").textContent="Unavailable";$("power-note").textContent=agentOnline?"Battery details are not exposed on this device":"Browser does not expose battery status";meter("power-meter",8);return}const level=b.level??b.percent;$("power-value").textContent=b.charging?"Plugged in":level+"% battery";$("power-note").textContent=b.charging?"Power connected":"Battery may limit sustained workloads";meter("power-meter",level)}
function renderDevice(){
 const c=device.cores,r=device.ram;
 $("device-source-note").textContent=agentOnline?"Local companion · "+(device.platform||"operating system unavailable"):"Browser estimates · start the Windows companion for live system details";
 $("cpu-value").textContent=c?c+" threads"+(device.cpuUsage!==null?" · "+device.cpuUsage+"% used":""):"Not exposed";
 $("cpu-note").textContent=agentOnline?((device.processor?device.processor+" · ":"")+(device.cpuUsage===null?"Sampling current system load":"Live system sample")):(c?"Browser hint only · start companion for live load":"Browser hid logical CPU count");
 meter("cpu-meter",device.cpuUsage!==null?device.cpuUsage:(c?Math.min(100,c*6):10));
 $("ram-value").textContent=r?r+" GB"+(device.ramUsed!==null?" · "+device.ramUsed+"% used":" hint"):"Not exposed";
 $("ram-note").textContent=agentOnline?"Installed memory; "+(device.ramAvailable??"—")+" GB currently available":(r?"Approximate browser hint · may be capped":"Browser hid the memory hint");
 meter("ram-meter",device.ramUsed!==null?device.ramUsed:(r?Math.min(100,r*4):10));
 $("gpu-value").textContent=device.gpu?device.gpuName:"Not detected";
 const temp=device.gpuTemperature!==null?" · GPU "+device.gpuTemperature+"°C":"";
 $("gpu-note").textContent=device.gpu?(device.gpuFree!==undefined?device.gpuFree+" MB free · "+(device.gpuUsage??"—")+"% used"+temp:(agentOnline?device.gpuNote||"GPU model detected; live memory and load are unavailable":"GPU visible in browser; dedicated memory unavailable")):(agentOnline?device.gpuNote||"GPU details unavailable":"GPU details unavailable; browser cannot reliably identify the graphics hardware");
 meter("gpu-meter",device.gpuUsage??(device.gpuFree!==undefined?35:0));
 $("disk-value").textContent=device.diskAvailable!==null?device.diskAvailable+" GB free":"Not exposed";
 $("disk-note").textContent=agentOnline?"Free space on selected project drive":"Browser cannot read project disk space";
 meter("disk-meter",device.diskAvailable!==null?Math.max(8,100-Math.min(100,device.diskAvailable*2)):8);
 renderPower();renderRouteAdvice()
}
async function detectBrowserDevice(){device.cores=navigator.hardwareConcurrency||null;device.ram=navigator.deviceMemory||null;device.gpu=false;device.gpuFree=undefined;device.gpuUsage=null;device.gpuName="Not exposed";if(navigator.gpu){try{const adapter=await navigator.gpu.requestAdapter();if(adapter){device.gpu=true;device.webgpu=true;const info=adapter.info||{};device.gpuName=info.description||info.device||"WebGPU adapter available"}}catch(e){}}if(navigator.getBattery){try{const b=await navigator.getBattery();device.battery={level:Math.round(b.level*100),charging:b.charging};b.addEventListener("levelchange",()=>{device.battery={level:Math.round(b.level*100),charging:b.charging};renderPower()});b.addEventListener("chargingchange",()=>{device.battery={level:Math.round(b.level*100),charging:b.charging};renderPower()})}catch(e){}}renderDevice()}
function applyAgentStatus(data){
 device.processor=data.processor||"";device.platform=data.platform||"";
 device.cores=data.logical_threads||device.cores;device.ram=data.ram?.total_gb||device.ram;
 device.ramUsed=data.ram?.used_percent??null;device.ramAvailable=data.ram?.available_gb??null;
 device.cpuUsage=data.cpu_usage??null;device.battery=data.battery;
 device.diskAvailable=data.disk_available_gb??null;
 device.webgpu=false;device.gpuNote=data.gpu?.note||"GPU details unavailable from the companion";
 if(data.gpu?.available&&data.gpu.devices?.length){const g=data.gpu.devices[0];device.gpu=true;device.gpuName=g.name;device.gpuFree=g.memory_free_mb;device.gpuUsage=g.utilization_percent;device.gpuTemperature=g.temperature_c??null}
 else{device.gpu=false;device.gpuName="Not detected";device.gpuFree=undefined;device.gpuUsage=null;device.gpuTemperature=null}
 $("cpu-note").title=data.cpu_usage_note||"";$("gpu-note").title=(data.cpu_temperature_note||"CPU temperature unavailable")+(data.gpu?.note?" · "+data.gpu.note:"");
 renderDevice()
}
function paintAgentStatus(online,message){
 agentOnline=online;$("agent-pill").innerHTML="<i></i> "+(online?"Companion connected":"Companion offline");
 const hosted=location.hostname.endsWith("github.io");
 $("agent-message").textContent=message||(online?"Device details stay on this laptop.":hosted?"This GitHub Pages preview is view-only and cannot connect to your laptop. Download the app ZIP and start start_windows.bat on Windows.":"Start start_windows.bat on Windows, keep its window open, then refresh this local page.");
 $("select-project").disabled=!online;
 $("day-plan-form").disabled=!online||!selectedProject?.selected;
 if(!online){$("day-plan-status").textContent=hosted?"Automatic day plans only run in the local app while the companion is open.":"Start the local companion to save or run a day plan."}
}
function renderProviders(filter=activeFilter){activeFilter=filter;const query=providerQuery.trim().toLowerCase();const list=providers.filter(p=>(filter==="all"||p.kind.includes(filter))&&(!query||[p.name,p.type,p.status,p.hardware,p.fit].some(v=>v.toLowerCase().includes(query))));$("providers-grid").innerHTML=list.map(p=>'<article class="provider-card"><div class="provider-header"><div class="provider-logo">'+esc(p.initials)+'</div><div><div class="provider-title">'+esc(p.name)+'</div><div class="provider-type">'+esc(p.type)+'</div></div><span class="provider-badge '+esc(p.badge)+'">'+esc(p.status)+'</span></div><p class="provider-spec">'+esc(p.hardware)+'</p><div class="provider-bottom"><small>'+esc(p.fit)+'</small><a href="'+esc(p.url)+'" target="_blank" rel="noopener noreferrer">'+esc(p.action)+' ↗</a></div></article>').join("")||'<div class="no-tasks">No matching providers.</div>'}
function updateCounts(){$("provider-count").textContent=providers.length;$("all-count").textContent=providers.length;$("gpu-count").textContent=providers.filter(p=>p.kind.includes("gpu")).length;$("cpu-count").textContent=providers.filter(p=>p.kind.includes("cpu")).length}
function recommendedMode(){const overloaded=(device.cpuUsage!==null&&device.cpuUsage>=80)||(device.ramAvailable!==null&&device.ramAvailable<1.5);return overloaded&&cloudInfo?.available?"github-actions":"local"}
function renderRouteAdvice(){const el=$("route-advice");if(!el)return;if(!selectedProject?.selected){el.textContent="Choose a project to get a local-first placement suggestion.";return}const overloaded=(device.cpuUsage!==null&&device.cpuUsage>=80)||(device.ramAvailable!==null&&device.ramAvailable<1.5);if(overloaded&&cloudInfo?.available){el.innerHTML="<strong>Suggestion: GitHub Actions</strong> · Local CPU or free RAM is tight. Review the job and approve sending this public repository to its standard runner.";return}if(overloaded&&!cloudInfo?.available){el.innerHTML="<strong>Suggestion: wait or run locally</strong> · The laptop looks busy and no eligible free cloud workflow is available.";return}if(device.cpuUsage===null){el.innerHTML="<strong>Suggestion: local</strong> · Device load is not available yet; the app will use your laptop unless you choose a cloud job.";return}el.innerHTML="<strong>Suggestion: local</strong> · The laptop has available CPU and memory. Review the command before it runs."}
function renderGpuCapacity(data){
 gpuCapacityData=data||null;
 const cards=$("gpu-capacity-cards");
 const rows=data?.providers||[];
 cards.innerHTML=rows.map(p=>{
  let detail=p.message||"Provider information unavailable.";
  if(p.id==="huggingface"&&p.status==="connected"){
   const rem=Math.max(0,Number(p.remaining_seconds)||0);
   detail="Your account currently has "+Math.floor(rem/60)+" min "+(rem%60)+" sec left of "+Math.floor((Number(p.base_seconds)||300)/60)+" min. "+
    (p.resets_at?"Quota reset: "+p.resets_at+".":"Quota reset time is not reported yet.")+" "+p.message;
  }
  if(p.id==="kaggle")detail="Published maximum: up to 30 GPU h/week (about 4 h 17 min/day only if evenly spread). This is a planning average, not a guaranteed daily amount. Session cap: up to 9 GPU h; quota may float. Check your Kaggle account for actual remaining time. "+(p.reset||"")+" "+p.message;
  if(p.id==="colab")detail="GPU time remaining: unknown; Google varies free GPU availability and does not guarantee a fixed daily quota. Session maximum: up to 12 h, subject to activity and capacity. "+p.message;
  return '<article class="gpu-capacity-card"><div><strong>'+esc(p.name)+'</strong><span class="gpu-capacity-status">'+esc(p.status==="connected"?"Account quota connected":p.status==="needs_setup"?"Setup needed":p.status==="not_configured"?"CLI not connected":p.status==="error"?"Check unavailable":"Manual / variable")+'</span></div><p>'+esc(detail)+'</p></article>';
 }).join("");
 $("gpu-capacity-checked").textContent=data?.checked_at?"Account quota checked "+new Date(data.checked_at).toLocaleString():"Live account quota is unavailable on this hosted preview.";
 $("gpu-capacity-note").textContent=data?.execution?.reason||"Start the local companion to check an account quota.";
}
async function refreshGpuCapacity(){
 try{renderGpuCapacity(await api("/api/gpu-capacity?refresh=1"))}
 catch(e){$("gpu-capacity-checked").textContent="Live quota checks need the local Windows companion. Hosted preview cannot read your provider account.";if(!gpuCapacityData)renderGpuCapacity({providers:[
  {id:"kaggle",name:"Kaggle Notebooks",status:"manual",message:"Published GPU quota can be up to 30 hours per week, but actual balance and queue are variable."},
  {id:"huggingface",name:"Hugging Face ZeroGPU",status:"manual",message:"Free account offers up to 5 GPU minutes per rolling 24 hours; account balance needs the official CLI."},
  {id:"colab",name:"Google Colab",status:"manual",message:"Free GPU allowance and availability vary; there is no guaranteed daily amount."}
 ],execution:{reason:"This version does not automatically submit GPU workloads."}})}
}
function currentPlanTask(){return selectedProject?.tasks?.find(task=>task.id===$("plan-task").value)}
function updatePlanCloudOption(){
 const option=[...$("plan-fallback").options].find(item=>item.value==="github-actions");
 const task=currentPlanTask();const available=!!(cloudInfo?.available&&task?.cloud_supported);
 option.disabled=!available;
 $("plan-cloud-consent-wrap").classList.toggle("hidden",$("plan-fallback").value!=="github-actions");
 const cloudConsent=$("plan-cloud-approval-text");if(cloudConsent)cloudConsent.textContent="If local limits are exceeded, I approve this task on "+(cloudInfo?.repo||"the eligible public repository")+" branch "+(cloudInfo?.branch||"the selected branch")+" through the checked GitHub Actions workflow. Only already-pushed code is used; no uncommitted laptop files are uploaded.";
 $("day-plan-form").disabled=!agentOnline||!selectedProject?.selected;
 checkPlanApprovalScope();
 const activeTask=currentPlanTask(),cmd=activeTask?.command||"the selected supported command";$("plan-auto-approval-text").textContent="I approve “"+(activeTask?.label||"the selected task")+"” ("+cmd+") in "+(selectedProject?.path||"the selected project")+" on the chosen days and times without asking me each time. It may change writable project files.";
 renderWeeklyPlan();
}
function populatePlanTasks(tasks){
 const select=$("plan-task"),previous=select.value,saved=dayPlanData?.plan?.task;
 select.innerHTML=tasks?.length?tasks.map(task=>'<option value="'+esc(task.id)+'">'+esc(task.label)+" — "+esc(task.command)+'</option>').join(""):'<option value="">No supported task found</option>';
 const wanted=[previous,saved].find(value=>tasks?.some(task=>task.id===value));
 if(wanted)select.value=wanted;
 $("day-plan-project").textContent=selectedProject?.selected?"Plan project: "+selectedProject.path:"Project: choose a folder first.";
 const activeTask=tasks?.find(task=>task.id===select.value);$("plan-command").textContent=activeTask?"Command to run: "+activeTask.command:"Command: choose a supported task.";
 updatePlanCloudOption()
}
function renderProject(data){
 const priorPath=selectedProject?.path||"";selectedProject=data;if(priorPath&&priorPath!==data.path)invalidatePlanApprovals();
 if(!data.selected){$("project-summary").textContent=data.message||"Choose a folder to see supported tasks.";$("task-actions").replaceChildren();populatePlanTasks([]);renderRouteAdvice();return}
 const repo=data.repo?.repo?data.repo.repo+" · "+(data.repo.branch||"current branch"):"Local folder · no GitHub origin";
 $("project-summary").innerHTML="<strong>"+esc(data.path)+"</strong><span>"+esc(repo)+"</span>";
 populatePlanTasks(data.tasks||[]);
 const actions=$("task-actions");actions.replaceChildren();
 if(!data.tasks?.length){actions.innerHTML='<div class="no-tasks">No supported task was detected. Node projects need a build/test script. Python tests need pyproject.toml, a tests folder, and pytest. Go projects need go.mod, go.sum, and Go installed.</div>';renderRouteAdvice();return}
 data.tasks.forEach(task=>{
  const wrap=document.createElement("div");wrap.className="task-row";
  const details=document.createElement("div");details.innerHTML="<strong>"+esc(task.label)+"</strong><small>"+esc(task.command)+" · "+esc(task.explanation)+"</small>";
  const suggestedMode=recommendedMode();
  const suggested=document.createElement("button");suggested.className="button primary";suggested.textContent=task.saved_approval_modes?.[suggestedMode]?"Run saved task":"Review suggested run";suggested.onclick=()=>openJobReview(suggestedMode,task);wrap.append(details,suggested);
  const local=document.createElement("button");local.className="button secondary";local.textContent=task.saved_approval_modes?.local?"Run saved locally":"Review local";local.onclick=()=>openJobReview("local",task);wrap.append(local);
  if(data.repo?.repo&&cloudInfo?.available&&task.cloud_supported){const cloud=document.createElement("button");cloud.className="button secondary";cloud.textContent=task.saved_approval_modes?.["github-actions"]?"Run saved cloud task":"Review cloud";cloud.onclick=()=>openJobReview("github-actions",task);wrap.append(cloud)}
  if(Object.values(task.saved_approval_modes||{}).some(Boolean)){const forget=document.createElement("button");forget.className="button secondary";forget.textContent="Forget saved approval";forget.onclick=()=>forgetTaskApproval(task.id);wrap.append(forget)}
  else if(data.repo?.repo&&cloudInfo?.available&&!task.cloud_supported){const note=document.createElement("small");note.className="cloud-task-note";note.textContent=task.cloud_note||"This task is local-only in the current cloud workflow.";wrap.append(note)}
  actions.append(wrap)
 });
 renderRouteAdvice()
}
async function refreshProject(){try{renderProject(await api("/api/project"))}catch(e){}}
async function refreshCloud(){
 try{cloudInfo=await api("/api/github");$("cloud-status").textContent=cloudInfo.available?cloudInfo.message+" Cloud runs use the checked CloudPilot workflow.":cloudInfo.message||"Cloud dispatch is unavailable.";if(selectedProject)renderProject(selectedProject);updatePlanCloudOption()}
 catch(e){cloudInfo={available:false,message:e.message};$("cloud-status").textContent=e.message;renderRouteAdvice();updatePlanCloudOption()}
}
function currentPlanApprovalScope(){
 const project=selectedProject?.path||"",task=$("plan-task").value||"",fallback=$("plan-fallback").value;
 const provider=fallback==="github-actions"?"github-actions":"local";
 return [project,task,provider,provider==="github-actions"?(cloudInfo?.repo||""):"",provider==="github-actions"?(cloudInfo?.branch||""):""];
}
function sameApprovalScope(a,b){return Array.isArray(a)&&Array.isArray(b)&&JSON.stringify(a)===JSON.stringify(b)}
function invalidatePlanApprovals(){
 planApprovalScope=null;planCloudApprovalScope=null;
 $("plan-auto-approve").checked=false;$("plan-cloud-approve").checked=false;
}
function checkPlanApprovalScope(){
 const scope=currentPlanApprovalScope();
 if($("plan-auto-approve").checked&&!sameApprovalScope(planApprovalScope,scope))invalidatePlanApprovals();
 if($("plan-cloud-approve").checked&&!sameApprovalScope(planCloudApprovalScope,scope)){$("plan-cloud-approve").checked=false;planCloudApprovalScope=null}
}
function renderPlanStatus(data){
 const runtime=data?.runtime||{},plan=data?.plan||{};
 $("day-plan-state").textContent=plan.enabled?"Plan on":"Plan off";
 $("day-plan-state").classList.toggle("is-on",!!plan.enabled);
 const next=runtime.next_run?" Next planned start: "+new Date(runtime.next_run).toLocaleString()+".":"";
 const differentProject=plan.project_path&&selectedProject?.selected&&plan.project_path!==selectedProject.path?" Saved plan project: "+plan.project_path+". Saving now will replace it with the selected project and require fresh approval.":"";
 $("day-plan-status").textContent=(runtime.message||"No plan saved.")+next+differentProject;
 $("day-plan-form").disabled=!agentOnline||!selectedProject?.selected;
 renderWeeklyPlan()
}
function renderWeeklyPlan(){
 const box=$("plan-week-view");if(!box)return;
 const days=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
 const selectedDays=[...document.querySelectorAll(".plan-day:checked")].map(x=>Number(x.value));
 const task=currentPlanTask(),enabled=$("plan-enabled").checked,windowText=$("plan-start").value+"–"+$("plan-end").value;
 const fallback=$("plan-fallback").value,location=fallback==="github-actions"?"Laptop first · approved GitHub Actions CPU fallback":fallback==="skip"?"This laptop · skip when limits are not met":"This laptop · wait while the window is open";
 const checks="CPU below "+$("plan-max-cpu").value+"% · at least "+$("plan-min-ram").value+" GB RAM and "+$("plan-min-disk").value+" GB disk"+($("plan-require-ac").checked?" · plugged in":"");
 const estimate=$("plan-estimated-minutes").value||"30",priority=$("plan-priority").value;
 box.innerHTML=days.map((day,index)=>{
  const active=selectedDays.includes(index),state=!enabled?"Plan off":active?"Scheduled":"Off";
  return '<article class="plan-week-card'+(active&&enabled?' is-scheduled':'')+'"><div class="plan-week-day"><strong>'+day+'</strong><span>'+state+'</span></div><div class="plan-week-detail"><strong>'+esc(active?(task?.label||"Choose a supported task"):"No job planned")+'</strong><small>'+esc(active?windowText+" local time · "+location:"No automatic run")+'</small></div>'+(active?'<div class="plan-week-limits"><small>'+esc(checks)+'</small><small>Estimate '+esc(estimate)+' min · '+esc(priority)+' priority</small></div>':"")+'</article>'
 }).join("");
}
function loadPlanForm(plan){
 if(!plan)return;
 $("plan-enabled").checked=!!plan.enabled;
 $("plan-task").value=plan.task||$("plan-task").value;
 $("plan-start").value=plan.start_time||"18:00";$("plan-end").value=plan.end_time||"22:00";
 $("plan-max-cpu").value=plan.max_cpu_pct??75;$("plan-min-ram").value=plan.min_ram_gb??1.5;
 $("plan-min-disk").value=plan.min_disk_gb??1;$("plan-estimated-minutes").value=plan.estimated_minutes??30;
 $("plan-priority").value=plan.priority||"normal";$("plan-require-ac").checked=plan.require_ac!==false;
 $("plan-fallback").value=plan.fallback||"wait";
 document.querySelectorAll(".plan-day").forEach(input=>{input.checked=(plan.days||[0,1,2,3,4,5,6]).includes(Number(input.value))});
 updatePlanCloudOption();
 const scope=currentPlanApprovalScope();
 planApprovalScope=plan.approval_scope||null;planCloudApprovalScope=plan.cloud_approval_scope||null;
 $("plan-auto-approve").checked=!!plan.auto_approved&&sameApprovalScope(planApprovalScope,scope);
 $("plan-cloud-approve").checked=!!plan.cloud_approved&&sameApprovalScope(planCloudApprovalScope,scope);
 renderWeeklyPlan()
}
async function refreshDayPlan(applyForm=false){
 try{
  dayPlanData=await api("/api/day-plan");
  if(applyForm&&!planFormLoaded){loadPlanForm(dayPlanData.plan);planFormLoaded=true}
  renderPlanStatus(dayPlanData)
 }catch(e){$("day-plan-status").textContent=agentOnline?"Could not read the saved day plan: "+e.message:"Start the local companion to create or run a day plan.";renderWeeklyPlan()}
}
async function saveDayPlan(){
 const days=[...document.querySelectorAll(".plan-day:checked")].map(input=>Number(input.value));
 checkPlanApprovalScope();
 const payload={enabled:$("plan-enabled").checked,approved:$("plan-auto-approve").checked,approval_scope:$("plan-auto-approve").checked?planApprovalScope:null,cloud_approved:$("plan-cloud-approve").checked,cloud_approval_scope:$("plan-cloud-approve").checked?planCloudApprovalScope:null,task:$("plan-task").value,days,start_time:$("plan-start").value,end_time:$("plan-end").value,max_cpu_pct:Number($("plan-max-cpu").value),min_ram_gb:Number($("plan-min-ram").value),min_disk_gb:Number($("plan-min-disk").value),estimated_minutes:Number($("plan-estimated-minutes").value),priority:$("plan-priority").value,require_ac:$("plan-require-ac").checked,fallback:$("plan-fallback").value};
 const button=$("save-day-plan");button.disabled=true;button.textContent="Saving…";
 try{dayPlanData=await api("/api/day-plan",{method:"POST",body:JSON.stringify(payload)});planFormLoaded=false;loadPlanForm(dayPlanData.plan);planFormLoaded=true;renderPlanStatus(dayPlanData)}
 catch(e){$("day-plan-status").textContent=e.message}
 finally{button.disabled=!agentOnline||!selectedProject?.selected;button.textContent="Save plan"}
}
async function refreshJobs(){try{const data=await api("/api/jobs");serverJobs=data.jobs||[];renderActivity();serverJobs.filter(j=>j.mode==="github-actions"&&["queued","in_progress","requested"].includes(j.status)).forEach(job=>api("/api/github/runs/"+job.id).then(()=>api("/api/jobs")).then(data=>{serverJobs=data.jobs||[];renderActivity()}).catch(()=>{}))}catch(e){}}
async function connectAgent(){
 try{
  const status=await api("/api/status");paintAgentStatus(true,"Local companion connected · device checks stay on this laptop.");applyAgentStatus(status);
  await refreshProject();await refreshCloud();await refreshJobs();await refreshDayPlan(true);await refreshGpuCapacity();
  if(!pollTimer)pollTimer=setInterval(async()=>{
   try{applyAgentStatus(await api("/api/status"));await refreshJobs();await refreshDayPlan(false);if(selectedProject?.repo?.repo)await refreshCloud()}
   catch(e){paintAgentStatus(false,"Companion disconnected. Restart start_windows.bat to reconnect.")}
  },5000);if(!gpuCapacityTimer)gpuCapacityTimer=setInterval(()=>{if(agentOnline)refreshGpuCapacity()},300000)
 }catch(e){paintAgentStatus(false,"Start start_windows.bat on Windows, then refresh the local dashboard. Browser-only hints remain available.");await detectBrowserDevice()}
}
async function pickProject(){try{const data=await api("/api/select-project",{method:"POST",body:"{}"});if(data.selected){renderProject(data);await refreshCloud()}}catch(e){$("agent-message").textContent=e.message}}
function placementReason(mode){
 const overloaded=(device.cpuUsage!==null&&device.cpuUsage>=80)||(device.ramAvailable!==null&&device.ramAvailable<1.5);
 if(mode==="local")return overloaded?"You chose the laptop even though the current CPU/RAM estimate is above CloudPilot's suggested threshold.":"You chose the laptop; live load is within the current suggestion, or detailed load is not available.";
 return overloaded?"CloudPilot suggests the eligible GitHub workflow because laptop CPU/RAM looks tight.":"You chose GitHub Actions; the public repository workflow is eligible and each run needs your approval.";
}
function openJobReview(mode,task){
 if(!agentOnline||!selectedProject?.selected||!task?.id){$("agent-message").textContent=location.hostname.endsWith("github.io")?"This GitHub Pages preview is view-only. Download the repository ZIP and start start_windows.bat on Windows to use local jobs.":"Choose a project after the local companion connects.";return}
 if(mode==="github-actions"&&(!cloudInfo?.available||!task.cloud_supported)){$("agent-message").textContent=task.cloud_note||cloudInfo?.message||"This task is not supported by the current cloud workflow.";return}
 const reason=placementReason(mode);
 if(task.saved_approval_modes?.[mode]){startSavedTask(mode,task,reason);return}
 pendingJob={mode,task,reason};
 $("approve-check").checked=false;$("remember-job").checked=false;$("confirm-run").disabled=true;$("confirm-run").textContent="Approve and start";
 $("confirm-kicker").textContent=mode==="local"?"LOCAL DEVICE · REVIEW FIRST":"GITHUB ACTIONS · PUBLIC REPOSITORY";
 $("confirm-title").textContent=mode==="local"?"Run "+task.label+" locally?":"Send "+task.label+" to GitHub Actions?";
 if(mode==="local"){
  $("confirm-description").textContent="Why here: "+reason+" This approved project task may execute project code and create or update generated files. CloudPilot will not automatically retry it.";
  $("confirm-command").textContent=task.command+"\nFolder: "+selectedProject.path+"\nLimits: Runs on this laptop; project scripts may modify project files.";
  $("approval-text").textContent="I reviewed this command and folder and approve this run on my laptop.";
  $("remember-job-text").textContent="Remember approval for this exact project, task, and laptop. Clicking Run will start it without asking again.";
 }else{
  $("confirm-description").textContent="Why here: "+reason+" This sends a dispatch request to GitHub. Only code already pushed to the selected public branch runs; uncommitted local edits are not uploaded.";
  $("confirm-command").textContent="Repository: "+cloudInfo.repo+"\nBranch: "+cloudInfo.branch+"\nWorkflow: .github/workflows/cloudpilot.yml\nTask: "+task.id+"\nRunner: ubuntu-latest · contents: read · 15-minute timeout";
  $("approval-text").textContent="I approve sending this public repository's pushed code to GitHub Actions for this run.";
  $("remember-job-text").textContent="Remember approval for this exact task, public repository, branch, and checked workflow. Clicking Run will start it without asking again.";
 }
 $("confirm-overlay").classList.remove("hidden")
}
function closeReview(){$("confirm-overlay").classList.add("hidden");pendingJob=null}
async function startSavedTask(mode,task,reason){
 $("agent-message").textContent="Starting "+task.label+" with the saved approval for this exact project and destination…";
 try{
  await api("/api/jobs",{method:"POST",body:JSON.stringify({mode,task:task.id,reason,approved:true,saved_approval:true})});
  activity.unshift({title:"Started "+task.label,message:"Used your saved approval for this exact task and destination.",when:new Date().toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})});
  await Promise.all([refreshJobs(),refreshProject()])
 }catch(e){$("agent-message").textContent=e.message;await refreshProject()}
}
async function forgetTaskApproval(task){
 try{
  const data=await api("/api/job-approvals/forget",{method:"POST",body:JSON.stringify({task})});
  renderProject(data);$("agent-message").textContent="Saved approval forgotten. CloudPilot will ask before this task runs again."
 }catch(e){$("agent-message").textContent=e.message}
}
async function confirmJob(){
 if(!pendingJob||!$("approve-check").checked)return;
 const btn=$("confirm-run");btn.disabled=true;btn.textContent="Starting…";
 try{
  await api("/api/jobs",{method:"POST",body:JSON.stringify({mode:pendingJob.mode,task:pendingJob.task.id,reason:pendingJob.reason,approved:true,remember:$("remember-job").checked})});
  closeReview();await Promise.all([refreshJobs(),refreshProject()])
 }catch(e){$("confirm-description").textContent=e.message;btn.disabled=false}
 finally{btn.textContent="Approve and start"}
}
function statusLabel(status){
 return ({waiting:"Waiting in local queue",queued:"Waiting for GitHub runner",requested:"Starting in GitHub Actions",running:"Running on laptop",in_progress:"Running in GitHub Actions",finished:"Finished",success:"Finished",failed:"Failed",failure:"Failed",stopped:"Stopped",cancelled:"Stopped",cancel_requested:"Stop requested",timed_out:"Timed out",action_required:"Needs attention"}[status]||status||"Unknown")
}
function renderActivity(){
 const node=$("activity-list");
 if(!activity.length&&!serverJobs.length){node.innerHTML='<div class="empty-state"><span>◷</span><strong>No jobs yet</strong><small>Review a placement preview or start a supported task.</small></div>';return}
 const openDetails=new Set([...node.querySelectorAll("details[open]")].map(item=>item.dataset.detail));
 const jobs=serverJobs.map(j=>{
  const local=j.mode==="local",location=local?"This laptop":"GitHub Actions · ubuntu-latest";
  const project=j.repository?j.repository+" · "+(j.branch||"branch unavailable"):(j.project_path||"Project unavailable");
  const reason=j.placement_reason||(local?"You chose to run this task on your laptop.":"You approved the public GitHub workflow.");
  const limits=j.job_limits||(local?"Project task may create or update generated files. No automatic retry.":"Public repository only; standard GitHub runner. No local uncommitted files are uploaded.");
  const command=j.command||(local?"Command details were not recorded.":"CloudPilot workflow · "+(j.task||"build/test"));
  const output=String(j.output||"");
  const when=j.created_at?new Date(j.created_at*1000).toLocaleString():"Time unavailable";
  const canStop=(local&&["waiting","running"].includes(j.status))||(!local&&j.run_id&&["queued","in_progress","requested"].includes(j.status));
  return '<article class="job-card"><header class="job-card-head"><div><strong>'+esc(j.task_label||j.task||"Job")+' · '+esc(location)+'</strong><small>'+esc(when)+' · Job '+esc(j.id||"")+'</small></div><span class="job-status status-'+esc(j.status)+'">'+esc(statusLabel(j.status))+'</span>'+(canStop?'<button class="activity-stop" data-stop="'+esc(j.id)+'">Stop</button>':"")+'</header><div class="job-detail-grid"><div><small>Project</small><span>'+esc(project)+'</span></div><div><small>Why this location</small><span>'+esc(reason)+'</span></div><div><small>Limits</small><span>'+esc(limits)+'</span></div></div><details class="job-command" data-detail="command-'+esc(j.id)+'"'+(openDetails.has("command-"+j.id)?" open":"")+'><summary>Command and run details</summary><pre>'+esc(command)+(j.workflow?"\nWorkflow: "+esc(j.workflow):"")+'</pre></details><details class="job-output" data-detail="output-'+esc(j.id)+'"'+(openDetails.has("output-"+j.id)?" open":"")+'><summary>Output · '+output.length+' characters</summary><pre>'+esc(output||"No output yet.")+'</pre></details></article>'
 });
 const previews=activity.map(x=>'<div class="activity-row"><span class="activity-dot"></span><div><strong>'+esc(x.title)+'</strong><small>'+esc(x.message)+'</small></div><span class="activity-time">'+esc(x.when)+'</span></div>');
 node.innerHTML=jobs.join("")+previews.join("");
 node.querySelectorAll("[data-stop]").forEach(button=>button.addEventListener("click",()=>stopJob(button.dataset.stop)))
}
async function stopJob(id){try{await api("/api/jobs/"+id+"/stop",{method:"POST",body:"{}"});await refreshJobs()}catch(e){$("agent-message").textContent=e.message}}
function renderActivity(){const node=$("activity-list");if(!activity.length&&!serverJobs.length){node.innerHTML='<div class="empty-state"><span>◷</span><strong>No jobs yet</strong><small>Review a placement preview or start a supported task.</small></div>';return}const rows=[...serverJobs.map(j=>({id:j.id,title:(j.task||"Job")+" · "+j.mode,message:(j.command?j.command+" · ":"")+j.status+(j.output?" · "+j.output.slice(-180):""),time:new Date((j.created_at||0)*1000).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}),status:j.status,run_url:j.run_url,canStop:(j.mode==="local"&&["waiting","running"].includes(j.status))||(j.mode==="github-actions"&&j.run_id&&["queued","in_progress","requested"].includes(j.status))})),...activity.map(x=>({title:x.title,message:x.message,time:x.when,status:"preview"}))];node.innerHTML=rows.map(x=>'<div class="activity-row"><span class="activity-dot status-'+esc(x.status)+'"></span><div><strong>'+esc(x.title)+'</strong><small>'+esc(x.message)+'</small></div>'+(x.run_url?'<a class="activity-time" target="_blank" rel="noopener noreferrer" href="'+esc(x.run_url)+'">Open run ↗</a>':'<span class="activity-time">'+esc(x.time)+'</span>')+(x.canStop?'<button class="activity-stop" data-stop="'+esc(x.id)+'">Stop</button>':"")+'</div>').join("");node.querySelectorAll("[data-stop]").forEach(button=>button.addEventListener("click",()=>stopJob(button.dataset.stop)))}
function preview(){const key=$("workload-select").value;let title="",message="",meta="";if(key==="game"){title="Keep this game local.";message="This app has no supported free cloud gaming provider. Notebook GPU sessions do not promise low latency, streaming input, or always-on access.";meta="No cloud job will be launched."}else if(key==="build"){const local=device.cores&&device.cores>=4;title=local?"Likely local":"Local check is inconclusive";message=local?"Your browser reports "+device.cores+" logical threads, so a typical build/test may fit locally.":"Browser information is too limited to estimate this build; start the companion for live load and memory details.";meta="The companion supports only detected build/test tasks. Cloud Actions is an option for eligible public repositories."}else{title=device.gpu?"Try local first":"No GPU exposed to this browser";message=device.gpu?"WebGPU is available, but this does not show full VRAM or prove the specific AI workload fits.":"This browser did not expose WebGPU. The Windows companion can detect adapter names; live NVIDIA memory and load need nvidia-smi.";meta="Kaggle and Colab remain manual notebook options; no automatic notebook upload or launch occurs."}const box=$("placement-result");box.innerHTML="<strong>"+esc(title)+"</strong><div>"+esc(message)+"</div><div class='result-meta'>"+esc(meta)+"</div>";box.classList.remove("hidden");activity.unshift({title:title,message:message,when:new Date().toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})});renderActivity()}
$("provider-search").addEventListener("input",e=>{providerQuery=e.target.value;renderProviders()});
$("refresh-hardware").addEventListener("click",()=>{if(agentOnline)api("/api/status").then(applyAgentStatus).catch(detectBrowserDevice);else detectBrowserDevice()});
$("check-placement").addEventListener("click",preview);
$("clear-activity").textContent="Clear previews";$("clear-activity").addEventListener("click",()=>{activity=[];renderActivity()});
$("save-day-plan").addEventListener("click",saveDayPlan);
$("refresh-gpu-capacity").addEventListener("click",refreshGpuCapacity);
$("plan-fallback").addEventListener("change",()=>{invalidatePlanApprovals();updatePlanCloudOption()});
$("plan-task").addEventListener("change",()=>{invalidatePlanApprovals();updatePlanCloudOption()});
$("plan-auto-approve").addEventListener("change",()=>{planApprovalScope=$("plan-auto-approve").checked?currentPlanApprovalScope():null});
$("plan-cloud-approve").addEventListener("change",()=>{planCloudApprovalScope=$("plan-cloud-approve").checked?currentPlanApprovalScope():null});
["plan-start","plan-end","plan-max-cpu","plan-min-ram","plan-min-disk","plan-estimated-minutes","plan-priority","plan-require-ac","plan-enabled"].forEach(id=>$(id).addEventListener("input",renderWeeklyPlan));
document.querySelectorAll(".plan-day").forEach(input=>input.addEventListener("change",renderWeeklyPlan));
$("select-project").addEventListener("click",pickProject);
$("approve-check").addEventListener("change",()=>{$("confirm-run").disabled=!$("approve-check").checked});
$("confirm-run").addEventListener("click",confirmJob);
$("close-confirm").addEventListener("click",closeReview);
$("cancel-confirm").addEventListener("click",closeReview);
$("confirm-overlay").addEventListener("click",e=>{if(e.target.id==="confirm-overlay")closeReview()});
document.querySelectorAll(".filter").forEach(button=>button.addEventListener("click",()=>{document.querySelectorAll(".filter").forEach(item=>item.classList.remove("active"));button.classList.add("active");renderProviders(button.dataset.filter)}));
renderWeeklyPlan();updateCounts();renderProviders();$("confirm-overlay").classList.add("hidden");$("approve-check").checked=false;$("confirm-run").disabled=true;detectBrowserDevice();connectAgent();
