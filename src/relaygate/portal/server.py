"""RelayGate Package Assurance Portal — stdlib-only single-file HTTP server.

No extra dependencies (uses http.server + json). The dashboard is a
single-page application embedded as an HTML string so the portal starts
instantly from an offline installation.

Usage (via CLI)::

    relaygate portal --port 8443

Or programmatically::

    server = PortalServer(workspace, port=8443)
    server.serve_forever()
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import urlparse

from relaygate.application.memory_service import InsightsService, MemoryService, SOPService
from relaygate.infrastructure.workspace import ProjectWorkspace

# ---------------------------------------------------------------------------
# Embedded single-page dashboard
# ---------------------------------------------------------------------------

_DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>RelayGate | Package Assurance</title>
<style>
:root{--ink:#172522;--muted:#71807b;--line:#e5ebe7;--paper:#f7f9f7;--white:#fff;--green:#176b53;--green-soft:#e7f3ed;--amber:#94631a;--amber-soft:#fbf2df;--red:#a83e3e;--red-soft:#faeaea;--blue:#426c88;--shadow:0 8px 24px rgba(27,54,43,.05)}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:14px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}button{font:inherit;cursor:pointer}.app{min-height:100vh;display:grid;grid-template-columns:248px minmax(0,1fr)}
aside{background:#fff;border-right:1px solid var(--line);padding:24px 16px;display:flex;flex-direction:column;gap:28px}.brand{display:flex;align-items:center;gap:11px;padding:0 10px}.brand-mark{width:34px;height:34px;border-radius:10px;background:var(--green);color:#fff;display:grid;place-items:center;font-weight:800;font-size:17px}.brand-name{font-weight:750;letter-spacing:.02em;font-size:17px}.brand-sub{font-size:10px;color:var(--muted);letter-spacing:.13em;text-transform:uppercase}.workspace{margin:0 8px;padding:12px;border:1px solid var(--line);border-radius:12px}.workspace small{display:block;color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.1em}.workspace strong{display:block;margin-top:4px;font-size:13px}.nav-label{padding:0 12px;color:#9aa6a0;font-size:10px;font-weight:700;letter-spacing:.13em;text-transform:uppercase;margin-bottom:7px}.nav{display:grid;gap:4px}.nav button{border:0;background:transparent;text-align:left;color:#60716a;padding:10px 12px;border-radius:9px;display:flex;align-items:center;gap:11px}.nav button:hover,.nav button.active{background:var(--green-soft);color:var(--green)}.nav .ico{width:19px;text-align:center;font-size:16px}.aside-foot{margin-top:auto;padding:14px 12px;color:var(--muted);font-size:11px;border-top:1px solid var(--line)}main{min-width:0}.topbar{height:72px;background:rgba(255,255,255,.88);border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 34px;position:sticky;top:0;z-index:5;backdrop-filter:blur(10px)}.crumb{color:var(--muted);font-size:12px}.top-actions{display:flex;align-items:center;gap:12px}.avatar{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;background:#e7eee9;color:var(--green);font-weight:700}.btn{border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:8px;padding:8px 12px;font-weight:600}.btn:hover{border-color:#b9cec2}.btn.primary{background:var(--green);color:#fff;border-color:var(--green)}.btn.primary:hover{background:#105640}.content{padding:30px 34px 56px;max-width:1500px;margin:auto}.view{display:none}.view.active{display:block}.page-head{display:flex;justify-content:space-between;align-items:flex-start;gap:18px;margin-bottom:24px}.eyebrow{color:var(--green);font-size:10px;text-transform:uppercase;letter-spacing:.14em;font-weight:800}.page-head h1{font-size:27px;letter-spacing:-.035em;margin:5px 0 4px}.sub{color:var(--muted);margin:0}.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-bottom:22px}.metric,.panel{background:var(--white);border:1px solid var(--line);border-radius:13px;box-shadow:var(--shadow)}.metric{padding:17px 18px}.metric-top{display:flex;justify-content:space-between;color:var(--muted);font-size:12px}.metric-value{font-size:29px;letter-spacing:-.04em;font-weight:750;margin-top:9px}.metric-note{font-size:11px;color:var(--muted);margin-top:2px}.panel{padding:19px;margin-bottom:18px}.panel-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:15px}.panel h2{font-size:15px;margin:0;letter-spacing:-.01em}.panel-desc{color:var(--muted);font-size:12px;margin-top:3px}.grid-two{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(280px,.8fr);gap:18px}.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap}th{text-align:left;color:#87948e;font-size:10px;text-transform:uppercase;letter-spacing:.09em;font-weight:750;padding:10px 12px;border-bottom:1px solid var(--line)}td{padding:13px 12px;border-bottom:1px solid #eef2ef;vertical-align:middle}tbody tr:last-child td{border-bottom:0}td.primary-cell{font-weight:650}td.secondary{color:var(--muted);font-size:12px}.status{display:inline-flex;align-items:center;gap:6px;padding:4px 9px;border-radius:30px;font-size:10px;font-weight:750;text-transform:uppercase;letter-spacing:.045em}.status.ready,.status.covered,.status.compliant,.status.approved{background:var(--green-soft);color:var(--green)}.status.hold,.status.non_compliant,.status.rejected{background:var(--red-soft);color:var(--red)}.status.review_required,.status.pending_review,.status.unknown,.status.unverified{background:var(--amber-soft);color:var(--amber)}.status.conflicting,.status.unowned{background:#f9e9e3;color:#a34d2d}.link-btn{border:0;background:transparent;color:var(--green);font-weight:700;padding:4px}.link-btn:hover{text-decoration:underline}.empty{padding:28px;text-align:center;color:var(--muted)}.stack{display:grid;gap:10px}.issue{border:1px solid var(--line);border-radius:10px;padding:12px;display:flex;gap:11px;align-items:flex-start}.issue-dot{width:8px;height:8px;border-radius:50%;background:#d19b38;margin-top:6px;flex:none}.issue strong{font-size:12px}.issue p{margin:3px 0 0;color:var(--muted);font-size:11px}.bar{height:7px;background:#edf1ee;border-radius:10px;overflow:hidden}.bar span{display:block;height:100%;background:var(--green);border-radius:10px}.toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.search{border:1px solid var(--line);border-radius:8px;padding:9px 11px;min-width:220px;background:white}.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.detail-card{border:1px solid var(--line);border-radius:10px;padding:14px}.detail-card h3{font-size:12px;margin:0 0 7px}.detail-card p{font-size:12px;color:var(--muted);margin:0}.criterion{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-bottom:1px solid #eef2ef;font-size:12px}.criterion:last-child{border:0}.toast{position:fixed;right:24px;bottom:24px;padding:12px 16px;background:#172522;color:white;border-radius:9px;box-shadow:var(--shadow);display:none;z-index:20}.muted{color:var(--muted)}.small{font-size:11px}.hide{display:none!important}
/* Kaya-inspired control-tower treatment: deep navigation rail, restrained teal accents,
   crisp operational cards and a persistent, accessible theme control. */
:root{--ink:#142b3a;--muted:#657783;--line:#dfe7e9;--paper:#f3f7f8;--white:#fff;--green:#087f80;--green-soft:#e2f4f1;--amber:#98651b;--amber-soft:#fff3dc;--red:#a83e49;--red-soft:#fdebed;--blue:#3d6e8b;--shadow:0 8px 24px rgba(16,42,56,.055);color-scheme:light}
body{transition:background-color .2s ease,color .2s ease}aside{background:#102b3b;color:#edf7f8;border-right:1px solid #254452}aside .brand-sub{color:#9bb6bd}aside .workspace{border-color:#31505d;background:#173747}aside .workspace small{color:#a4bec5}aside .nav-label{color:#8ba8b1}aside .nav button{color:#c2d5da}aside .nav button:hover,aside .nav button.active{background:#1b5960;color:#fff}aside .aside-foot{border-color:#31505d;color:#a4bec5}.brand-mark{background:#12a6a0;color:#062b36}.topbar{background:rgba(255,255,255,.9)}.btn{background:var(--white);color:var(--ink)}.search{background:var(--white);color:var(--ink)}
.theme-control{position:relative;display:flex;align-items:center;gap:3px;padding:3px;border:1px solid var(--line);border-radius:999px;background:var(--white);box-shadow:0 2px 8px rgba(16,42,56,.04)}.theme-control button{width:31px;height:29px;border:0;border-radius:50%;background:transparent;color:var(--muted);display:grid;place-items:center;font-size:15px}.theme-control button[aria-pressed="true"]{background:var(--green-soft);color:var(--green)}.theme-control button:hover{background:var(--green-soft);color:var(--green)}.theme-control button:focus-visible{outline:2px solid var(--green);outline-offset:2px}.theme-control .theme-hint{position:absolute;right:0;top:calc(100% + 9px);padding:6px 9px;border-radius:7px;background:#102b3b;color:#fff;font-size:10px;white-space:nowrap;opacity:0;pointer-events:none;transform:translateY(-3px);transition:opacity .15s ease,transform .15s ease}.theme-control:hover .theme-hint,.theme-control:focus-within .theme-hint{opacity:1;transform:translateY(0)}
:root[data-theme="dark"]{--ink:#e7f0f2;--muted:#9aafb7;--line:#29434f;--paper:#0c1d28;--white:#142b38;--green:#49c3b8;--green-soft:#183f45;--amber:#e8b85f;--amber-soft:#40351f;--red:#f08c94;--red-soft:#43272e;--blue:#8bb9d3;--shadow:0 10px 28px rgba(0,0,0,.18);color-scheme:dark}
:root[data-theme="dark"] body{background:var(--paper);color:var(--ink)}:root[data-theme="dark"] aside{background:#081923;border-color:#203946}:root[data-theme="dark"] .topbar{background:rgba(14,34,46,.94)}:root[data-theme="dark"] .metric,:root[data-theme="dark"] .panel{background:var(--white);border-color:var(--line)}:root[data-theme="dark"] .btn,:root[data-theme="dark"] .search,:root[data-theme="dark"] .theme-control{background:#193543;color:var(--ink);border-color:var(--line)}:root[data-theme="dark"] .theme-control button[aria-pressed="true"]{background:#24545a;color:#9bf0e4}:root[data-theme="dark"] th{color:#91a9b2;border-color:var(--line)}:root[data-theme="dark"] td,:root[data-theme="dark"] .criterion{border-color:#263f4b}:root[data-theme="dark"] .detail-card,:root[data-theme="dark"] .issue{border-color:var(--line);background:#142d3a}:root[data-theme="dark"] .bar{background:#29434f}:root[data-theme="dark"] blockquote{background:#193a43!important;border-left-color:#49c3b8!important}:root[data-theme="dark"] .avatar{background:#20454e;color:#9bf0e4}:root[data-theme="dark"] .toast{background:#e7f0f2;color:#102b3b}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;scroll-behavior:auto!important}}
@media(max-width:1050px){.app{grid-template-columns:210px minmax(0,1fr)}.metrics{grid-template-columns:repeat(2,1fr)}.grid-two{grid-template-columns:1fr}}
@media(max-width:700px){.app{display:block}aside{position:sticky;top:0;z-index:10;padding:10px 12px;display:block;border-right:0;border-bottom:1px solid var(--line)}.brand{padding:3px 4px}.workspace,.nav-label,.aside-foot{display:none}.nav{display:flex;overflow:auto;margin-top:10px}.nav button{white-space:nowrap;padding:8px 10px;font-size:12px}.topbar{height:54px;padding:0 16px}.content{padding:22px 15px}.page-head{display:block}.page-head .btn{margin-top:12px}.metrics{gap:9px}.metric{padding:13px}.metric-value{font-size:24px}.detail-grid{grid-template-columns:1fr}}
</style>
</head>
<body>
<div class="app">
<aside>
  <div class="brand"><div class="brand-mark">R</div><div><div class="brand-name">RelayGate</div><div class="brand-sub">Package assurance</div></div></div>
  <div class="workspace"><small>Current workspace</small><strong id="project-name">Project workspace</strong></div>
  <div><div class="nav-label">Workspace</div><nav class="nav">
    <button class="active" data-view="overview"><span class="ico">▦</span>Overview</button>
    <button data-view="packages"><span class="ico">▣</span>Packages</button>
    <button data-view="evidence"><span class="ico">⌕</span>Evidence review</button>
  </nav></div>
  <div><div class="nav-label">Governance</div><nav class="nav">
    <button data-view="memory"><span class="ico">◈</span>Knowledge review</button>
    <button data-view="sops"><span class="ico">☷</span>SOP checkpoints</button>
  </nav></div>
  <div class="aside-foot">Evidence-led decisions · Human governed<br/>Local workspace</div>
</aside>
<main>
  <div class="topbar"><div class="crumb">Workspace <span class="muted">/</span> <strong id="crumb-title">Overview</strong></div><div class="top-actions"><div class="theme-control" role="group" aria-label="Appearance"><button type="button" id="theme-light" aria-label="Use light theme" aria-pressed="true" title="Light mode">☀</button><button type="button" id="theme-dark" aria-label="Use dark theme" aria-pressed="false" title="Dark mode">☾</button><span class="theme-hint" id="theme-hint">Choose appearance</span></div><button class="btn" id="refresh">↻ Refresh</button><div class="avatar">RG</div></div></div>
  <div class="content">
    <section class="view active" id="view-overview">
      <div class="page-head"><div><div class="eyebrow">Project intelligence</div><h1>Package assurance</h1><p class="sub">A clear view of equipment-package compliance, evidence gaps and decisions requiring attention.</p></div><button class="btn primary" onclick="showView('packages')">View packages →</button></div>
      <div class="metrics" id="metrics"></div>
      <div class="grid-two"><div class="panel"><div class="panel-head"><div><h2>Recent package analyses</h2><div class="panel-desc">Latest decisions across analyzed equipment packages</div></div><button class="link-btn" onclick="showView('packages')">All packages →</button></div><div class="table-wrap"><table><thead><tr><th>Package</th><th>Analysis</th><th>Findings</th><th>Decision</th><th></th></tr></thead><tbody id="recent-runs"></tbody></table></div></div>
      <div class="panel"><div class="panel-head"><div><h2>Attention required</h2><div class="panel-desc">Issues that may block package progression</div></div></div><div class="stack" id="attention"></div></div></div>
    </section>
    <section class="view" id="view-packages">
      <div class="page-head"><div><div class="eyebrow">Equipment register</div><h1>Packages</h1><p class="sub">Track the latest assurance decision and unresolved findings for each package.</p></div></div>
      <div class="panel"><div class="panel-head"><div><h2>Equipment packages</h2><div class="panel-desc">Select a package to inspect its latest analysis.</div></div><input class="search" id="package-search" placeholder="Search packages…"/></div><div class="table-wrap"><table><thead><tr><th>Package</th><th>Reference</th><th>Equipment</th><th>Last analyzed</th><th>Findings</th><th>Decision</th><th></th></tr></thead><tbody id="package-rows"></tbody></table></div></div>
    </section>
    <section class="view" id="view-evidence">
      <div class="page-head"><div><div class="eyebrow">Traceability workspace</div><h1>Evidence review</h1><p class="sub">Inspect findings, source claims and rationale. RelayGate supports decisions; it does not replace engineering approval.</p></div></div>
      <div class="panel"><div class="panel-head"><div><h2>Analysis findings</h2><div class="panel-desc" id="evidence-context">Choose a recent package analysis.</div></div><select class="search" id="run-select" aria-label="Select analysis run"></select></div><div class="table-wrap"><table><thead><tr><th>Interface</th><th>Requirement</th><th>Status</th><th>Confidence</th><th>Evidence</th></tr></thead><tbody id="finding-rows"></tbody></table></div></div>
      <div class="panel" id="finding-detail"><div class="empty">Select an analysis to inspect source evidence.</div></div>
    </section>
    <section class="view" id="view-memory">
      <div class="page-head"><div><div class="eyebrow">Human governance</div><h1>Knowledge review</h1><p class="sub">Approve institutional context before it becomes active. Historical precedent never overrides current contract documents.</p></div></div>
      <div class="panel"><div class="panel-head"><div><h2>Review queue</h2><div class="panel-desc">Pending knowledge cards and their provenance</div></div></div><div class="table-wrap"><table><thead><tr><th>Knowledge card</th><th>Scope</th><th>Category</th><th>Source</th><th>Status</th><th>Actions</th></tr></thead><tbody id="memory-rows"></tbody></table></div></div>
    </section>
    <section class="view" id="view-sops">
      <div class="page-head"><div><div class="eyebrow">Operational standards</div><h1>SOP checkpoints</h1><p class="sub">Mandatory criteria are assessed individually. Missing evidence remains unverified until a reviewer resolves it.</p></div></div>
      <div id="sop-cards" class="stack"></div>
    </section>
  </div>
</main>
</div><div class="toast" id="toast"></div>
<script>
let state={overview:null,runs:[],memories:[],sops:[],selectedRun:null};
const $=id=>document.getElementById(id);
function readTheme(){try{return localStorage.getItem('relaygate-theme')}catch(_){return null}}
let chosenTheme='light';
function setTheme(theme,persist=true){const selected=theme==='dark'?'dark':'light';document.documentElement.dataset.theme=selected;if(persist){chosenTheme=selected;try{localStorage.setItem('relaygate-theme',selected)}catch(_){}}$('theme-light').setAttribute('aria-pressed',String(selected==='light'));$('theme-dark').setAttribute('aria-pressed',String(selected==='dark'));$('theme-hint').textContent=selected==='light'?'Light mode · click moon for dark':'Dark mode · click sun for light'}
const savedTheme=readTheme();chosenTheme=savedTheme==='dark'?'dark':'light';setTheme(chosenTheme,false);
$('theme-light').addEventListener('click',()=>setTheme('light'));$('theme-dark').addEventListener('click',()=>setTheme('dark'));
$('theme-light').addEventListener('mouseenter',()=>setTheme('light',false));$('theme-dark').addEventListener('mouseenter',()=>setTheme('dark',false));
document.querySelector('.theme-control').addEventListener('mouseleave',()=>setTheme(chosenTheme,false));
document.querySelector('.theme-control').addEventListener('focusout',e=>{if(!e.currentTarget.contains(e.relatedTarget))setTheme(chosenTheme,false)});
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const nice=v=>String(v||'unknown').replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
const badge=v=>`<span class="status ${esc(v)}">${esc(nice(v))}</span>`;
function toast(message){const el=$('toast');el.textContent=message;el.style.display='block';setTimeout(()=>el.style.display='none',2800)}
function showView(name){document.querySelectorAll('.view').forEach(v=>v.classList.remove('active'));$('view-'+name).classList.add('active');document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===name));$('crumb-title').textContent=({overview:'Overview',packages:'Packages',evidence:'Evidence review',memory:'Knowledge review',sops:'SOP checkpoints'})[name]||name}
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>showView(b.dataset.view)));
async function get(path){const r=await fetch(path,{headers:{'Accept':'application/json'}});if(!r.ok)throw new Error(`Request failed (${r.status})`);return r.json()}
async function loadAll(){try{const [overview,runs,memories,sops]=await Promise.all([get('/api/overview'),get('/api/runs'),get('/api/memories'),get('/api/sops')]);state={overview,runs,memories,sops,selectedRun:state.selectedRun};render();}catch(e){toast(e.message)}}
function render(){const o=state.overview||{};const t=o.telemetry||{};$('project-name').textContent=o.project_name||'Project workspace';
$('metrics').innerHTML=[['Analysis runs',t.total_runs||0,'Total package evaluations'],['Ready',t.ready_count||0,'No blocking findings'],['Review required',t.review_required_count||0,'Needs human decision'],['On hold',t.hold_count||0,'Critical gaps or conflicts']].map(([l,v,n],i)=>`<div class="metric"><div class="metric-top"><span>${l}</span><span>${['◷','✓','!','⊘'][i]}</span></div><div class="metric-value">${v}</div><div class="metric-note">${n}</div></div>`).join('');
renderRuns();renderPackages();renderAttention();renderMemories();renderSops();renderEvidence()}
function renderRuns(){const rows=state.runs.slice(0,7);$('recent-runs').innerHTML=rows.length?rows.map(r=>`<tr><td class="primary-cell">${esc(r.package?.name||r.package?.external_ref)}</td><td class="secondary">${esc(new Date(r.completed_at||r.started_at).toLocaleString())}</td><td>${r.findings?.length||0}</td><td>${badge(r.decision)}</td><td><button class="link-btn" onclick="openRun('${esc(r.id)}')">Review →</button></td></tr>`).join(''):'<tr><td colspan="5" class="empty">No analysis runs yet. Analyze a package with the RelayGate CLI to see it here.</td></tr>'}
function renderPackages(){const latest=new Map();state.runs.forEach(r=>{const k=r.package?.id||r.package?.external_ref;if(!latest.has(k))latest.set(k,r)});const rows=[...latest.values()];const q=($('package-search')?.value||'').toLowerCase();$('package-rows').innerHTML=rows.filter(r=>(r.package?.name+' '+r.package?.external_ref+' '+r.package?.equipment_type).toLowerCase().includes(q)).map(r=>`<tr><td class="primary-cell">${esc(r.package?.name)}</td><td class="secondary">${esc(r.package?.external_ref)}</td><td class="secondary">${esc(nice(r.package?.equipment_type))}</td><td class="secondary">${esc(new Date(r.completed_at||r.started_at).toLocaleDateString())}</td><td>${r.findings?.length||0}</td><td>${badge(r.decision)}</td><td><button class="link-btn" onclick="openRun('${esc(r.id)}')">Open →</button></td></tr>`).join('')||'<tr><td colspan="7" class="empty">No packages have been analyzed yet.</td></tr>'}
function renderAttention(){const issues=state.runs.flatMap(r=>(r.findings||[]).filter(f=>['unowned','conflicting','unverified','unknown'].includes(f.status)).map(f=>({r,f}))).slice(0,5);$('attention').innerHTML=issues.length?issues.map(({r,f})=>`<div class="issue"><span class="issue-dot"></span><div><strong>${esc(f.obligation?.title||f.obligation?.key)}</strong><p>${esc(r.package?.name)} · ${esc(f.rationale)}</p><div style="margin-top:7px">${badge(f.status)} <button class="link-btn" onclick="openRun('${esc(r.id)}')">Inspect</button></div></div></div>`).join(''):'<div class="empty">No unresolved findings in the latest analyses.</div>'}
function renderMemories(){const rows=state.memories;$('memory-rows').innerHTML=rows.length?rows.map(m=>`<tr><td><div class="primary-cell">${esc(m.title)}</div><div class="secondary">${esc(m.content)}</div></td><td class="secondary">${esc(nice(m.scope))}<br>${esc(m.scope_target)}</td><td class="secondary">${esc(nice(m.category))}</td><td class="secondary">${esc(m.source_attribution)}</td><td>${badge(m.status)}</td><td>${m.status==='pending_review'?`<button class="btn primary" onclick="decide('${esc(m.id)}','approve')">Approve</button> <button class="btn" onclick="decide('${esc(m.id)}','reject')">Reject</button>`:'<span class="muted small">Reviewed</span>'}</td></tr>`).join(''):'<tr><td colspan="6" class="empty">No knowledge cards have been created.</td></tr>'}
function renderSops(){$('sop-cards').innerHTML=state.sops.length?state.sops.map(s=>`<div class="panel"><div class="panel-head"><div><h2>${esc(s.code)} · ${esc(s.title)}</h2><div class="panel-desc">${esc(nice(s.equipment_type))} · Version ${esc(s.version)} · ${s.checkpoints.length} checkpoints</div></div></div>${s.checkpoints.map(c=>`<div class="detail-card" style="margin:10px 0"><div style="display:flex;justify-content:space-between;gap:12px"><strong>${esc(c.id)} · ${esc(c.requirement_summary)}</strong>${badge(c.criticality)}</div><div class="panel-desc" style="margin-top:8px">Mandatory criteria</div>${c.mandatory_criteria.map(x=>`<div class="criterion"><span>${esc(x)}</span><span class="muted">Requires evidence</span></div>`).join('')}</div>`).join('')}</div>`).join(''):'<div class="panel empty">No SOPs configured.</div>'}
function renderEvidence(){const select=$('run-select');select.innerHTML=state.runs.map(r=>`<option value="${esc(r.id)}">${esc(r.package?.name||r.package?.external_ref)} · ${esc(new Date(r.completed_at||r.started_at).toLocaleString())}</option>`).join('');if(state.runs.length){const current=state.runs.find(r=>r.id===state.selectedRun)||state.runs[0];state.selectedRun=current.id;select.value=current.id;showRun(current)}else{$('finding-rows').innerHTML='<tr><td colspan="5" class="empty">No analysis findings available.</td></tr>'}}
function showRun(r){$('evidence-context').textContent=`${r.package?.name} · ${r.package?.external_ref} · ${nice(r.decision)}`;$('finding-rows').innerHTML=(r.findings||[]).map(f=>`<tr><td class="secondary">${esc(nice(f.obligation?.interface_kind))}</td><td class="primary-cell">${esc(f.obligation?.title||f.obligation?.key)}</td><td>${badge(f.status)}</td><td>${Math.round((f.confidence||0)*100)}%</td><td>${f.evidence?.length||0} source claims</td></tr>`).join('')||'<tr><td colspan="5" class="empty">No findings.</td></tr>'; $('finding-detail').innerHTML=`<div class="panel-head"><div><h2>Source evidence register</h2><div class="panel-desc">Evidence excerpts retained by the analysis. Verify the source document before relying on a claim.</div></div></div>${(r.findings||[]).map(f=>`<div class="detail-card" style="margin-bottom:10px"><div style="display:flex;justify-content:space-between;gap:12px"><strong>${esc(f.obligation?.title||f.obligation?.key)}</strong>${badge(f.status)}</div><p style="margin:7px 0;color:var(--muted);font-size:12px">${esc(f.rationale)}</p>${(f.evidence||[]).map(c=>`<blockquote style="margin:8px 0;padding:10px 12px;border-left:3px solid #b7d5c5;background:#f7faf8;border-radius:0 8px 8px 0"><div style="font-size:12px">“${esc(c.quote)}”</div><div class="small muted" style="margin-top:5px">${esc(c.source_span_id)} · ${esc(c.extractor)} · ${Math.round((c.confidence||0)*100)}% extraction confidence</div></blockquote>`).join('')||'<div class="small muted">No source claims retained.</div>'}</div>`).join('')||'<div class="empty">No evidence available.</div>'}`}
function openRun(id){state.selectedRun=id;showView('evidence');const r=state.runs.find(x=>x.id===id);if(r){$('run-select').value=id;showRun(r)}}
$('run-select').addEventListener('change',e=>{state.selectedRun=e.target.value;const r=state.runs.find(x=>x.id===e.target.value);if(r)showRun(r)});
$('package-search').addEventListener('input',renderPackages);$('refresh').addEventListener('click',loadAll);
async function decide(id,action){try{const r=await fetch(`/api/memories/${encodeURIComponent(id)}/${action}`,{method:'POST'});const d=await r.json();if(!r.ok||!d.ok)throw new Error(d.error||'Review failed');toast(`Knowledge card ${action}d`);await loadAll()}catch(e){toast(e.message)}}
loadAll();
</script>
</body></html>
"""


# ---------------------------------------------------------------------------
# Request handler
# ---------------------------------------------------------------------------


class _Handler(BaseHTTPRequestHandler):
    """Minimal HTTP request handler — JSON API + embedded HTML dashboard."""

    workspace: ProjectWorkspace  # injected by PortalServer

    def log_message(self, fmt: str, *args: Any) -> None:  # suppress default logging
        pass

    def _send_json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str) -> None:
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path == "/":
            self._send_html(_DASHBOARD_HTML)

        elif path == "/api/memories":
            cards = MemoryService(self.workspace).list_memories()
            self._send_json([c.model_dump(mode="json") for c in cards])

        elif path == "/api/sops":
            sops = SOPService(self.workspace).list_sops()
            self._send_json([s.model_dump(mode="json") for s in sops])

        elif path == "/api/telemetry":
            summary = InsightsService(self.workspace).get_summary()
            self._send_json(summary.model_dump(mode="json"))

        elif path == "/api/runs":
            self._send_json(list(self.workspace.analysis_run_payloads()))

        elif path == "/api/overview":
            state = self.workspace.load_state()
            summary = InsightsService(self.workspace).get_summary()
            self._send_json({"project_name": state.name, "telemetry": summary.model_dump(mode="json"),
                             "document_count": len(state.documents), "package_count": len(state.packages)})

        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        if origin:
            expected = f"http://{self.headers.get('Host', '')}"
            if origin.rstrip("/") != expected:
                self._send_json({"ok": False, "error": "Cross-origin request rejected."}, 403)
                return
        path = urlparse(self.path).path.rstrip("/")
        # /api/memories/<id>/approve  or  /api/memories/<id>/reject
        parts = path.split("/")
        if len(parts) == 5 and parts[1] == "api" and parts[2] == "memories" and parts[4] in {
            "approve",
            "reject",
        }:
            memory_id, action = parts[3], parts[4]
            try:
                card = MemoryService(self.workspace).review_memory(memory_id, action)
                self._send_json({"ok": True, "status": card.status.value})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
        else:
            self._send_json({"error": "Not found"}, 404)

    def do_OPTIONS(self) -> None:
        # Cross-origin requests are intentionally not enabled. The portal is a
        # loopback-only local application and serves its own same-origin UI.
        self.send_response(405)
        self.send_header("Allow", "GET, POST")
        self.end_headers()


# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------


class PortalServer:
    """Thread-safe HTTP server wrapping the workspace for the review portal."""

    def __init__(self, workspace: ProjectWorkspace, port: int = 8443) -> None:
        self.workspace = workspace
        self.port = port

        # Inject workspace into the handler class (one per server instance).
        # We create a *new* class so parallel tests with different workspaces
        # don't collide.
        handler_cls = type(
            "_BoundHandler",
            (_Handler,),
            {"workspace": workspace},
        )
        self._server = HTTPServer(("127.0.0.1", port), handler_cls)

    def serve_forever(self) -> None:
        """Block the calling thread, serving requests until KeyboardInterrupt."""
        try:
            self._server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self._server.server_close()

    def start_background(self) -> threading.Thread:
        """Start the server in a daemon thread and return it (for tests)."""
        thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        thread.start()
        return thread

    def shutdown(self) -> None:
        self._server.shutdown()
        self._server.server_close()
