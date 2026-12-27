"""The single-page interface served by app.py (same theme as the match reports)."""
from report_html import CSS as THEME


def versions() -> str:
    """analysis (re-analyse when it goes up) · render (pages rebuild by themselves) · pro cache."""
    out = []
    for lab, mod, name in (("analysis", "check_demo", "ANALYSIS_VERSION"), ("render", "report_html", "RENDER_VERSION"),
                           ("pro", "tactics.pro", "VERSION")):
        try:
            out.append(f"{lab} v{getattr(__import__(mod, fromlist=[name]), name)}")
        except Exception:
            pass
    return " · ".join(out)


def page(token: str) -> str:
    return (HTML.replace("__THEME__", THEME).replace("__CSS__", CSS).replace("__JS__", JS)
            .replace("__TOKEN__", token).replace("__VERSIONS__", versions()))


HTML = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#0a1220">
<title>Demo Checker</title><style>__THEME____CSS__</style></head>
<body><div class="viz-root"><div class="stars" aria-hidden="true"></div>
<div class="vers" title="Analysis: a re-analyse is offered when it goes up. Render: report pages rebuild by themselves. Pro: cached pro demos.">__VERSIONS__</div>
<div class="app">
 <aside class="side">
  <div class="brand"><span class="logo">◎</span><div><b>Demo Checker</b><small>CS2 match analysis</small></div></div>
  <nav id="nav">
   <button data-v="home" class="on"><i><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/><path d="M10 20v-6h4v6"/></svg></i>Home</button>
   <button data-v="demos"><i><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M8 4v5"/></svg></i>Demos <span class="badge" id="nb-new" hidden></span></button>
   <button data-v="reports"><i><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/></svg></i>Match reports</button>
   <button data-v="progress"><i><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/></svg></i>Progress</button>
   <button data-v="download"><i><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/></svg></i>Download latest</button>
   <button data-v="settings"><i><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg></i>Settings <span class="badge warn" id="nb-set" hidden>!</span></button>
   <button data-v="tools"><i><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.8-.7-.7-2.8z"/></svg></i>Tools</button>
  </nav>
  <div class="me" id="me"></div>
 </aside>
 <main>
  <div id="toast" role="status"></div>
  <section class="view" id="v-home"></section>
  <section class="view" id="v-demos" hidden></section>
  <section class="view" id="v-reports" hidden></section>
  <section class="view" id="v-progress" hidden></section>
  <section class="view" id="v-download" hidden></section>
  <section class="view" id="v-settings" hidden></section>
  <section class="view" id="v-tools" hidden></section>
 </main>
</div>
<div class="console" id="console" hidden>
 <div class="c-head"><span class="c-dot" id="c-dot"></span><b id="c-title">Console</b><span class="muted" id="c-time"></span>
  <span class="grow"></span>
  <button class="btn ghost sm" id="c-stop">Stop</button><button class="btn ghost sm" id="c-size" title="Expand / shrink">⤢</button>
  <button class="btn ghost sm" id="c-hide" title="Hide">✕</button></div>
 <pre id="c-log"></pre>
 <form class="c-in" id="c-form"><span class="muted">Answer a question from the running task:</span>
  <input id="c-input" autocomplete="off" placeholder="type and press Enter (e.g. a Steam Guard code)">
  <label class="chk"><input type="checkbox" id="c-secret"> hide</label><button class="btn sm">Send</button></form>
</div>
<div class="modal" id="modal" hidden><div class="m-box"><h3 id="m-title"></h3><div id="m-body"></div>
 <div class="m-act"><button class="btn ghost" id="m-cancel">Cancel</button><button class="btn danger" id="m-ok">Continue</button></div></div></div>
</div>
<script>const TOKEN="__TOKEN__";__JS__</script></body></html>"""

CSS = r"""
[hidden]{display:none!important}
body{overflow-x:hidden}
.app{position:relative;display:grid;grid-template-columns:240px minmax(0,1fr);min-height:100vh}
.side{position:sticky;top:0;height:100vh;display:flex;flex-direction:column;gap:18px;padding:22px 14px;
background:linear-gradient(180deg,rgba(10,20,32,.92),rgba(10,20,32,.75));border-right:1px solid var(--border);backdrop-filter:blur(8px)}
.vers{position:fixed;top:8px;right:14px;z-index:5;font-size:11px;color:var(--text-secondary);opacity:.75;pointer-events:auto;user-select:text}
.trash{background:none;border:0;color:var(--text-secondary);cursor:pointer;padding:4px;margin-left:10px;border-radius:6px;display:inline-flex;opacity:.7}
.trash:hover{color:#e5534b;opacity:1;background:rgba(229,83,75,.1)}
.brand{display:flex;gap:10px;align-items:center;padding:0 8px}
.logo{width:38px;height:38px;border-radius:8px;display:grid;place-items:center;font-size:20px;color:#fff;
background:linear-gradient(135deg,#35adbd,#2a6fd6 55%,#7a1c2a)}
.brand b{display:block;color:#fff;font-weight:600} .brand small{color:var(--text-secondary);font-size:11.5px}
#nav{display:flex;flex-direction:column;gap:2px}
#nav button{all:unset;cursor:pointer;display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:6px;color:#b9c9d4;font-size:14px}
#nav button i{font-style:normal;width:20px;display:inline-grid;place-items:center;color:var(--text-secondary)}
#nav button.on i,#nav button:hover i{color:#4fe3f0}
.btn svg{vertical-align:-3px;margin:0 1px 0 -3px;flex:none}
#nav button:hover{background:rgba(255,255,255,.05);color:#fff}
#nav button.on{background:linear-gradient(90deg,rgba(53,173,189,.28),rgba(53,173,189,.06));color:#fff;box-shadow:inset 2px 0 0 var(--accent)}
#nav button.on i{color:var(--accent)}
.badge{margin-left:auto;background:var(--series-1);color:#041014;font-size:11px;font-weight:700;border-radius:999px;padding:1px 7px}
.badge.warn{background:var(--warning)}
.me{margin-top:auto;display:flex;gap:10px;align-items:center;padding:10px;border-radius:8px;background:rgba(255,255,255,.04)}
.me .av{width:42px;height:42px;padding:2px;border-radius:4px} .me .av .initials{font-size:15px}
.me b{display:block;color:#fff;font-size:13.5px} .me small{color:var(--text-secondary);font-size:11.5px}
main{padding:26px 28px 200px;max-width:1500px;width:100%}
.view h1.vt{font-size:24px;font-weight:400;color:#fff;margin:0 0 4px} .vsub{color:var(--text-secondary);margin:0 0 18px}
.btn{font:inherit;font-size:14px;border:0;border-radius:6px;padding:9px 16px;cursor:pointer;color:#fff;
background:linear-gradient(90deg,#1f9fb0,#2a6fd6);display:inline-flex;align-items:center;gap:8px}
.btn{text-decoration:none} .btn:hover{filter:brightness(1.12)} .btn:disabled{opacity:.45;cursor:not-allowed;filter:none}
.btn.ghost{background:rgba(255,255,255,.06);border:1px solid var(--border)} .btn.danger{background:linear-gradient(90deg,#b8323a,#7a1c2a)}
.btn.sm{padding:5px 10px;font-size:12.5px} .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.grow{flex:1}
.hero-mini{display:flex;gap:18px;align-items:center;padding:20px 22px;border-radius:8px;margin-bottom:18px;border:1px solid var(--border);
background:linear-gradient(100deg,rgba(53,173,189,.22),rgba(10,20,32,.65) 45%,rgba(110,26,38,.35))}
.hero-mini .av{width:84px;height:84px} .hero-mini h2{margin:0;font-size:24px;font-weight:400;color:#fff}
.kpis{margin-left:auto;display:flex;gap:26px}
.kpis span{display:flex;flex-direction:column;font-size:11px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.08em;text-align:right}
.kpis b{font-size:26px;color:#fff;font-weight:600;text-transform:none;letter-spacing:0}
.checklist{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.checklist li{display:flex;gap:10px;align-items:center;padding:10px 12px;border-radius:6px;background:var(--panel-2)}
.checklist li.ok{opacity:.65} .checklist .ic{flex:none}
.dayh{position:relative;display:flex;align-items:baseline;gap:12px;margin:30px 0 14px;padding:0 0 8px}
.dayh::after{content:"";position:absolute;left:0;right:0;bottom:0;height:1px;background:linear-gradient(90deg,#4fe3f0,rgba(79,227,240,.25) 60%,transparent);box-shadow:0 0 8px rgba(79,227,240,.6)}
.dayh b{font:600 13px/1 ui-monospace,SFMono-Regular,Consolas,monospace;letter-spacing:.14em;text-transform:uppercase;color:#bff6fb;text-shadow:0 0 8px rgba(79,227,240,.45)}
.dayh span{font:12.5px ui-monospace,SFMono-Regular,Consolas,monospace;letter-spacing:.06em;color:var(--text-secondary)}
.mgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.mcard{display:block;text-decoration:none;color:inherit;border-radius:8px;padding:14px 16px;border:1px solid var(--border);
background:var(--panel);transition:transform .12s,border-color .12s}
.mcard:hover{transform:translateY(-2px);border-color:rgba(87,203,222,.5)}
.mc-top{display:flex;align-items:center;gap:8px} .mc-map{color:#fff;font-size:17px;text-transform:capitalize}
.mc-date{color:var(--text-secondary);font-size:12px;margin-top:2px} .mc-score{margin-left:auto} .mc-score .pill{margin:0;white-space:nowrap}
.mc-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:12px}
.mc-stats span{font-size:11px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.05em}
.mc-stats b{display:block;font-size:18px;color:#fff;font-weight:500;text-transform:none;letter-spacing:0}
.rate{height:4px;border-radius:2px;background:rgba(255,255,255,.07);margin-top:12px;overflow:hidden}
.rate i{display:block;height:100%;border-radius:2px}
.rate i.good{background:var(--good)} .rate i.critical{background:var(--critical)} .rate i.neutral{background:var(--series-1)}
.rate i.gold{background:linear-gradient(90deg,#b8862c,#f2c14e);box-shadow:0 0 8px rgba(242,193,78,.55)}
.tbl-wrap{overflow:auto;max-height:62vh;border-radius:6px}
table.dem td,table.dem th{white-space:nowrap} table.dem td.fn{max-width:340px;overflow:hidden;text-overflow:ellipsis}
table.dem thead th{position:sticky;top:0;background:#0d1828;z-index:1}
.vt-row{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
table.mlist{margin:4px 0 22px;table-layout:fixed} table.mlist th:nth-child(1){width:13%} table.mlist th:nth-child(2){width:15%} table.mlist th:nth-child(3){width:14%} table.mlist th:nth-child(4){width:15%} table.mlist th:nth-child(5),table.mlist th:nth-child(6),table.mlist th:nth-child(7){width:11%} table.mlist tbody tr{cursor:pointer} table.mlist tbody tr:hover td{background:rgba(53,173,189,.08)}
table.mlist td.mp{font-weight:600;color:#fff} table.mlist td.go{color:var(--text-secondary);text-align:right;font-size:12px}
table.mlist td.r-gold{color:var(--gold)} table.mlist td.r-good{color:var(--good)} table.mlist td.r-bad{color:var(--critical)}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:6px;overflow:hidden}
.seg button{all:unset;cursor:pointer;padding:6px 12px;font-size:13px;color:#b9c9d4} .seg button.on{background:rgba(53,173,189,.25);color:#fff}
.field{display:grid;gap:6px;margin-bottom:14px;align-content:start} .field label{font-size:12.5px;color:#c9d6df}
.field input,.field select{font:inherit;font-size:14px;color:#fff;background:rgba(0,0,0,.35);border:1px solid var(--border);border-radius:6px;padding:9px 11px;outline:none}
.field input:focus,.field select:focus{border-color:var(--accent)} .field select option{background:#0f1a2a} .help{font-size:12px;color:var(--text-secondary)} .help a{color:var(--accent)}
.plist{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px;margin-top:10px}
.plist button{all:unset;cursor:pointer;padding:9px 12px;border-radius:6px;background:var(--panel-2);border:1px solid var(--border)}
.plist button:hover{border-color:var(--accent)} .plist small{color:var(--text-secondary);margin-left:6px}
.dirs{list-style:none;padding:0;margin:0 0 10px;display:grid;gap:6px}
.chk{display:flex;align-items:center;gap:8px;cursor:pointer;color:#fff;font-weight:500} .chk input{width:16px;height:16px}
#m-body{max-height:65vh;overflow:auto}
.rr{list-style:none;padding:0;margin:12px 0 4px;display:grid;gap:8px}
.rr li{display:flex;gap:14px;align-items:baseline;background:rgba(255,255,255,.035);border-radius:10px;padding:10px 14px}
.rr b{font-size:22px;min-width:44px;text-align:right;color:#fff} .rr span{display:flex;flex-direction:column} .rr small{color:var(--text-secondary);font-size:12.5px;margin-top:2px}
.upd{margin:6px 0 10px;padding-left:18px;max-height:150px;overflow:auto}
#s-workers{font:inherit;color:#fff;background:rgba(0,0,0,.35);border:1px solid var(--border);border-radius:6px;padding:8px 10px;width:100%}
.sugg{width:100%;border-collapse:collapse;font-size:13px}.sugg th{text-align:left;color:var(--text-secondary);font-weight:500;font-size:11px;text-transform:uppercase;letter-spacing:.04em;padding:6px 8px;border-bottom:1px solid var(--border)}.sugg td{padding:8px;border-bottom:1px solid rgba(255,255,255,.05);vertical-align:middle}
.dirs li{display:flex;gap:8px;align-items:center;padding:7px 10px;border-radius:6px;background:var(--panel-2);font-size:13px;word-break:break-all}
table.mh{width:100%;border-collapse:collapse;font-size:13.5px;margin-bottom:6px} table.mh th{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--text-secondary);font-weight:600;text-align:left;padding:6px 8px;border-bottom:1px solid var(--border)}
table.mh td{padding:7px 8px;border-bottom:1px solid rgba(255,255,255,.04)} table.mh .num{text-align:right;font-variant-numeric:tabular-nums}
.mh-add{margin-top:8px} .mh-add summary{cursor:pointer;color:var(--accent);font-size:13px;padding:4px 0} .mh-add .row{gap:12px;flex-wrap:wrap;margin-top:8px}
.pro-teams{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:12px}
.pro-th{font-size:11px;text-transform:uppercase;letter-spacing:.08em;font-weight:600;margin-bottom:6px} .pro-th small{text-transform:none;letter-spacing:0;color:var(--text-secondary);font-weight:400}
.pro-th.t{color:#e3a14a} .pro-th.ct{color:#6fa3ef}
.pro-p{all:unset;cursor:pointer;display:block;width:100%;box-sizing:border-box;padding:8px 12px;margin-bottom:6px;border-radius:6px;background:var(--panel-2);border:1px solid var(--border);color:#fff;font-size:13px}
.pro-p:hover,.pro-p:focus-visible{border-color:var(--accent);background:rgba(87,203,222,.08)} .sub3{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--text-secondary);font-weight:600;margin:16px 0 8px}
.period{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px} @media(max-width:1000px){.period{grid-template-columns:repeat(2,1fr)}}
.period button{all:unset;cursor:pointer;padding:16px;border-radius:8px;background:var(--panel);border:1px solid var(--border);text-align:center}
.period button:hover{border-color:var(--accent)} .period b{display:block;font-size:20px;color:#fff;font-weight:500} .period span{font-size:12px;color:var(--text-secondary)}
.empty{padding:30px;text-align:center;color:var(--text-secondary)}
#toast{position:fixed;top:16px;right:20px;z-index:60;max-width:420px;padding:10px 14px;border-radius:6px;background:#e6eef4;color:#0a1220;
font-size:13.5px;opacity:0;transform:translateY(-6px);transition:.18s;pointer-events:none} #toast.on{opacity:1;transform:none}
#toast.err{background:#ffd9d9;color:#5a0b0b}
.console{position:fixed;left:240px;right:0;bottom:0;z-index:40;background:rgba(6,11,20,.96);border-top:1px solid var(--border);
backdrop-filter:blur(8px);display:flex;flex-direction:column;height:260px}
.console.big{height:70vh}
.c-head{display:flex;align-items:center;gap:10px;padding:8px 16px;border-bottom:1px solid var(--border)} .c-head b{color:#fff;font-weight:500}
.c-dot{width:9px;height:9px;border-radius:50%;background:var(--neutral)} .c-dot.run{background:var(--series-1);box-shadow:0 0 0 0 rgba(53,173,189,.6);animation:pulse 1.4s infinite}
.c-dot.ok{background:var(--good)} .c-dot.bad{background:var(--critical)}
@keyframes pulse{70%{box-shadow:0 0 0 8px rgba(53,173,189,0)}100%{box-shadow:0 0 0 0 rgba(53,173,189,0)}}
#c-log{flex:1;margin:0;padding:10px 16px;overflow:auto;font:12.5px/1.5 ui-monospace,Consolas,monospace;color:#c9d6df;white-space:pre-wrap}
.c-in{display:flex;gap:8px;align-items:center;padding:8px 16px;border-top:1px solid var(--border);font-size:12.5px}
.c-in input#c-input{flex:1;font:inherit;font-size:13px;color:#fff;background:rgba(0,0,0,.4);border:1px solid var(--border);border-radius:5px;padding:6px 9px}
.chk{display:inline-flex;gap:5px;align-items:center;color:var(--text-secondary)}
.modal{position:fixed;inset:0;z-index:70;background:rgba(0,0,0,.6);display:grid;place-items:center}
.m-box{width:min(560px,92vw);background:#0e1828;border:1px solid var(--border);border-radius:10px;padding:20px 22px}
.m-box h3{margin:0 0 10px;color:#fff;font-weight:500} .m-act{display:flex;justify-content:flex-end;gap:10px;margin-top:18px}
.note{font-size:12.5px;color:var(--text-secondary);margin-top:10px}
.ready{display:flex;align-items:center;gap:14px;padding:14px 18px;margin-bottom:16px;border-radius:8px;border:1px solid rgba(10,172,35,.45);
background:linear-gradient(90deg,rgba(10,172,35,.16),rgba(10,20,32,.6))} .ready b{display:block;color:#fff;font-weight:500} .ready small{color:var(--text-secondary)}
@media(max-width:900px){.app{grid-template-columns:1fr}.side{position:relative;height:auto}.console{left:0}#nav{flex-direction:row;flex-wrap:wrap}.me{display:none}}
"""

JS = r"""
const $=s=>document.querySelector(s), esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let S=null, logNext=0, polling=null, demoFilter='new', lastTask='', progReady=null;
const api=async(path,body)=>{const r=await fetch(path,{method:body?'POST':'GET',headers:{'X-Token':TOKEN,'Content-Type':'application/json'},
  body:body?JSON.stringify(body):undefined});const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||r.statusText);return j;};
function toast(m,err){const t=$('#toast');t.textContent=m;t.className='on'+(err?' err':'');clearTimeout(t._t);t._t=setTimeout(()=>t.className='',3600);}
const pct=v=>v==null?'—':Math.round(v*100)+'%', f2=v=>v==null?'—':(+v).toFixed(2), f0=v=>v==null?'—':Math.round(v);
const clock=s=>{const d=new Date(s);return isNaN(d)?'':d.toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'})};
const when=s=>{if(!s)return'';const d=new Date(s);return isNaN(d)?s:d.toLocaleDateString(undefined,{day:'2-digit',month:'short',year:'numeric'})+' '+d.toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'})};
const rcls=r=>r==null?'neutral':r>=1.15?'good':r<0.85?'critical':'neutral';
function avatar(p){const n=(p.name||S.settings.player||'?');return `<div class="av">${p.avatar?`<img src="${p.avatar}" alt="">`:`<span class="initials">${esc(n.slice(0,2).toUpperCase())}</span>`}</div>`;}
function card(t,body,span=12,sub=''){return `<section class="card s${span}"><header><h2>${esc(t)}</h2>${sub?`<small>${esc(sub)}</small>`:''}</header><div class="cb">${body}</div></section>`;}
function show(v){const was=location.hash.slice(1);document.querySelectorAll('#nav button').forEach(b=>b.classList.toggle('on',b.dataset.v===v));
  document.querySelectorAll('.view').forEach(x=>x.hidden=x.id!=='v-'+v);history.replaceState(null,'','#'+v);
  if(was!==v)window.scrollTo({top:0});}                       // another page starts at its top
document.querySelectorAll('#nav button').forEach(b=>b.onclick=()=>show(b.dataset.v));

async function load(){try{S=await api('/api/state');}catch(e){toast('Could not load: '+e.message,true);return;}render();
  if(S.task.running){openConsole();poll();}}
async function run(body,okMsg){try{await api('/api/run',body);openConsole(true);poll();if(okMsg)toast(okMsg);}catch(e){toast(e.message,true);}}
async function save(body,msg){try{await api('/api/run',body);toast(msg||'Saved');await load();}catch(e){toast(e.message,true);}}

/* ---------------- console ---------------- */
function openConsole(reset){$('#console').hidden=false;if(reset){logNext=0;$('#c-log').textContent='';}}
async function poll(){clearTimeout(polling);try{const t=await api('/api/log?since='+logNext);
  if(t.reset){$('#c-log').textContent='';}const pre=$('#c-log'),atEnd=pre.scrollTop+pre.clientHeight>=pre.scrollHeight-30;
  pre.textContent+=t.text;logNext=t.next;if(atEnd)pre.scrollTop=pre.scrollHeight;
  $('#c-title').textContent=t.label||'Console';$('#c-dot').className='c-dot '+(t.running?'run':t.rc===0?'ok':t.rc==null?'':'bad');
  $('#c-stop').hidden=!t.running;$('#c-form').style.display=t.running?'flex':'none';
  if(t.running){polling=setTimeout(poll,600);lastTask=t.name;}
  else if(lastTask){const n=lastTask;lastTask='';await load();finished(n,t.rc);}
 }catch(e){polling=setTimeout(poll,2000);}}
function finished(name,rc){if(rc!==0){toast('Stopped before finishing: see the console',true);return;}
  if(name==='progress'&&S.progress[0]){progReady=S.progress[0];renderProgress();toast('Progress report ready');show('progress');}
  else if(['analyse','analyse_new','download','rerun_all'].includes(name)){toast('Done: new reports are under Match reports');}
  else if(name==='pro_analyse'){renderProgress();toast('Pro saved: make a progress report to see the Pro tab');}
  else toast('Done');}
$('#c-stop').onclick=()=>api('/api/run',{action:'stop'}).then(()=>toast('Stopping…'));
$('#c-hide').onclick=()=>$('#console').hidden=true; $('#c-size').onclick=()=>$('#console').classList.toggle('big');
$('#c-form').onsubmit=async e=>{e.preventDefault();const i=$('#c-input');try{await api('/api/run',{action:'input',text:i.value,secret:$('#c-secret').checked});i.value='';poll();}catch(x){toast(x.message,true);}};

/* ---------------- modal ---------------- */
function confirmBox(title,html,okText){return new Promise(res=>{$('#m-title').textContent=title;$('#m-body').innerHTML=html;$('#m-ok').textContent=okText||'Continue';
  $('#modal').hidden=false;const done=v=>{$('#modal').hidden=true;res(v);};$('#m-ok').onclick=()=>done(true);$('#m-cancel').onclick=()=>done(false);});}

/* ---------------- views ---------------- */
function render(){
  const p=S.profile||{}, demos=S.demos, nNew=demos.filter(d=>!d.analysed&&!d.failed).length, m=S.matches;
  $('#me').innerHTML=avatar(p)+`<div><b>${esc(p.name||S.settings.player||'No player set')}</b><small>${esc(p.location||(S.settings.player?'':'set it in Settings'))}</small></div>`;
  const nb=$('#nb-new');nb.hidden=!nNew;nb.textContent=nNew;$('#nb-set').hidden=!!S.settings.player;
  renderHome(p,demos,nNew,m);renderDemos();renderReports();renderProgress();renderDownload();renderSettings();renderTools();
}

const IC={"play": "<svg viewBox=\"0 0 24 24\" width=\"16\" height=\"16\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M7 4.5v15l12-7.5z\" fill=\"currentColor\" stroke=\"none\"/></svg>", "download": "<svg viewBox=\"0 0 24 24\" width=\"16\" height=\"16\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 3v12\"/><path d=\"m7 10 5 5 5-5\"/><path d=\"M5 21h14\"/></svg>", "progress": "<svg viewBox=\"0 0 24 24\" width=\"16\" height=\"16\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M3 17l6-6 4 4 8-8\"/><path d=\"M15 7h6v6\"/></svg>", "open": "<svg viewBox=\"0 0 24 24\" width=\"16\" height=\"16\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M14 4h6v6\"/><path d=\"M20 4 10 14\"/><path d=\"M18 14v5a1 1 0 0 0-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5\"/></svg>", "refresh": "<svg viewBox=\"0 0 24 24\" width=\"16\" height=\"16\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M20 11a8 8 0 1 0-2.3 5.7\"/><path d=\"M20 4v7h-7\"/></svg>"};
function matchCard(x,timeOnly){const res=x.won>x.lost?'good':x.lost>x.won?'critical':'neutral';
  const w=x.rating==null?0:Math.max(4,Math.min(100,(x.rating-0.4)/1.4*100));
  return `<a class="mcard" href="${esc(x.url)}" target="_blank" rel="noopener"><div class="mc-top"><span class="mc-map">${esc(x.map.replace('de_',''))}</span>
  <span class="mc-score"><span class="pill ${res}">${x.won??'?'} : ${x.lost??'?'}</span></span></div><div class="mc-date">${esc(timeOnly?clock(x.time):when(x.time))}${x.time_source==='file'?' <span title="No match info file next to the demo: this is when the file was downloaded">≈</span>':x.time_source==='estimated'?' <span title="No match info file next to the demo: date estimated from the match ID">≈</span>':''}</div>
  <div class="mc-stats"><span><b>${f2(x.rating)}</b>rating ${esc(x.rating_kind||'')}</span><span><b>${x.kills??'—'}/${x.deaths??'—'}</b>K/D</span><span><b>${f0(x.adr)}</b>ADR</span></div>
  <div class="rate" title="${esc(x.standout?'Standout match: '+x.standout.slice(0,4).join(' · '):x.rating>=1.3&&(x.won||0)+(x.lost||0)>=13?'Rating '+(x.rating_kind||'')+' of 1.30 or more':'Rating '+(x.rating_kind||''))}"><i class="${x.standout||(x.rating>=1.3&&(x.won||0)+(x.lost||0)>=13)?'gold':rcls(x.rating)}" style="width:${w}%"></i></div></a>`;}

function renderHome(p,demos,nNew,m){
  const last=m[0], avg=m.slice(0,10).filter(x=>x.rating!=null), avgR=avg.length?avg.reduce((a,x)=>a+x.rating,0)/avg.length:null;
  const steps=[[!!S.settings.player,'Choose your player','settings'],[demos.length>0,'Download a match in CS2 (Watch › Your Matches) or set up automatic download','download'],
    [m.length>0,'Analyse your first demo','demos'],[S.config.has_api_key&&!!S.config.bot_user,'Optional: set up automatic download of your latest match','settings']];
  const todo=steps.slice(0,3).filter(s=>!s[0]).length;
  $('#v-home').innerHTML=`<div class="hero-mini">${avatar(p)}<div><h2>${esc(p.name||S.settings.player||'Welcome')}</h2>
   <div class="muted">${esc(p.location||'')}${p.level!=null?' · Steam level '+esc(p.level):''}</div></div>
   <div class="kpis"><span><b>${m.length}</b>match reports</span><span><b>${nNew}</b>new demos</span>
   <span title="Average Rating 3.0≈ over your last ${avg.length} matches"><b>${f2(avgR)}</b>Rating 3.0≈ · last ${avg.length}</span></div></div>
  <div class="grid">
   ${S.update&&S.update.available?card('A new version of Demo Checker is out',`<p class="help" style="margin-top:0">${S.update.behind} new change${S.update.behind==1?'':'s'} on GitHub. Updating keeps your settings, reports and demos.</p>
     <button class="btn" onclick="show('tools')">View update…</button>`,12):''}
   ${S.outdated?card('Newer analysis available',`<p class="help" style="margin-top:0">${S.outdated} report${S.outdated==1?' was':'s were'} made before the analysis last changed and could show more if analysed again. Page and wording changes are applied automatically; only this needs the demos.</p>
     <button class="btn ghost" onclick="show('tools')">Review…</button>`,12):''}
   ${card('Quick actions',`<div class="row">
     <button class="btn" ${nNew&&S.settings.player?'':'disabled'} onclick="run({action:'analyse_new'})">${nNew?`${IC.play}Analyse ${nNew} new demo${nNew==1?'':'s'}`:'No new demos'}</button>
     <button class="btn ghost" onclick="show('download')">${IC.download}Download latest match</button>
     <button class="btn ghost" ${m.length?'':'disabled'} onclick="run({action:'progress',days:7})">${IC.progress}Weekly progress</button>
     ${last?`<a class="btn ghost" href="${esc(last.url)}" target="_blank" rel="noopener">${IC.open}Open latest report</a>`:''}</div>`,todo?8:12)}
   ${todo?card('Getting started',`<ul class="checklist">${steps.map(s=>`<li class="${s[0]?'ok':''}"><span class="ic ${s[0]?'good':''}" style="${s[0]?'background:var(--good)':''}">${s[0]?'✓':''}</span>
     <span class="grow">${esc(s[1])}</span>${s[0]?'':`<button class="btn sm ghost" onclick="show('${s[2]}')">Go</button>`}</li>`).join('')}</ul>`,4):''}
   ${card('Recent matches',m.length?`<div class="mgrid">${m.slice(0,8).map(x=>matchCard(x)).join('')}</div>`:'<div class="empty">No reports yet.</div>',12,m.length?'click a match to open its report':'')}
  </div>`;
}

function renderDemos(){
  const d=S.demos, is=(x,f)=>f==='all'||(f==='new'?!x.analysed&&!x.failed:f==='failed'?!!x.failed:x.analysed);
  const tabs=['new','analysed',...(d.some(x=>x.failed)?['failed']:[]),'all'], rows=d.filter(x=>is(x,demoFilter));
  const body=rows.length?`<div class="tbl-wrap"><table class="dem"><thead><tr><th><input type="checkbox" id="sel-all" aria-label="select all"></th><th>Played</th><th>Status</th>
   <th>Map</th><th class="n">Rating</th><th class="n">Size</th><th>File</th><th></th></tr></thead><tbody>${rows.map(x=>`<tr>
   <td><input type="checkbox" class="sel" value="${esc(x.path)}" ${x.analysed||x.failed?'':'checked'}></td><td>${esc(when(x.played))}${x.time_source==='file'?' <span class="muted" title="No match info file next to this demo: this is when the file was downloaded, not when the match was played">≈</span>':x.time_source==='estimated'?' <span class="muted" title="No match info file next to this demo: date estimated from the match ID">≈</span>':''}</td>
   <td>${x.analysed?'<span class="pill good">Analysed</span>':x.failed?`<span class="pill critical" title="${esc(x.failed)}">Failed</span>`:'<span class="pill warning">New</span>'}</td><td>${esc(x.map||'')}</td>
   <td class="n">${f2(x.rating)}</td><td class="n">${x.size_mb} MB</td><td class="fn" title="${esc(x.path)}">${esc(x.name)}${x.failed?`<br><small class="muted">${esc(x.failed)}</small>`:''}</td>
   <td>${x.report_url?`<a href="${esc(x.report_url)}" target="_blank" rel="noopener">report →</a>`:''}</td></tr>`).join('')}</tbody></table></div>`
   :`<div class="empty">${demoFilter==='new'?'Every demo already has a report. 🎯':'No demos found.'}</div>`;
  $('#v-demos').innerHTML=`<h1 class="vt">Demos</h1><p class="vsub">Every demo found on this PC. New ones have no report yet.</p>
  <div class="grid">${card('Found on this PC',`<div class="row" style="margin-bottom:12px">
    <div class="seg">${tabs.map(f=>`<button class="${demoFilter===f?'on':''}" onclick="demoFilter='${f}';renderDemos()">${f[0].toUpperCase()+f.slice(1)} (${d.filter(x=>is(x,f)).length})</button>`).join('')}</div>
    <span class="grow"></span><button class="btn ghost" onclick="load().then(()=>toast('Refreshed'))">${IC.refresh}Refresh</button>
    <button class="btn ghost" id="sel-go" onclick="analyseSel()">Analyse selected</button>
    <button class="btn" ${d.some(x=>is(x,'new'))?'':'disabled'} onclick="run({action:'analyse_new'})">${IC.play}Analyse all new</button></div>${body}
    <p class="note">Analysing a demo that already has a report replaces that report. <i>Analyse all new</i> skips failed demos: select one to retry. ≈ marks an estimated date (no match info file next to the demo).${S.demo_error?' Error: '+esc(S.demo_error):''}</p>`,12,
    `${S.searched_dirs.length} folder${S.searched_dirs.length==1?'':'s'} searched`)}</div>`;
  const selN=()=>{const n=document.querySelectorAll('.sel:checked').length,b=$('#sel-go');if(b){b.disabled=!n;b.textContent=n?`Analyse selected (${n})`:'Analyse selected';}};
  const sa=$('#sel-all');if(sa)sa.onchange=()=>{document.querySelectorAll('.sel').forEach(c=>c.checked=sa.checked);selN();};
  document.querySelectorAll('.sel').forEach(c=>c.onchange=selN);selN();
}
window.analyseSel=()=>{const f=[...document.querySelectorAll('.sel:checked')].map(c=>c.value);if(!f.length)return toast('Select at least one demo',true);run({action:'analyse',files:f});};

// newest first, one group per day
function renderReports(){const m=[...S.matches].sort((a,b)=>(b.time||'').localeCompare(a.time||''));
  const days=[];for(const x of m){const k=(x.time||'').slice(0,10)||'unknown';const g=days[days.length-1];
    if(g&&g.k===k)g.items.push(x);else days.push({k,items:[x]});}
  const head=g=>{const d=new Date(g.k+'T00:00'), w=g.items.filter(x=>x.won>x.lost).length, l=g.items.filter(x=>x.lost>x.won).length;
    const lab=isNaN(d)?'Unknown date':d.toLocaleDateString(undefined,{weekday:'short',day:'2-digit',month:'short',year:'numeric'});
    const d0=g.items.length-w-l;
    return `<div class="dayh"><b>${esc(lab)}</b><span>${g.items.length} match${g.items.length==1?'':'es'} · ${w}–${d0?d0+'–':''}${l}</span></div>`;};
  const list=repView()==='list';
  const rc=x=>x.rating==null?'':(x.standout||(x.rating>=1.3&&(x.won||0)+(x.lost||0)>=13))?'r-gold':x.rating>=1.15?'r-good':x.rating<0.85?'r-bad':'';
  const row=x=>{const res=x.won>x.lost?'good':x.lost>x.won?'critical':'neutral';
    return `<tr onclick="window.open('${esc(x.url)}','_blank','noopener')" title="${x.standout?esc('Standout match: '+x.standout.slice(0,4).join(' · ')):'Open the report'}">
    <td>${esc(clock(x.time))}</td><td class="mp">${esc((x.map||'?').replace('de_','').replace(/^./,c=>c.toUpperCase()))}</td>
    <td><span class="pill ${res}">${x.won??'?'} : ${x.lost??'?'}</span></td>
    <td class="num b ${rc(x)}">${f2(x.rating)}${x.standout||(x.rating>=1.3&&(x.won||0)+(x.lost||0)>=13)?' ★':''}</td>
    <td class="num">${x.kills??'—'}/${x.deaths??'—'}</td><td class="num">${f0(x.adr)}</td>
    <td class="num">${x.hs==null?'—':Math.round(x.hs*100)+'%'}</td><td class="go">open ↗</td></tr>`;};
  const table=g=>`<table class="mh mlist"><thead><tr><th>Time</th><th>Map</th><th>Score</th><th class="num">Rating ${esc(g.items[0].rating_kind||'')}</th>
    <th class="num">K/D</th><th class="num">ADR</th><th class="num">HS</th><th></th></tr></thead><tbody>${g.items.map(row).join('')}</tbody></table>`;
  $('#v-reports').innerHTML=`<div class="vt-row"><div><h1 class="vt">Match reports</h1><p class="vsub">${m.length} match${m.length==1?'':'es'} analysed, newest first. Each opens in a new tab.</p></div>
  ${m.length?`<div class="seg" role="group" aria-label="View"><button class="${list?'':'on'}" onclick="repView('cards')" aria-pressed="${!list}">Cards</button><button class="${list?'on':''}" onclick="repView('list')" aria-pressed="${list}">List</button></div>`:''}</div>
  ${m.length?days.map(g=>head(g)+(list?table(g):`<div class="mgrid">${g.items.map(x=>matchCard(x,true)).join('')}</div>`)).join(''):'<div class="empty">No reports yet: analyse some demos first.</div>'}`;}
function repView(v){if(v){try{localStorage.setItem('dc-rep-view',v)}catch(e){}renderReports();return v;}
  try{return localStorage.getItem('dc-rep-view')||'cards'}catch(e){return 'cards'}}

function renderProgress(){const pp=S.progress, n=S.matches.length;
  const opts=[[3,'3 days','vs the 3 days before'],[7,'1 week','vs the week before'],[30,'1 month','vs the month before'],['all','All time','every match']];
  $('#v-progress').innerHTML=`<h1 class="vt">Progress</h1><p class="vsub">What improved and what didn't over a period, compared with the same length of time before it.</p>
  ${progReady?`<div class="ready"><span class="ic" style="background:var(--good)">✓</span><div class="grow"><b>Your progress report is ready</b><small>${esc(progReady.name)}</small></div>
   <a class="btn" href="${esc(progReady.url)}" target="_blank" rel="noopener" onclick="progReady=null;setTimeout(renderProgress,50)">Open report ↗</a></div>`:''}
  <div class="grid">${card('New report',`<div class="period">${opts.map(o=>`<button ${n?'':'disabled'} onclick="run(${o[0]==='all'?"{action:'progress',all:true}":`{action:'progress',days:${o[0]}}`})"><b>${o[1]}</b><span>${o[2]}</span></button>`).join('')}</div>
   <div class="row" style="margin-top:14px"><div class="field" style="margin:0"><label>From</label><input type="date" id="p-from"></div>
   <div class="field" style="margin:0"><label>To</label><input type="date" id="p-to"></div><button class="btn ghost" style="align-self:end" onclick="customProg()">Generate</button></div>`,7)}
  ${card('Saved reports',pp.length?`<ul class="dirs">${pp.map((x,i)=>`<li><span class="grow">${i==0?'<span class="pill good">latest</span> ':''}${esc(x.name)}</span><a href="${esc(x.url)}" target="_blank" rel="noopener">open →</a><button class="trash" title="Delete this report" aria-label="Delete this report" onclick="delProg([${i}])"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/></svg></button></li>`).join('')}</ul>
   ${pp.length>1?`<div class="row" style="margin-top:10px"><button class="btn sm ghost" onclick="delProg(S.progress.map((_,i)=>i).slice(1))">Delete all but the latest</button></div>`:''}
   <p class="note">Only the saved pages are deleted: your match reports stay, and you can make a new progress report any time.</p>`:'<div class="empty">No saved reports yet: pick a period on the left.</div>',5)}
  ${proCard()}</div>`;}
function proCard(){const P=S.pro||{demos:[],saved:[]};const mp=m=>(m||'').replace('de_','').replace(/^./,c=>c.toUpperCase());
  const saved=P.saved.length?`<ul class="dirs pro-saved">${P.saved.map(x=>`<li><span class="grow">${P.active===x.file?'<span class="pill good">comparing</span> ':''}<b>${esc(x.name||'?')}</b> <span class="muted">· ${esc(mp(x.map))} · ${esc(x.demo||'')}</span></span>
     ${P.active===x.file?`<button class="btn sm ghost" onclick="proUse('')">Stop comparing</button>`:`<button class="btn sm ghost" data-file="${esc(x.file)}" onclick="proUse(this.dataset.file)" title="Compare new progress reports with this pro">Use</button>`}
     <button class="trash" title="Remove" aria-label="Remove ${esc(x.name||'')}" data-file="${esc(x.file)}" onclick="proDel(this.dataset.file)"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/></svg></button></li>`).join('')}</ul>`:'';
  const pick=P.demos.length?`<div class="row"><div class="field grow" style="margin:0"><label>Pro demo</label><select id="pro-demo" onchange="proPlayers()">
     <option value="">Choose a demo…</option>${P.demos.map(d=>`<option value="${esc(d.name)}">${esc(d.name)}${d.map?' · '+esc(mp(d.map)):''}</option>`).join('')}</select></div></div>
     <div id="pro-players"></div>`
    :`<div class="empty">No demos in <code>proDemo</code> yet.</div>`;
  return card('Compare with a pro',`<p class="help" style="margin-top:0">Put a pro match demo (.dem, e.g. from HLTV, unzipped) in the <code>proDemo</code> folder, pick one of its 10 players, and new progress reports get a <b>Pro</b> tab: your aim, shooting, utility and impact this period next to theirs, on the same map when you've played it.</p>
    ${pick}${saved?`<h3 class="sub3">Saved pros</h3>${saved}`:''}
    <div class="row" style="margin-top:10px"><button class="btn sm ghost" onclick="save({action:'open_folder',which:'pro'},'Opened proDemo')">Open proDemo folder</button>
    <button class="btn sm ghost" onclick="load().then(renderProgress)">Refresh list</button></div>`,12,'one pro player, any period');}
window.proPlayers=async()=>{const d=$('#pro-demo').value,box=$('#pro-players');if(!d){box.innerHTML='';return;}
  box.innerHTML='<p class="help">Reading players…</p>';
  try{const r=await api('/api/players?pro=1&demo='+encodeURIComponent(d));
    const by={T:[],CT:[]};r.players.forEach(p=>(by[p.team]||[]).push(p));
    box.innerHTML=`<div class="pro-teams">${['CT','T'].map(t=>`<div><div class="pro-th ${t.toLowerCase()}">${t==='T'?'Terrorists':'Counter-Terrorists'} <small>at the start</small></div>
      ${by[t].map(p=>`<button class="pro-p" data-demo="${esc(d)}" data-sid="${esc(p.steamid)}" data-name="${esc(p.name)}" onclick="proGo(this.dataset)">${esc(p.name)}</button>`).join('')}</div>`).join('')}</div>
      <p class="note">Analysing one player takes about as long as one of your demos.</p>`;}
  catch(e){box.innerHTML='';toast(e.message,true);}};
window.proGo=d=>run({action:'pro_analyse',demo:d.demo,player:d.sid,name:d.name},`Analysing ${d.name}…`);
window.proUse=async f=>{await save({action:'pro_use',file:f},f?'New progress reports compare with this pro':'Pro comparison off');renderProgress();};
window.proDel=async f=>{if(!confirm('Remove this saved pro? You can analyse them again any time.'))return;await save({action:'pro_delete',file:f},'Removed');renderProgress();};
window.delProg=async idx=>{const files=idx.map(i=>S.progress[i]?.file).filter(Boolean);if(!files.length)return;
  if(!confirm(files.length==1?`Delete the progress report "${S.progress[idx[0]].name}"?`:`Delete ${files.length} older progress reports?`))return;
  try{const r=await api('/api/run',{action:'delete_progress',names:files});toast(r.error||'Deleted');await load();renderProgress();}catch(e){toast(e.message,true);}};
window.customProg=()=>{const f=$('#p-from').value,t=$('#p-to').value;if(!f)return toast('Pick a start date',true);run({action:'progress',from:f,to:t});};

function renderDownload(){const c=S.config, ready=c.has_api_key&&c.steamid64&&c.auth_code&&c.known_code&&c.bot_user;
  $('#v-download').innerHTML=`<h1 class="vt">Download latest match</h1><p class="vsub">Gets your newest Premier/Competitive demo from Valve, saves it in <code>demos</code> and analyses it.</p>
  <div class="grid">${card('Steam match history',ready?`
   <label class="chk" style="margin-bottom:12px"><input type="checkbox" id="d-all"> every new match since the last download (not just the newest)</label>
   ${c.has_login_token||c.has_bot_pass?`<p class="help">Signed in as <b>${esc(c.bot_user)}</b> (saved login).</p>`:`<div class="field"><label>Steam password for ${esc(c.bot_user)} (first login only, not saved)</label><input type="password" id="d-pw" autocomplete="current-password"></div>`}
   ${S.node?'':'<p class="help" style="color:#ffd166">Node.js is required: install the LTS version from <a href="https://nodejs.org/en/download" target="_blank" rel="noopener">nodejs.org</a>, then reopen Demo Checker.</p>'}
   <button class="btn" ${S.node&&S.settings.player?'':'disabled'} onclick="dl()">${IC.download}Download and analyse</button>
   <p class="note">If Steam asks for a Steam Guard code, type it into the console at the bottom and press Enter. Valve keeps demos only for a limited time, so download soon after playing.</p>`
   :`<p>Steam details are missing. Fill them in under <a href="#" onclick="show('settings');return false">Settings › Demo download</a> first.</p>`,7)}
  ${card('How it works',`<ol class="help" style="padding-left:18px;line-height:1.7;margin:0"><li>The Steam Web API gives the share code of each new match.</li>
   <li>CS2's matchmaking servers turn it into a download link; this needs a Steam login (use a secondary account if you can, a main-account login kicks you out of a running game).</li>
   <li>The demo is downloaded to <code>demos</code> and analysed.</li></ol>`,5)}</div>`;}
window.dl=()=>run({action:'download',all:$('#d-all')?.checked,password:$('#d-pw')?.value||''});

function renderSettings(){const s=S.settings,c=S.config, latest=S.demos[0];
  $('#v-settings').innerHTML=`<h1 class="vt">Settings</h1><p class="vsub">Saved in this folder: <code>checker_settings.json</code> and <code>config.json</code> (keep that one private).</p>
  <div class="grid">
  ${card('Your player',`<div class="field"><label>SteamID64 or in-game name</label><input id="s-player" value="${esc(s.player)}" placeholder="7656119…"></div>
    <div class="row"><button class="btn" onclick="save({action:'settings',player:$('#s-player').value},'Player saved')">Save</button>
    <button class="btn ghost" ${latest?'':'disabled'} onclick="detect()">Pick from my latest demo</button></div><div id="s-players"></div>
    <p class="note">Your reports are built for this player. Use your SteamID64 if your name changes often.</p>`,6)}
  ${card('Demo folders',`<p class="help" style="margin-top:0">Your CS2 folders and <code>demos</code> are always searched. Add any other folder with demos:</p>
    <ul class="dirs">${s.demo_dirs.map((d,i)=>`<li><span class="grow">${esc(d)}</span><button class="btn sm ghost" onclick="rmDir(${i})">Remove</button></li>`).join('')||'<li class="muted">No extra folders.</li>'}</ul>
    <div class="row"><input id="s-dir" class="grow" style="font:inherit;color:#fff;background:rgba(0,0,0,.35);border:1px solid var(--border);border-radius:6px;padding:8px 10px" placeholder="D:\\path\\to\\demos">
    <button class="btn ghost" onclick="addDir()">Add</button></div>
    <details><summary>Folders being searched (${S.searched_dirs.length})</summary><ul class="dirs" style="margin-top:8px">${S.searched_dirs.map(d=>`<li>${esc(d)}</li>`).join('')}</ul></details>`,6)}
  ${card('Analysis',`<div class="grid" style="gap:0 18px">
    <div class="field s4"><label>Demos analysed at once</label><select id="s-workers">
      <option value="0" ${!s.workers?'selected':''}>Automatic (${s.auto_workers} on this PC)</option>
      ${[1,2,3,4,6,8].map(n=>`<option value="${n}" ${s.workers==n?'selected':''}>${n}</option>`).join('')}</select>
      <span class="help">More is faster but needs ~2 GB of memory each. Automatic uses half your CPU cores, limited by memory.</span></div>
    <div class="field s4"><label class="chk"><input type="checkbox" id="s-sqa" ${s.squad_analysis!==false?'checked':''} onchange="$('#s-sqr').disabled=!this.checked"> Squad analysis</label>
      <span class="help">Trading, spacing and flash support with the friends you queued with (the Squad tab).</span></div>
    <div class="field s4"><label class="chk"><input type="checkbox" id="s-sqr" ${s.squad_reports!==false?'checked':''} ${s.squad_analysis===false?'disabled':''}> Full reports for squad mates</label>
      <span class="help">A complete match report for each friend: a few seconds and a few MB per match. The side-by-side comparison works without them.</span></div></div>
    <button class="btn" onclick="save({action:'settings',workers:+$('#s-workers').value,squad_analysis:$('#s-sqa').checked,squad_reports:$('#s-sqr').checked},'Analysis settings saved')">Save</button>
    <p class="note">Applies to demos analysed from now on.</p>`,12)}
  ${card('Mouse',`<div class="grid" style="gap:0 18px">
    <div class="field s3"><label>Mouse DPI</label><input id="s-dpi" type="number" min="50" step="50" value="${s.mouse_dpi||''}" placeholder="e.g. 800" oninput="edpi()"></div>
    <div class="field s3"><label>In-game sensitivity</label><input id="s-sens" type="number" min="0.01" step="0.01" value="${s.game_sens||''}" placeholder="e.g. 1.25" oninput="edpi()"></div>
    <div class="field s3"><label>eDPI · cm/360</label><div id="s-edpi" class="help" style="font-size:15px;color:#fff;padding-top:8px">—</div></div>
    <div class="field s3"><label>Effective from</label><input id="s-from" type="datetime-local" value="${nowLocal()}">
      <span class="help">When you changed DPI or sensitivity. Ignored if neither changed.</span></div></div>
    <button class="btn" onclick="save({action:'settings',mouse_dpi:+$('#s-dpi').value||0,game_sens:+$('#s-sens').value||0,mouse_from:$('#s-from').value},'Mouse saved')">Save</button>
    ${mouseHist(s.mouse_history||[])}
    <p class="note">Optional. The Progress report's Coach tab uses it for the sensitivity check (only matches played at your current setting) and to compare the settings you've used.</p>`,12)}
  ${card('Your squad',`<p class="help" style="margin-top:0">Teammates you queue with get the <b>Squad</b> tab and their own match report. Anyone who was on your team in another checked match counts automatically; list friends here to include them from the first match, or exclude someone who just happened to be on your team twice.</p>
    <div class="grid" style="gap:0 18px"><div class="field s6"><label>Always in my squad (names or SteamID64, comma separated)</label><input id="s-squad" value="${esc((s.squad||[]).join(', '))}"></div>
    <div class="field s6"><label>Never in my squad</label><input id="s-nosquad" value="${esc((s.not_squad||[]).join(', '))}"></div></div>
    <button class="btn" onclick="save({action:'settings',squad:$('#s-squad').value.split(','),not_squad:$('#s-nosquad').value.split(',')},'Squad saved')">Save</button>
    <h3 style="margin:18px 0 6px;font-size:15px">Suggested: players often on your team</h3>
    <div id="s-suggest"><p class="muted">Loading…</p></div>
    <p class="note">Takes effect for newly analysed demos. To apply it to matches you already analysed, tick them under Demos and click Analyse selected (or Tools › Analysis › Re-analyse all).</p>`,12)}
  ${card('Demo download (Steam)',`<div class="grid" style="gap:0 18px">
    <div class="field s6"><label>Steam Web API key ${c.has_api_key?'<span class="pill good">saved</span>':''}</label><input id="c-key" type="password" placeholder="${c.has_api_key?'leave empty to keep the saved key':'32 characters'}">
     <span class="help">Get it at <a href="https://steamcommunity.com/dev/apikey" target="_blank" rel="noopener">steamcommunity.com/dev/apikey</a> (any domain name, e.g. localhost).</span></div>
    <div class="field s6"><label>Your SteamID64</label><input id="c-sid" value="${esc(c.steamid64)}" placeholder="7656119…">
     <span class="help">Find it at <a href="https://steamid.io" target="_blank" rel="noopener">steamid.io</a>.</span></div>
    <div class="field s6"><label>Match history authentication code</label><input id="c-auth" value="${esc(c.auth_code)}" placeholder="AAAA-AAAAA-AAAA">
     <span class="help"><a href="https://help.steampowered.com/en/wizard/HelpWithGameIssue/?appid=730&issueid=128" target="_blank" rel="noopener">Create it here</a> under "Access to Your Match History".</span></div>
    <div class="field s6"><label>Share code of your most recent match</label><input id="c-code" value="${esc(c.known_code)}" placeholder="CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx">
     <span class="help">Same page as the authentication code, or CS2 › Watch › Your Matches › copy share code.</span></div>
    <div class="field s6"><label>Steam login name for the lookup</label><input id="c-bot" value="${esc(c.bot_user)}" placeholder="login name, not display name">
     <span class="help">Preferably a secondary account. The password is asked once on the Download page.</span></div></div>
    <button class="btn" onclick="saveCfg()">Save</button>`,12)}
  </div>`;loadSuggest();edpi();}
function nowLocal(){const d=new Date();d.setMinutes(d.getMinutes()-d.getTimezoneOffset());return d.toISOString().slice(0,16);}
function mouseHist(h){const fmt=f=>f?new Date(f).toLocaleString(undefined,{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'}):'First recorded';
  const rows=h.map((x,i)=>`<tr><td>${i===h.length-1?'<span class="pill good">now</span> ':''}${esc(fmt(x.from))}</td><td class="num">${x.sens}</td><td class="num">${x.dpi||'—'}</td>
    <td class="num">${x.dpi?Math.round(x.dpi*x.sens):'—'}</td><td><button class="trash" title="Remove" aria-label="Remove" onclick="mouseDel(${i})"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/></svg></button></td></tr>`).join('');
  return `<h3 class="sub3">Setting history</h3>
    ${h.length?`<table class="mh"><thead><tr><th>Since</th><th class="num">Sensitivity</th><th class="num">DPI</th><th class="num">eDPI</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:'<p class="muted">Nothing saved yet.</p>'}
    <details class="mh-add"><summary>Add an earlier change</summary><div class="row">
      <div class="field" style="margin:0"><label>From</label><input id="mh-from" type="datetime-local"></div>
      <div class="field" style="margin:0"><label>Sensitivity</label><input id="mh-sens" type="number" min="0.01" step="0.01" style="width:110px"></div>
      <div class="field" style="margin:0"><label>DPI</label><input id="mh-dpi" type="number" min="50" step="50" style="width:110px" value="${h.length?h[h.length-1].dpi||'':''}"></div>
      <button class="btn sm" style="align-self:flex-end" onclick="mouseAdd()">Add</button></div>
      <p class="help">For a sensitivity you used before you started saving it here, e.g. 0.45 until 13 Dec. Leave "From" empty for "since the start".</p></details>`;}
window.mouseSave=h=>save({action:'settings',mouse_history:h},'Setting history saved');
window.mouseDel=i=>{const h=[...(S.settings.mouse_history||[])];h.splice(i,1);mouseSave(h);};
window.mouseAdd=()=>{const sens=+$('#mh-sens').value;if(!sens){toast('Enter the sensitivity',true);return;}
  mouseSave([...(S.settings.mouse_history||[]),{from:$('#mh-from').value||null,sens,dpi:+$('#mh-dpi').value||null}]);};
window.edpi=()=>{const d=+$('#s-dpi')?.value, s=+$('#s-sens')?.value, o=$('#s-edpi');if(!o)return;
  o.textContent=d&&s?`${Math.round(d*s)} · ${(360/(0.022*s)/d*2.54).toFixed(1)} cm`:'—';};
window.saveCfg=()=>save({action:'config',steam_api_key:$('#c-key').value,steamid64:$('#c-sid').value,auth_code:$('#c-auth').value,known_code:$('#c-code').value,bot_user:$('#c-bot').value},'Steam details saved');
async function loadSuggest(){const box=$('#s-suggest');if(!box)return;let r;
  try{r=await api('/api/squad_suggest');}catch(e){box.innerHTML=`<p class="muted">${esc(e.message)}</p>`;return;}
  const s=S.settings;
  if(!r.players.length){box.innerHTML=r.matches?'<p class="muted">Nobody has been on your team in 3+ analysed matches yet.</p>'
    :'<p class="muted">Analyse a demo first: your teammates from it will show up here.</p>';return;}
  const few=r.matches<r.min?`<p class="note" style="margin-top:0">Only ${r.matches} match${r.matches==1?'':'es'} analysed so far, so these are all your teammates from ${r.matches==1?'it':'them'}. Add the ones you queued with; from ${r.min} matches on, only regulars are suggested.</p>`:'';
  box.innerHTML=few+`<table class="sugg"><thead><tr><th>Player</th><th>Matches together</th><th>W–L</th><th>Last</th><th></th></tr></thead><tbody>${r.players.map(p=>`<tr>
    <td><b>${esc(p.name)}</b><br><small class="muted">${esc(p.steamid)}</small></td><td>${p.matches}</td><td>${p.wins}–${p.losses}</td>
    <td>${esc((p.last||'').slice(0,10))}</td><td style="text-align:right">${p.in_squad?'<span class="pill good">in squad</span> '+`<button class="btn sm ghost" onclick="sqSet('${p.steamid}','remove')">Remove</button>`
      :p.excluded?'<span class="pill">excluded</span> '+`<button class="btn sm ghost" onclick="sqSet('${p.steamid}','remove')">Undo</button>`
      :`<button class="btn sm" onclick="sqSet('${p.steamid}','add')">+ Add to squad</button> <button class="btn sm ghost" onclick="sqSet('${p.steamid}','never')">Not my squad</button>`}</td></tr>`).join('')}</tbody></table>`;}
window.sqSet=async(sid,how)=>{const s=S.settings;let sq=(s.squad||[]).filter(x=>x!==sid),no=(s.not_squad||[]).filter(x=>x!==sid);
  if(how==='add')sq.push(sid);if(how==='never')no.push(sid);
  await save({action:'settings',squad:sq,not_squad:no},how==='add'?'Added to your squad':how==='never'?'Marked as not your squad':'Removed');};
window.addDir=()=>{const v=$('#s-dir').value.trim();if(!v)return;save({action:'settings',demo_dirs:[...S.settings.demo_dirs,v]},'Folder added');};
window.rmDir=i=>save({action:'settings',demo_dirs:S.settings.demo_dirs.filter((_,j)=>j!==i)},'Folder removed');
window.detect=async()=>{const box=$('#s-players');box.innerHTML='<p class="note">Reading the demo…</p>';
  try{const r=await api('/api/players?demo='+encodeURIComponent(S.demos[0].path));
   box.innerHTML=`<p class="note">Players in ${esc(S.demos[0].name)}: click yourself.</p><div class="plist">${r.players.map(p=>`<button onclick="save({action:'settings',player:'${p.steamid}'},'Player saved: ${esc(p.name).replace(/'/g,'')}')">${esc(p.name)}<small>${p.team}</small></button>`).join('')}</div>`;
  }catch(e){box.innerHTML='';toast(e.message,true);}};

function renderTools(){
  $('#v-tools').innerHTML=`<h1 class="vt">Tools</h1><p class="vsub">Maintenance, backups and moving reports between PCs.</p><div class="grid">
  ${card('Analysis',`<p style="margin-top:0">${S.outdated?`<span class="pill warning">${S.outdated} report${S.outdated==1?'':'s'} outdated</span> made before the analysis last changed`:'<span class="pill good">Up to date</span>'}</p>
    <p class="help">Analyses every demo on this PC again with the current version, replacing their reports. Reports whose demo is gone are kept as they are, so your progress history stays complete.</p>
    <button class="btn danger" onclick="rerun()">Re-analyse all…</button>`,4,'version '+esc(String(S.analysis_version||'')))}
  ${card('Back up or move reports',`<p class="help" style="margin-top:0">Puts every match report (${S.matches.length}) into one zip next to this folder: <code>demo-checker_reports_&lt;date&gt;.zip</code>. Keep it as a backup, or import it on another PC. Demos aren't included, and pages are rebuilt on import.</p>
    <button class="btn" onclick="run({action:'export_reports'})">Export all reports</button>
    <p class="help">Import adds the matches you don't have and updates any analysed with an older version. Your own reports are never removed.</p>
    <input type="file" id="imp-file" accept=".zip" hidden onchange="importReports(this)">
    <button class="btn ghost" onclick="$('#imp-file').click()">Import reports…</button>`,4)}
  ${updateCard()}
  ${card('Data folder',`<p class="help" style="margin-top:0">All reports, caches and data files: <code>results</code>, <code>cache</code> and your settings.</p>
    <button class="btn ghost" onclick="save({action:'open_folder'},'Opened in Explorer')">Open results folder</button>`,4)}</div>`;}
function updateCard(){const u=S.update||{};const ver=u.local?`<code>${esc(u.local.slice(0,7))}</code>`:'unknown';
  const how=u.method==='git'?'git clone (updates with git pull)':'downloaded copy (updates by downloading the latest zip)';
  const st=u.available?`<p><span class="pill warning">Update available</span> ${u.behind} new change${u.behind==1?'':'s'}${u.remote_date?' · latest '+esc(u.remote_date):''}</p>
     <ul class="help upd">${(u.commits||[]).map(c=>`<li>${esc(c)}</li>`).join('')}</ul>`
    :u.available===false?'<p><span class="pill good">Up to date</span></p>'
    :`<p class="help">Can't tell if this is the latest${u.error?' (couldn\'t reach GitHub)':' (installed from a zip before updates were tracked)'}. Update gets the latest version anyway.</p>`;
  const done=S.task&&S.task.name==='update'&&S.task.rc===0;
  return card('Demo Checker version',`<p class="help" style="margin-top:0">This copy: ${ver} · ${how}. Updating keeps your settings, reports and demos; then one click restarts the app.</p>${st}
    <div class="row"><button class="btn" onclick="run({action:'update'})">Update now</button>
    <button class="btn ghost" onclick="checkUpd()">Check for updates</button>
    ${done?`<button class="btn" onclick="save({action:'restart'},'Restarting…')">Restart to finish</button>`:''}</div>
    <label class="chk" style="margin-top:10px"><input type="checkbox" ${u.check_updates!==false?'checked':''} onchange="save({action:'settings',check_updates:this.checked},'Saved')"> Check for updates when the app starts</label>`,4);}
window.checkUpd=async()=>{toast('Checking GitHub…');try{const r=await api('/api/run',{action:'check_update'});toast(r.error||'Checked');await load();renderTools();}catch(e){toast(e.message,true);}};
window.importReports=async inp=>{const f=inp.files[0];inp.value='';if(!f)return;
  toast(`Uploading ${f.name} (${(f.size/1e6).toFixed(1)} MB)…`);
  try{const r=await fetch('/api/import_reports',{method:'POST',headers:{'X-Token':TOKEN,'Content-Type':'application/zip'},body:f});
    const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||r.statusText);openConsole(true);poll();toast('Importing reports…');}
  catch(e){toast(e.message,true);}};
window.rerun=async()=>{let pv;try{pv=await api('/api/rerun_preview');}catch(e){return toast(e.message,true);}
  const row=(n,lab,sub)=>`<li><b>${n}</b><span>${lab}${sub?`<small>${sub}</small>`:''}</span></li>`;
  const ok=await confirmBox('Re-analyse all demos?',`<p>${pv.demos} demo${pv.demos==1?'':'s'} on this PC will be analysed with the current version.</p>
   <ul class="rr">${row(pv.replaced,'reports replaced',pv.outdated?`${pv.outdated} of them made with an older analysis: they gain the new parts`:'already on the current analysis')}
   ${pv.new?row(pv.new,'new reports','demos not analysed yet'):''}
   ${row(pv.kept,'reports kept as they are',pv.kept?`their demo isn't on this PC; they stay in your progress report${pv.kept_outdated?` (${pv.kept_outdated} on an older analysis)`:''}`:'every report has its demo')}</ul>`,`Re-analyse ${pv.demos} demo${pv.demos==1?'':'s'}`);
  if(ok)run({action:'rerun_all'});};

addEventListener('keydown',e=>{if(e.key==='Escape')$('#modal').hidden=true;});
const h=location.hash.slice(1);if(h&&$('#v-'+h))show(h);
load();
"""
