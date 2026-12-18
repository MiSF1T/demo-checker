"""HTML + JS for the 2D top-down review (round replay) and the kill/death map."""
from __future__ import annotations

import json


def replay_section(data: dict | None, part: str = "all") -> str:
    if not data or not data.get("rounds"):
        return "" if part in ("script", "kd") else '<p class="muted">No round data found in this demo.</p>'
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    src = ("Radar from Valve's map files." if data["radar"]["source"] == "radar" else
           "No radar image available offline, so the map outline is drawn from where players walked. "
           "Put <code>&lt;map&gt;.png</code> + <code>&lt;map&gt;.txt</code> in the <code>maps</code> folder to use a radar.")
    layer_btn = ('<button type="button" id="rp-layer" aria-pressed="false">Lower level</button>'
                 if data["radar"].get("lower_img") else "")
    replay_html = f"""
<p class="desc">Top-down replay of every round, 8 frames per second. Click the map to play or pause, or hold the left mouse button on it to play at 1.5× while held; with <i>next round</i> ticked it carries on into the next round. Your dot has the white ring and view cone.
Markers under the timeline: deaths (orange = a T died, blue = a CT died), your hesitations/freezes (amber dots) and your grenades (small, coloured).
Grenades fly along their real path (dashed line in the thrower's team colour) with an icon for each type; smokes become a grey cloud and fires burn for their duration, flashes and HEs pop briefly. {src}</p>
<div class="rp">
 <div class="rp-bar">
  <select id="rp-round" aria-label="Round"></select>
  <button type="button" id="rp-prev" aria-label="Previous round">◀</button>
  <button type="button" id="rp-play" class="primary">Play</button>
  <button type="button" id="rp-next" aria-label="Next round">▶</button>
  <select id="rp-speed" aria-label="Speed"><option value="1" selected>1×</option><option value="1.2">1.2×</option>
   <option value="1.5">1.5×</option><option value="2">2×</option></select>
  <label class="chk"><input type="checkbox" id="rp-auto" checked> next round</label>
  <label class="chk"><input type="checkbox" id="rp-names" checked> names</label>
  <label class="chk"><input type="checkbox" id="rp-nades" checked> grenades</label>
  {layer_btn}
  <span id="rp-clock" class="clock">0:00</span>
 </div>
 <div class="rp-time"><input type="range" id="rp-scrub" min="0" max="1" step="1" value="0" aria-label="Round time">
  <div id="rp-marks" class="marks"></div></div>
 <div id="rp-score" class="rsc" aria-label="Round results"></div>
 <div class="rp-stage"><canvas id="rp-canvas" width="1024" height="1024" role="img" aria-label="Top-down replay of the selected round"></canvas>
  <div id="rp-pp" class="rp-pp" aria-hidden="true"></div></div>
 <div class="legend">
  <span><i class="dot t"></i>T</span><span><i class="dot ct"></i>CT</span>
  <span><i class="dot me"></i>You (with view cone)</span><span><i class="xk"></i>death</span>
  <span><i class="ln"></i>kill line</span><span><i class="tr"></i>your shot</span>
  <span><i class="ni smoke"></i>smoke</span><span><i class="ni flash"></i>flash</span>
  <span><i class="ni he"></i>HE</span><span><i class="ni molotov"></i>molotov</span>
  <span><i class="fl"></i>flashed (ring = blind time left, full ring 5 s)</span>
  <span><i class="ln"></i>grenade flight (team colour)</span>
  <span><i class="bm"></i>planted bomb (seconds left)</span><span><i class="hpb"></i>health once hurt</span><span>kill feed: top right, rows with you outlined red</span>
 </div>
</div>

"""
    kd_html = f"""
<p class="desc">Your position at each of your kills and deaths. Click a marker to open that moment in the 2D review.</p>
<div class="rp">
 <canvas id="kd-canvas" width="1024" height="1024" role="img" aria-label="Map of your kill and death positions"></canvas>
 <div class="legend"><span><i class="dot kill"></i>your kills ({len(data['my_kills'])})</span>
  <span><i class="xk d"></i>your deaths ({len(data['my_deaths'])})</span></div>
</div>"""
    buy_html = """
<p class="desc">What each player had once buying was done. Greyed out = dead at this point of the replay.</p>
<div id="rp-buy" class="buy"></div>"""
    script_html = f"""
<script id="replay-data" type="application/json">{blob}</script>
<script>
(() => {{
const D = JSON.parse(document.getElementById('replay-data').textContent);
const css = n => getComputedStyle(document.querySelector('.viz-root')).getPropertyValue(n).trim();
const TPS = D.tickrate, R0 = D.radar;
const cv = document.getElementById('rp-canvas'), cx = cv.getContext('2d');
const kd = document.getElementById('kd-canvas'), kx = kd.getContext('2d');
cv.width = kd.width = R0.width; cv.height = kd.height = R0.height;
const K = R0.width / 1024;
const imgs = [null, null];
// reports made before trails were split: one entity id could hold several grenades (ids are reused)
// and a landed grenade kept reporting its spot, which drew lines across the map and icons that hang around
D.rounds.forEach(R => {{
  const out = [];
  (R.trails || []).forEach(g => {{
    let s = 0;
    const push = (a, b) => {{
      let e = b;                                         // drop the resting tail
      while (e > a + 1 && Math.hypot(g.x[e] - g.x[e - 1], g.y[e] - g.y[e - 1]) < 0.6) e--;
      if (e > a) out.push({{...g, tk: g.tk.slice(a, e + 1), x: g.x.slice(a, e + 1), y: g.y.slice(a, e + 1)}});
    }};
    for (let i = 1; i < g.tk.length; i++)
      if (g.tk[i] - g.tk[i - 1] > 24 || Math.hypot(g.x[i] - g.x[i - 1], g.y[i] - g.y[i - 1]) > 70 * R0.width / 1024) {{ push(s, i - 1); s = i; }}
    push(s, g.tk.length - 1);
  }});
  R.trails = out;
}});
const NIMG = {{}};                 // game grenade icons for the map, when downloaded
Object.entries({{smoke: 'smokegrenade', flash: 'flashbang', he: 'hegrenade', molotov: 'molotov', incendiary: 'incgrenade', decoy: 'decoy'}})
  .forEach(([k, f]) => {{ const src = (D.icons || {{}})[f]; if (!src) return; const im = new Image();
    im.onload = () => {{ NIMG[k] = im; draw(); }}; im.src = src; }});
const WIMG = {{}};                 // weapon / C4 icons for the kill feed and the planted bomb
new Set([...D.rounds.flatMap(r => r.kills.map(k => k.wi).filter(Boolean)), 'c4']).forEach(n => {{
  const src = (D.icons || {{}})[n]; if (!src) return; const im = new Image(); im.onload = () => {{ WIMG[n] = im; draw(); }}; im.src = src; }});
function loadImg(src, i) {{ if (!src) return; const im = new Image(); im.onload = () => {{ imgs[i] = im; draw(); drawKD(); drawUT(); }}; im.src = src; }}
loadImg(R0.img, 0); loadImg(R0.lower_img, 1);

const sel = document.getElementById('rp-round'), scrub = document.getElementById('rp-scrub');
const playBtn = document.getElementById('rp-play'), speedSel = document.getElementById('rp-speed');
const namesChk = document.getElementById('rp-names'), clock = document.getElementById('rp-clock');
const nadeChk = document.getElementById('rp-nades');
const layerBtn = document.getElementById('rp-layer'), marks = document.getElementById('rp-marks');
let ri = 0, t = 0, playing = false, layer = 0, last = 0;

D.rounds.forEach((r, i) => {{ const o = document.createElement('option'); o.value = i;
  o.textContent = 'Round ' + r.n + (r.flagged.length ? '  •' + r.flagged.length + ' flagged' : ''); sel.appendChild(o); }});

function setRound(i, at) {{
  ri = Math.max(0, Math.min(D.rounds.length - 1, i)); const R = D.rounds[ri];
  sel.value = ri; scrub.min = R.t0; scrub.max = R.t1; t = at ?? R.t0; scrub.value = t;
  marks.innerHTML = '';
  const add = (tick, cls, tip) => {{ const m = document.createElement('i'); m.className = cls;
    m.style.left = (100 * (tick - R.t0) / (R.t1 - R.t0)) + '%'; m.title = tip; m.onclick = () => seek(tick - TPS);
    marks.appendChild(m); }};
  const tm = {{}}; R.players.forEach(p => tm[p.i] = p.t);    // death marks in the colour of who died
  R.kills.forEach(k => add(k.tick, 'mk' + (tm[k.v] === 2 ? ' t' : tm[k.v] === 3 ? ' ct' : ''),
    (D.players[k.a]?.name ?? '?') + ' killed ' + (D.players[k.v]?.name ?? '?') + (tm[k.v] === 2 ? ' (T died)' : tm[k.v] === 3 ? ' (CT died)' : '')));
  R.flagged.forEach(f => add(f.tick, 'mf', f.kind + (f.ms != null ? ' ' + f.ms + ' ms' : '')));
  (R.nades || []).filter(g => g.me).forEach(g => add(g.t, 'mn ' + g.k, 'your ' + g.k));
  const B = R.bomb || {{}};
  if (B.plant) add(B.plant.t, 'mb', 'bomb planted' + (B.plant.site ? ' at ' + B.plant.site : '') + (D.players[B.plant.i] ? ' by ' + D.players[B.plant.i].name : ''));
  if (B.defuse) add(B.defuse.t, 'md', 'bomb defused' + (D.players[B.defuse.i] ? ' by ' + D.players[B.defuse.i].name : ''));
  if (B.explode) add(B.explode, 'mx', 'bomb exploded');
  renderBuy(); markScore(); draw();
}}
const buyEl = document.getElementById('rp-buy'), autoChk = document.getElementById('rp-auto');
const esc = s => String(s).replace(/[&<>"]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c]);
const money = v => '$' + Math.round(v).toLocaleString('en-US');
const ICON = {{
  rifle: '<svg viewBox="0 0 48 16"><path d="M1 6h9l1-1h21V4h2v1h13v2H33v1h-3l-1 1h-3l-2 6h-4l1-6h-4l-2 3H9l1-3H3l-2 2z"/></svg>',
  sniper: '<svg viewBox="0 0 48 16"><path d="M15 2h11v2.5H15zM1 6h10l1-1h21V6h14v1.6H32V9h-4l-1.6 5.5H22.6L24 9h-5l-2 3H9l1-3H3l-2 2z"/></svg>',
  smg: '<svg viewBox="0 0 48 16"><path d="M8 5h22v1h8v2h-8v2h-4l-1 5h-4l1-5h-3l-2 4h-4l1-4H8z"/></svg>',
  shotgun: '<svg viewBox="0 0 48 16"><path d="M1 6h9l1-1h22v1h14v1.8H33V9h-1v1h-9V9h-4l-2 3H9l1-3H3l-2 2z"/></svg>',
  heavy: '<svg viewBox="0 0 48 16"><path d="M2 5h10l1-1h20v1h13v2H33v1h-5v6h-8V8h-3l-2 4H9l1-4H4l-2 2z"/></svg>',
  pistol: '<svg viewBox="0 0 48 16"><path d="M14 4h20v3H25v1h-3l-2 6h-5l2-6h-3z"/></svg>',
  kevlar: '<svg viewBox="0 0 16 16"><path d="M4 1h2.5l1.5 2 1.5-2H12l3 3-1.5 2v9h-11V6L1 4z"/></svg>',
  helmet: '<svg viewBox="0 0 16 16"><path d="M2 11C2 5.5 5 2.5 8.5 2.5S15 5.5 15 10v1.5H9.5V9H7v4H2z"/></svg>',
  kit: '<svg viewBox="0 0 16 16"><path d="M3 2h3l1 5 1-5h3l-2 7 3 6h-2.4L8 10.6 6.4 15H4l3-6z"/></svg>',
  smoke: '<svg viewBox="0 0 10 16"><rect x="1.5" y="3.5" width="7" height="11" rx="1.5" fill="#b9c4cf"/><rect x="1.5" y="7" width="7" height="2" fill="#6d7a87"/><rect x="3" y="1.5" width="4" height="2" fill="#8c98a4"/></svg>',
  flash: '<svg viewBox="0 0 10 16"><rect x="3.2" y="2.5" width="3.6" height="12" rx="1" fill="#f4f6f8"/><rect x="3.2" y="2.5" width="3.6" height="2.2" fill="#f3d23c"/></svg>',
  he: '<svg viewBox="0 0 10 16"><circle cx="5" cy="9.5" r="4.3" fill="#7b9a4c"/><rect x="3.6" y="3" width="2.8" height="2.6" fill="#c9ced3"/></svg>',
  molotov: '<svg viewBox="0 0 10 16"><rect x="1.8" y="7" width="6.4" height="8" rx="1.6" fill="#8a5424"/><rect x="3.8" y="4" width="2.4" height="3.5" fill="#a76a2c"/><path d="M5 .5c1.6 1.6 1.4 3-.2 3.6C3.6 3.6 3.6 2 5 .5z" fill="#ff8a1f"/></svg>',
  decoy: '<svg viewBox="0 0 10 16"><circle cx="5" cy="9.5" r="3.2" fill="#9aa6b2"/></svg>',
}};
ICON.incendiary = ICON.molotov;
document.querySelectorAll('.legend .ni').forEach(el => {{
  const k = [...el.classList].find(c => c !== 'ni'), f = {{smoke: 'smokegrenade', flash: 'flashbang', he: 'hegrenade', molotov: 'molotov'}}[k];
  const src = f && (D.icons || {{}})[f];
  if (src) {{ el.classList.add('gimg-on'); el.innerHTML = `<img src="${{src}}" alt="">`; }} }});
const GI = D.icons || {{}}, GEAR = {{kevlar: 'kevlar', helmet: 'helmet', kit: 'defuser', flash: 'flashbang', smoke: 'smokegrenade',
  he: 'hegrenade', molotov: 'molotov', incendiary: 'incgrenade', decoy: 'decoy'}};
// game icon when it was downloaded, otherwise the simple outline
const gicon = (file, fallback, cls) => file && GI[file] ? `<img class="${{cls}}" src="${{GI[file]}}" alt="">` : fallback;
const gear = k => gicon(GEAR[k], ICON[k] || ICON.decoy, 'gimg');
// round scorecard: winner colour, how it was won, your result; click to jump to that round
const scEl = document.getElementById('rp-score');
const WHY = {{elim: ['ui_elimination', 'elimination', '<svg viewBox="0 0 16 16"><path d="M3 3l10 10M13 3L3 13" stroke="currentColor" stroke-width="2.4"/></svg>'],
  bomb: ['ui_bomb_icon', 'bomb exploded', '<svg viewBox="0 0 16 16"><circle cx="8" cy="9" r="5" fill="currentColor"/><path d="M10 4l2-2" stroke="currentColor" stroke-width="1.6"/></svg>'],
  defuse: ['ui_defuser_white', 'bomb defused', ICON.kit],
  time: ['ui_time_exp', 'time ran out', '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8 4.5V8l2.5 1.6" stroke="currentColor" stroke-width="1.6" fill="none"/></svg>']}};
function renderScore() {{
  if (!scEl) return;
  const S = D.score;
  if (!S || !S.length) {{ scEl.hidden = true; return; }}
  let us = 0, them = 0, html = '';
  S.forEach((s, i) => {{
    if (s.won === true) us++; else if (s.won === false) them++;
    const [file, label, svg] = WHY[s.why] || [null, '', ''];
    const ic = file && GI[file] ? `<img src="${{GI[file]}}" alt="">` : svg;
    const team = s.w === 2 ? 't' : s.w === 3 ? 'ct' : 'none';
    const res = s.won === true ? 'won' : s.won === false ? 'lost' : '';
    html += `<button type="button" class="rc ${{team}} ${{res}}" data-i="${{i}}" title="Round ${{s.n}}: ${{s.w === 2 ? 'T' : s.w === 3 ? 'CT' : '?'}} win`
      + `${{label ? ' (' + label + ')' : ''}}${{res ? ', you ' + res : ''}} · ${{us}}–${{them}}"><i>${{ic}}</i><b>${{s.n}}</b></button>`;
    const n = s.n;
    if (n === 12 || (n > 24 && (n - 24) % 3 === 0 && i < S.length - 1))
      html += `<span class="rc-half">${{us}}–${{them}}</span>`;
  }});
  scEl.innerHTML = html + `<span class="rc-half end" id="rp-live" title="Score at this point of the replay (final ${{us}}–${{them}})"></span>`;
  scEl.querySelectorAll('.rc').forEach(b => b.onclick = () => {{ setRound(+b.dataset.i); }});
  markScore();
}}
function markScore() {{ if (scEl) scEl.querySelectorAll('.rc').forEach(b => b.classList.toggle('on', +b.dataset.i === ri)); liveScore(); }}
// score as the replay stands: rounds before this one, plus this one once it has ended
let lastLive = '';
function liveScore() {{
  const el = document.getElementById('rp-live'), S = D.score;
  if (!el || !S) return;
  const R = D.rounds[ri], done = t >= R.end;
  let us = 0, them = 0;
  S.forEach((s, i) => {{ if (i < ri || (i === ri && done)) {{ if (s.won === true) us++; else if (s.won === false) them++; }} }});
  const txt = `${{us}}–${{them}}`;
  if (txt !== lastLive) {{ el.textContent = txt; lastLive = txt; }}
}}
function buyType(R, rows) {{
  if (R.n === 1 || R.n === 13) return 'Pistol';
  const avg = rows.reduce((s, r) => s + r.eq, 0) / Math.max(1, rows.length);
  return avg < 1500 ? 'Eco' : avg < 3800 ? 'Half buy' : 'Full buy';
}}
function renderBuy() {{
  if (!buyEl) return;
  const R = D.rounds[ri], B = R.buy;
  if (!B) {{ buyEl.innerHTML = '<p class="muted">No buy data in this report: analyse the demo again to add it.</p>'; return; }}
  buyEl.innerHTML = [2, 3].map(tm => {{
    const rows = B.filter(b => b.tm === tm).sort((a, b) => b.eq - a.eq);
    if (!rows.length) return '';
    const tot = rows.reduce((s, r) => s + r.eq, 0);
    return `<div class="bt ${{tm === 2 ? 't' : 'ct'}}"><div class="bh"><i class="dot ${{tm === 2 ? 't' : 'ct'}}"></i><b>${{tm === 2 ? 'T' : 'CT'}}</b>
      <span>${{buyType(R, rows)}}</span><em>${{money(tot)}}</em></div>` + rows.map(r => {{
        const P = D.players[r.i] || {{}};
        const arm = `<span class="gi${{r.a ? '' : ' off'}}" title="${{r.a ? 'Kevlar' : 'No kevlar'}}">${{gear('kevlar')}}</span>`
          + `<span class="gi${{r.h ? '' : ' off'}}" title="${{r.h ? 'Helmet' : 'No helmet'}}">${{gear('helmet')}}</span>`;
        const kit = tm === 3 ? `<span class="gi${{r.k ? '' : ' off'}}" title="${{r.k ? 'Defuse kit' : 'No kit'}}">${{gear('kit')}}</span>` : '<span></span>';
        const nades = r.nades.map(k => `<span class="gn${{GI[GEAR[k]] ? ' img' : ''}}" title="${{k}}">${{gear(k)}}</span>`).join('');
        const wcls = r.gun ? (r.gc || 'rifle') : 'pistol', wname = r.gun || r.pistol || '', wfile = r.gun ? r.gi : r.pi;
        const wicon = wfile && GI[wfile];
        return `<div class="br${{P.me ? ' me' : ''}}" data-i="${{r.i}}" title="${{esc(P.name)}}: ${{money(r.eq)}} equipment, ${{money(r.m)}} left">
          <span class="bn"><span class="bnn">${{esc(P.name || '?')}}</span><span class="bhp" hidden><span class="bt-tr"><i></i></span><b></b></span></span>
          <span class="bw" title="${{esc(wname)}}">${{!wname ? '—' : wicon ? `<img class="wimg ${{wcls}}" src="${{GI[wfile]}}" alt="${{esc(wname)}}">`
            : `<span class="wi ${{wcls}}">${{ICON[wcls]}}</span><span class="wn">${{esc(wname)}}</span>`}}</span>
          <span class="bg">${{nades}}</span><span class="ba">${{arm}}</span>${{kit}}<span class="be">${{money(r.eq)}}</span></div>`;
      }}).join('') + '</div>';
  }}).join('');
  deadBuy();
}}
function deadBuy() {{
  if (!buyEl) return;
  const R = D.rounds[ri], dead = new Set(R.kills.filter(k => k.tick <= t).map(k => k.v));
  buyEl.querySelectorAll('.br').forEach(el => {{
    el.classList.toggle('dead', dead.has(+el.dataset.i));
    const hp = hpAt(R, +el.dataset.i), c = el.querySelector('.bhp');
    if (!c) return;
    c.hidden = hp == null; if (hp == null) return;
    const bar = c.querySelector('i'), num = c.querySelector('b');
    bar.style.width = hp + '%'; bar.style.background = hpCol(hp); num.textContent = hp;
  }});
}}
// health left at the current moment (null when the report has no health data: analysed before it was stored)
function hpAt(R, i) {{
  if (!R.hp) return null;
  if (R.kills.some(k => k.v === i && k.tick <= t)) return 0;
  let v = 100; for (const [tk, h] of (R.hp[i] || [])) {{ if (tk > t) break; v = h; }}
  return v;
}}
const hpCol = v => v > 60 ? '#5fe07a' : v > 25 ? '#f3c969' : '#ff6b5b';
function seek(tick) {{ const R = D.rounds[ri]; t = Math.max(R.t0, Math.min(R.t1, tick)); scrub.value = t; draw(); deadBuy(); liveScore(); }}
window.rpJump = tick => {{
  const i = D.rounds.findIndex(r => tick >= r.t0 && tick <= r.t1);
  if (i < 0) return; playing = false; playBtn.textContent = 'Play';
  setRound(i, Math.max(D.rounds[i].t0, tick - 1.5 * TPS));
  if (window.showTab) showTab('review');
  document.getElementById('rp-canvas').scrollIntoView({{behavior: 'smooth', block: 'center'}});
}};

function bg(c, lay) {{
  c.fillStyle = css('--surface-2'); c.fillRect(0, 0, R0.width, R0.height);
  if (imgs[lay]) c.drawImage(imgs[lay], 0, 0, R0.width, R0.height);
  else if (D.outline) {{ const n = D.outline.n, s = R0.width / n; c.fillStyle = css('--outline');
    D.outline.rows.forEach((row, y) => {{ for (let x = 0; x < n; x++) if (row[x] === '1') c.fillRect(x * s, y * s, s + .5, s + .5); }}); }}
}}
const lerp = (a, b, f) => a + (b - a) * f;
function lerpAng(a, b, f) {{ let d = ((b - a + 540) % 360) - 180; return a + d * f; }}

// ---- grenade icons and effects (drawn, so they look the same on every PC)
function rr(c, x, y, w, h, r) {{ c.beginPath(); c.roundRect(x, y, w, h, r); }}
function nadeIcon(c, k, x, y, s, edge) {{
  // s = icon height; every icon sits on a dark disc with the thrower's team colour as outline
  c.save(); c.translate(x, y);
  c.beginPath(); c.arc(0, 0, s * 0.78, 0, 7); c.fillStyle = 'rgba(10,16,26,.85)'; c.fill();
  c.lineWidth = s * 0.12; c.strokeStyle = edge || '#fff'; c.stroke();
  const u = s / 10, gi = NIMG[k];
  if (gi) {{                                   // game icon, fitted inside the disc
    const h = s * 1.05, w = Math.min(s * 1.2, h * gi.width / Math.max(1, gi.height));
    const hh = w < s * 1.2 ? h : w * gi.height / gi.width;
    c.drawImage(gi, -w / 2, -hh / 2, w, hh);
  }} else if (k === 'smoke') {{                       // grey canister with vent band
    rr(c, -2.6 * u, -3.6 * u, 5.2 * u, 7.6 * u, 1.2 * u); c.fillStyle = '#b9c4cf'; c.fill();
    c.fillStyle = '#6d7a87'; c.fillRect(-2.6 * u, -1.2 * u, 5.2 * u, 1.4 * u);
    c.fillStyle = '#8c98a4'; c.fillRect(-1.4 * u, -4.8 * u, 2.8 * u, 1.3 * u);
  }} else if (k === 'flash') {{                // white canister, yellow cap, spark
    rr(c, -1.5 * u, -3.2 * u, 3 * u, 7.4 * u, 0.8 * u); c.fillStyle = '#f4f6f8'; c.fill();
    c.fillStyle = '#f3d23c'; c.fillRect(-1.5 * u, -3.2 * u, 3 * u, 1.4 * u);
    c.strokeStyle = '#f3d23c'; c.lineWidth = 0.9 * u; c.beginPath();
    [[-4.6, -4.6, -3.3, -3.3], [4.6, -4.6, 3.3, -3.3], [0, -6, 0, -4.3]].forEach(([a, b, d, e]) => {{ c.moveTo(a * u, b * u); c.lineTo(d * u, e * u); }});
    c.stroke();
  }} else if (k === 'he') {{                   // round frag with lever and ring
    c.beginPath(); c.arc(0, 1 * u, 3.3 * u, 0, 7); c.fillStyle = '#5e7a3a'; c.fill();
    c.strokeStyle = '#2f4219'; c.lineWidth = 0.6 * u; c.beginPath(); c.moveTo(-3.3 * u, 1 * u); c.lineTo(3.3 * u, 1 * u);
    c.moveTo(0, -2.3 * u); c.lineTo(0, 4.3 * u); c.stroke();
    c.fillStyle = '#c9ced3'; c.fillRect(-1.2 * u, -3.9 * u, 2.4 * u, 1.8 * u); c.fillRect(1 * u, -3.9 * u, 2 * u, 0.8 * u);
    c.beginPath(); c.arc(-2.2 * u, -3.6 * u, 1 * u, 0, 7); c.strokeStyle = '#c9ced3'; c.lineWidth = 0.6 * u; c.stroke();
  }} else if (k === 'molotov') {{              // bottle with a flame
    rr(c, -2.4 * u, -0.6 * u, 4.8 * u, 5 * u, 1.2 * u); c.fillStyle = '#7b4a1e'; c.fill();
    c.fillStyle = '#a76a2c'; c.fillRect(-1 * u, -3 * u, 2 * u, 2.6 * u);
    c.beginPath(); c.moveTo(0, -6.2 * u); c.quadraticCurveTo(2 * u, -4.2 * u, 0.6 * u, -2.9 * u);
    c.quadraticCurveTo(-1.8 * u, -3.8 * u, 0, -6.2 * u); c.fillStyle = '#ff8a1f'; c.fill();
  }} else {{
    c.beginPath(); c.arc(0, 0, 2.6 * u, 0, 7); c.fillStyle = '#9aa6b2'; c.fill();
  }}
  c.restore();
}}
function cloud(c, x, y, r, a, edge) {{        // puffy grey smoke cloud
  const lobes = [[0, 0, 0.62], [-0.42, -0.18, 0.5], [0.42, -0.2, 0.52], [-0.2, -0.45, 0.45], [0.22, -0.48, 0.44],
                 [-0.5, 0.2, 0.42], [0.5, 0.22, 0.44], [0, 0.42, 0.48]];
  c.save(); c.globalAlpha = a;
  c.fillStyle = '#d3dae1';
  lobes.forEach(([dx, dy, s]) => {{ c.beginPath(); c.arc(x + dx * r, y + dy * r, s * r, 0, 7); c.fill(); }});
  c.globalAlpha = a * 0.55; c.fillStyle = '#9aa6b2';
  lobes.slice(5).forEach(([dx, dy, s]) => {{ c.beginPath(); c.arc(x + dx * r, y + dy * r + 0.08 * r, s * 0.8 * r, 0, Math.PI); c.fill(); }});
  c.globalAlpha = a; c.strokeStyle = edge; c.lineWidth = 2 * K; c.beginPath(); c.arc(x, y, r * 1.02, 0, 7);
  c.setLineDash([3 * K, 5 * K]); c.stroke(); c.restore();
}}
function fire(c, x, y, r, a, t) {{            // flickering fire patch
  c.save(); c.globalAlpha = 0.7 * a;
  const g = c.createRadialGradient(x, y, r * 0.1, x, y, r);
  g.addColorStop(0, '#ffd25a'); g.addColorStop(0.55, '#ff7a1a'); g.addColorStop(1, 'rgba(200,40,10,0)');
  c.fillStyle = g; c.beginPath();
  for (let i = 0; i <= 24; i++) {{ const an = i / 24 * Math.PI * 2, w = r * (0.82 + 0.18 * Math.sin(i * 2.7 + t / 6));
    i ? c.lineTo(x + Math.cos(an) * w, y + Math.sin(an) * w) : c.moveTo(x + Math.cos(an) * w, y + Math.sin(an) * w); }}
  c.fill(); c.restore();
}}
function burst(c, k, x, y, r, f) {{           // flash / HE pop
  c.save(); c.globalAlpha = 1 - f; const col = k === 'flash' ? '#fff6b0' : '#ff5a3c';
  c.strokeStyle = col; c.lineWidth = 3 * K;
  for (let i = 0; i < 10; i++) {{ const an = i / 10 * Math.PI * 2, a0 = r * 0.25 * (1 + f), a1 = r * (0.6 + 0.8 * f);
    c.beginPath(); c.moveTo(x + Math.cos(an) * a0, y + Math.sin(an) * a0); c.lineTo(x + Math.cos(an) * a1, y + Math.sin(an) * a1); c.stroke(); }}
  c.globalAlpha = (1 - f) * 0.45; c.fillStyle = col; c.beginPath(); c.arc(x, y, r * 0.35 * (1 + f), 0, 7); c.fill();
  c.restore();
}}

function draw() {{
  const R = D.rounds[ri]; if (!R) return;
  bg(cx, layer);
  const fpos = (t - R.t0) / R.step, i = Math.max(0, Math.min(Math.floor(fpos), R.players[0]?.x.length - 1 || 0));
  const j = Math.min(i + 1, (R.players[0]?.x.length || 1) - 1), f = Math.max(0, Math.min(1, fpos - i));
  const tc = css('--series-2'), ctc = css('--series-1'), ring = imgs[0] ? '#191919' : css('--surface-1'), txt = imgs[0] ? '#ffffff' : css('--text-secondary');
  const now = {{}};
  // kill lines (last 1.5 s)
  R.kills.forEach(k => {{ const age = (t - k.tick) / TPS; if (age < 0 || age > 1.5 || !k.ap || !k.vp) return;
    cx.globalAlpha = 1 - age / 1.5; cx.strokeStyle = txt; cx.lineWidth = 2 * K; cx.setLineDash([8 * K, 6 * K]);
    cx.beginPath(); cx.moveTo(k.ap[0], k.ap[1]); cx.lineTo(k.vp[0], k.vp[1]); cx.stroke(); cx.setLineDash([]); cx.globalAlpha = 1; }});
  // grenades: flight trail with the grenade icon, then the effect where it went off
  if (nadeChk.checked) {{
    (R.trails || []).forEach(g => {{
      const n = g.tk.length, tEnd = g.tk[n - 1]; if (t < g.tk[0] || t > tEnd + 1.5 * TPS) return;
      const edge = g.tm === 2 ? tc : g.tm === 3 ? ctc : '#fff';
      let j = 0; while (j < n - 1 && g.tk[j + 1] <= t) j++;
      const f = j < n - 1 ? (t - g.tk[j]) / (g.tk[j + 1] - g.tk[j]) : 0;
      const hx = j < n - 1 ? lerp(g.x[j], g.x[j + 1], f) : g.x[n - 1], hy = j < n - 1 ? lerp(g.y[j], g.y[j + 1], f) : g.y[n - 1];
      cx.save(); cx.globalAlpha = t > tEnd ? Math.max(0, 1 - (t - tEnd) / (1.5 * TPS)) * 0.8 : 0.85;
      cx.strokeStyle = edge; cx.lineWidth = (g.me ? 2.5 : 1.8) * K; cx.setLineDash([6 * K, 4 * K]); cx.lineCap = 'round';
      cx.beginPath(); cx.moveTo(g.x[0], g.y[0]); for (let i = 1; i <= j; i++) cx.lineTo(g.x[i], g.y[i]); cx.lineTo(hx, hy); cx.stroke();
      cx.restore();
      if (t <= tEnd) nadeIcon(cx, g.k, hx, hy, (g.me ? 17 : 14) * K, edge);
    }});
    (R.nades || []).forEach(g => {{
      const age = t - g.t; if (age < 0 || age > g.d) return;
      const f = age / g.d, [x, y] = g.p, edge = g.tm === 2 ? tc : g.tm === 3 ? ctc : '#fff';
      cx.save();
      if (g.k === 'smoke') {{
        const grow = Math.min(1, age / (1.2 * TPS)), fade = f > 0.88 ? (1 - f) / 0.12 : 1;
        cloud(cx, x, y, g.r * (0.35 + 0.65 * grow), 0.78 * fade, edge);
      }} else if (g.k === 'molotov') {{
        const fade = f > 0.85 ? (1 - f) / 0.15 : 1;
        fire(cx, x, y, g.r, fade, t);
      }} else {{
        burst(cx, g.k, x, y, g.r, f);
      }}
      if (g.me && age < 1.5 * TPS) {{ cx.globalAlpha = 1 - age / (1.5 * TPS); cx.font = `600 ${{13 * K}}px system-ui,sans-serif`;
        cx.fillStyle = '#fff'; cx.strokeStyle = 'rgba(0,0,0,.7)'; cx.lineWidth = 3 * K;
        const lab = {{smoke: 'your smoke', molotov: 'your molotov', flash: 'your flash', he: 'your HE'}}[g.k];
        cx.strokeText(lab, x + 12 * K, y - 12 * K); cx.fillText(lab, x + 12 * K, y - 12 * K); }}
      cx.restore();
    }});
  }}
  drawBomb(R, tc, ctc);
  let alive = {{2: 0, 3: 0}};
  R.players.forEach(p => {{
    const x = lerp(p.x[i], p.x[j], f), y = lerp(p.y[i], p.y[j], f), a = lerpAng(p.a[i], p.a[j], f) * Math.PI / 180;
    const isAlive = p.l[i] === '1', me = D.players[p.i].me, col = p.t === 2 ? tc : ctc;
    const other = p.z && ((p.z[i] === '1') !== (layer === 1));
    cx.globalAlpha = other ? 0.3 : 1;
    if (!isAlive) {{ // X at death spot
      cx.strokeStyle = col; cx.lineWidth = 3 * K; const s = 6 * K; cx.beginPath();
      cx.moveTo(x - s, y - s); cx.lineTo(x + s, y + s); cx.moveTo(x + s, y - s); cx.lineTo(x - s, y + s); cx.stroke();
      cx.globalAlpha = 1; return; }}
    alive[p.t]++;
    // seconds of blindness left (longest if flashed twice); the ring is on one scale for everyone:
    // a full circle = 5 s (a full flash), so a 1 s flash starts as a fifth of a ring
    const left = (R.blinds || []).filter(b => b.i === p.i && t >= b.t && t <= b.t + b.d)
      .map(b => (b.t + b.d - t) / TPS).reduce((m, v) => Math.max(m, v), 0);
    if (left > 0) {{
      const glow = Math.min(1, left / 2.5), g = cx.createRadialGradient(x, y, 0, x, y, 26 * K);
      g.addColorStop(0, `rgba(255,255,255,${{0.85 * glow}})`); g.addColorStop(1, 'rgba(255,255,255,0)');
      cx.fillStyle = g; cx.beginPath(); cx.arc(x, y, 26 * K, 0, 7); cx.fill();
      cx.strokeStyle = '#fff'; cx.lineWidth = 2.5 * K; cx.beginPath();
      cx.arc(x, y, 15 * K, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * Math.min(1, left / 5)); cx.stroke();
    }}
    const dx = Math.cos(a), dy = -Math.sin(a);
    if (me) {{ cx.fillStyle = imgs[0] ? 'rgba(255,255,255,0.16)' : 'rgba(128,128,128,0.22)'; cx.beginPath(); cx.moveTo(x, y);
      cx.arc(x, y, 90 * K, -a - 0.78, -a + 0.78); cx.closePath(); cx.fill(); now.me = [x, y, dx, dy]; }}
    cx.strokeStyle = col; cx.lineWidth = 2.5 * K; cx.beginPath(); cx.moveTo(x, y);
    cx.lineTo(x + dx * (me ? 22 : 15) * K, y + dy * (me ? 22 : 15) * K); cx.stroke();
    const r = (me ? 9 : 7) * K;
    cx.beginPath(); cx.arc(x, y, r + (me ? 3 : 2) * K, 0, 7); cx.fillStyle = me ? (imgs[0] ? '#ffffff' : css('--text-primary')) : ring; cx.fill();
    cx.beginPath(); cx.arc(x, y, r, 0, 7); cx.fillStyle = col; cx.fill();
    const hp = hpAt(R, p.i);
    if (hp != null && hp < 100) {{               // health bar under the dot once hurt
      const bw = 22 * K, bh = 4 * K, bx = x - bw / 2, by = y + r + 5 * K;
      cx.fillStyle = 'rgba(0,0,0,.65)'; cx.fillRect(bx - K, by - K, bw + 2 * K, bh + 2 * K);
      cx.fillStyle = hpCol(hp); cx.fillRect(bx, by, bw * hp / 100, bh);
      cx.font = `600 ${{11 * K}}px system-ui,sans-serif`; cx.textAlign = 'center'; cx.lineWidth = 3 * K;
      cx.strokeStyle = 'rgba(0,0,0,.75)'; cx.fillStyle = '#fff';
      cx.strokeText(hp, x, by + bh + 11 * K); cx.fillText(hp, x, by + bh + 11 * K); cx.textAlign = 'left';
    }}
    if (namesChk.checked) {{ cx.font = `${{(me ? 15 : 13) * K}}px system-ui,sans-serif`; cx.lineWidth = 3 * K;
      cx.strokeStyle = 'rgba(0,0,0,.7)'; cx.fillStyle = '#fff'; const nm = D.players[p.i].name.slice(0, 14);
      cx.strokeText(nm, x + 12 * K, y - 10 * K); cx.fillText(nm, x + 12 * K, y - 10 * K); }}
    cx.globalAlpha = 1;
  }});
  // your shots (tracer for 0.15 s)
  if (now.me) {{ const [x, y, dx, dy] = now.me;
    if (R.shots.some(s => t - s >= 0 && t - s < 0.15 * TPS)) {{ cx.strokeStyle = imgs[0] ? '#fff' : css('--text-primary'); cx.lineWidth = 2 * K;
      cx.beginPath(); cx.moveTo(x + dx * 12 * K, y + dy * 12 * K); cx.lineTo(x + dx * 220 * K, y + dy * 220 * K); cx.stroke(); }}
    const fl = R.flagged.find(q => t >= q.tick && t - q.tick < 1.6 * TPS);
    if (fl) {{ const label = fl.kind === 'FREEZE' ? 'FREEZE: aimed, never fired' : 'hesitation ' + fl.ms + ' ms';
      cx.font = `600 ${{18 * K}}px system-ui,sans-serif`; const w = cx.measureText(label).width + 16 * K;
      cx.fillStyle = css('--warning'); cx.beginPath(); cx.roundRect(x - w / 2, y + 18 * K, w, 28 * K, 6 * K); cx.fill();
      cx.fillStyle = '#191919'; cx.fillText(label, x - w / 2 + 8 * K, y + 38 * K); }} }}
  killFeed(R, tc, ctc);
  const g = gameClock(R);
  roundHud(R, g, alive, tc, ctc);
  clock.textContent = g.txt + `   T ${{alive[2]}} v ${{alive[3]}} CT`;
}}
// the in-game round clock: freeze time, then 1:55 counting down; after the plant the bomb's 40 s replace it
const ROUND_S = 115, BOMB_S = 40;
function gameClock(R) {{
  const B = R.bomb || {{}}, mmss = s => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
  if (t > R.end) return {{txt: 'round over', kind: 'over'}};
  if (t < R.freeze_end) return {{txt: mmss(Math.ceil((R.freeze_end - t) / TPS)), kind: 'freeze'}};
  const planted = B.plant && t >= B.plant.t, gone = (B.defuse && t >= B.defuse.t) || (B.explode && t >= B.explode);
  if (planted && !gone) {{ const left = Math.max(0, BOMB_S - (t - B.plant.t) / TPS); return {{txt: left.toFixed(left < 10 ? 1 : 0), kind: 'bomb', left}}; }}
  const left = Math.max(0, ROUND_S - (t - R.freeze_end) / TPS);
  return {{txt: mmss(Math.ceil(left)), kind: left <= 10 ? 'low' : 'round', left}};
}}
// round HUD at the top of the map, like in game: Ts alive · clock · CTs alive
function roundHud(R, g, alive, tc, ctc) {{
  const w = 230 * K, h = 46 * K, x = R0.width / 2 - w / 2, y = 10 * K;
  cx.save();
  cx.fillStyle = 'rgba(8,12,20,.82)'; cx.beginPath(); cx.roundRect(x, y, w, h, 8 * K); cx.fill();
  cx.textAlign = 'center'; cx.textBaseline = 'middle';
  cx.font = `700 ${{24 * K}}px system-ui,sans-serif`;
  cx.fillStyle = tc; cx.fillText(alive[2], x + 26 * K, y + h / 2 + 1);
  cx.fillStyle = ctc; cx.fillText(alive[3], x + w - 26 * K, y + h / 2 + 1);
  cx.font = `600 ${{10 * K}}px system-ui,sans-serif`; cx.globalAlpha = .75;
  cx.fillStyle = tc; cx.fillText('T', x + 26 * K, y + h - 7 * K); cx.fillStyle = ctc; cx.fillText('CT', x + w - 26 * K, y + h - 7 * K);
  cx.globalAlpha = 1;
  const col = g.kind === 'bomb' ? '#ff4d42' : g.kind === 'low' ? '#ffb84d' : g.kind === 'freeze' ? '#9fc3ff' : g.kind === 'over' ? '#9aa6b2' : '#ffffff';
  if (g.kind === 'bomb') {{
    const im = WIMG.c4, ih = 20 * K, iw = im ? ih * im.width / Math.max(1, im.height) : 0;
    cx.font = `700 ${{26 * K}}px system-ui,sans-serif`;
    const tw = cx.measureText(g.txt).width, x0 = R0.width / 2 - (iw + 8 * K + tw) / 2;
    if (im) cx.drawImage(im, x0, y + (h - ih) / 2, iw, ih);
    cx.fillStyle = col; cx.textAlign = 'left'; cx.fillText(g.txt, x0 + iw + 8 * K, y + h / 2 + 1);
  }} else {{
    cx.font = `700 ${{(g.kind === 'over' ? 17 : 26) * K}}px system-ui,sans-serif`;
    cx.fillStyle = col; cx.fillText(g.txt, R0.width / 2, y + h / 2 + 1);
  }}
  cx.restore();
}}
// planted bomb: C4 on the spot with a pulsing ring and the time left; blue when defused, a blast when it goes off
function drawBomb(R, tc, ctc) {{
  const B = R.bomb; if (!B || !B.plant || !B.plant.p || t < B.plant.t) return;
  const [x, y] = B.plant.p, end = B.defuse ? B.defuse.t : B.explode || R.t1;
  if (B.explode && t >= B.explode) {{
    const f = (t - B.explode) / (2 * TPS); if (f > 1) return;
    cx.save(); cx.globalAlpha = 1 - f;
    const g = cx.createRadialGradient(x, y, 0, x, y, 150 * K * (0.4 + f));
    g.addColorStop(0, '#fff3c0'); g.addColorStop(0.35, '#ff9a2e'); g.addColorStop(1, 'rgba(200,40,10,0)');
    cx.fillStyle = g; cx.beginPath(); cx.arc(x, y, 150 * K * (0.4 + f), 0, 7); cx.fill(); cx.restore(); return;
  }}
  const defused = B.defuse && t >= B.defuse.t;
  if (defused && t > B.defuse.t + 4 * TPS) return;
  const col = defused ? ctc : '#ff3b30', pulse = defused ? 0 : (Math.sin((t - B.plant.t) / TPS * Math.PI * 2 * (1 + (t - B.plant.t) / (40 * TPS))) + 1) / 2;
  cx.save();
  cx.beginPath(); cx.arc(x, y, (16 + 8 * pulse) * K, 0, 7); cx.strokeStyle = col; cx.globalAlpha = defused ? 0.9 : 0.35 + 0.5 * pulse;
  cx.lineWidth = 3 * K; cx.stroke(); cx.globalAlpha = 1;
  cx.beginPath(); cx.arc(x, y, 13 * K, 0, 7); cx.fillStyle = 'rgba(10,16,26,.9)'; cx.fill();
  const im = WIMG.c4;
  if (im) {{ const h = 15 * K, w = h * im.width / Math.max(1, im.height); cx.drawImage(im, x - w / 2, y - h / 2, w, h); }}
  else {{ cx.fillStyle = col; cx.fillRect(x - 7 * K, y - 5 * K, 14 * K, 10 * K); }}
  const lab = defused ? 'defused' : Math.max(0, 40 - (t - B.plant.t) / TPS).toFixed(0) + ' s';
  cx.font = `700 ${{13 * K}}px system-ui,sans-serif`; cx.lineWidth = 3 * K; cx.strokeStyle = 'rgba(0,0,0,.75)'; cx.fillStyle = defused ? '#cfe3ff' : '#ffd0cc';
  cx.textAlign = 'center'; cx.strokeText(lab, x, y - 22 * K); cx.fillText(lab, x, y - 22 * K);
  cx.restore();
}}
// kill feed, top right of the map like in game: the last 6 s, newest at the bottom; rows with you are outlined red
function killFeed(R, tc, ctc) {{
  const team = {{}}; R.players.forEach(p => team[p.i] = p.t);
  const rows = R.kills.filter(k => t >= k.tick && t - k.tick <= 6 * TPS).map(k => ({{tick: k.tick, k}}));
  const B = R.bomb || {{}};
  if (B.plant && t >= B.plant.t && t - B.plant.t <= 6 * TPS) rows.push({{tick: B.plant.t, ev: 'plant', i: B.plant.i, site: B.plant.site}});
  if (B.defuse && t >= B.defuse.t && t - B.defuse.t <= 6 * TPS) rows.push({{tick: B.defuse.t, ev: 'defuse', i: B.defuse.i}});
  if (B.explode && t >= B.explode && t - B.explode <= 6 * TPS) rows.push({{tick: B.explode, ev: 'explode'}});
  rows.sort((a, b) => a.tick - b.tick);
  const show = rows.slice(-6); if (!show.length) return;
  const fs = 14 * K, h = 26 * K, gap = 4 * K, pad = 8 * K, right = R0.width - 12 * K;
  cx.save(); cx.font = `600 ${{fs}}px system-ui,sans-serif`; cx.textBaseline = 'middle';
  show.forEach((r, n) => {{
    const y = 12 * K + n * (h + gap), age = (t - r.tick) / TPS, a = age > 5 ? Math.max(0, 6 - age) : 1;
    const parts = [];                                   // [text, colour] or [image, w] pieces, left to right
    const nm = i => (D.players[i]?.name || '?').slice(0, 16), col = i => team[i] === 2 ? tc : team[i] === 3 ? ctc : '#ddd';
    let me = false;
    if (r.k) {{
      const k = r.k; me = D.players[k.a]?.me || D.players[k.v]?.me;
      if (k.a != null && k.a !== k.v) parts.push(['t', nm(k.a), col(k.a)]);
      const im = k.wi && WIMG[k.wi];
      parts.push(im ? ['i', im] : ['t', (k.w || '').replace(/_/g, ' ') || '✕', '#eee']);
      if (k.hs) parts.push(['hs']);
      parts.push(['t', nm(k.v), col(k.v)]);
    }} else if (r.ev === 'plant') {{ me = D.players[r.i]?.me; parts.push(['t', nm(r.i), col(r.i)], ['t', 'planted the bomb' + (r.site ? ' · ' + r.site : ''), '#ffb3ad']); }}
    else if (r.ev === 'defuse') {{ me = D.players[r.i]?.me; parts.push(['t', nm(r.i), col(r.i)], ['t', 'defused the bomb', '#cfe3ff']); }}
    else parts.push(['t', 'Bomb exploded', '#ffb070']);
    const ih = 15 * K, sp = 7 * K;
    const width = p => p[0] === 't' ? cx.measureText(p[1]).width : p[0] === 'i' ? ih * p[1].width / Math.max(1, p[1].height) : 14 * K;
    const total = parts.reduce((s, p) => s + width(p), 0) + sp * (parts.length - 1) + pad * 2;
    let x = right - total;
    cx.globalAlpha = a;
    cx.fillStyle = 'rgba(8,12,20,.78)'; cx.beginPath(); cx.roundRect(x, y, total, h, 4 * K); cx.fill();
    if (me) {{ cx.strokeStyle = '#e0453a'; cx.lineWidth = 2 * K; cx.stroke(); }}
    x += pad;
    parts.forEach(p => {{
      const w = width(p);
      if (p[0] === 't') {{ cx.fillStyle = p[2]; cx.fillText(p[1], x, y + h / 2 + 1); }}
      else if (p[0] === 'i') cx.drawImage(p[1], x, y + (h - ih) / 2, w, ih);
      else {{ cx.strokeStyle = '#ff6b5b'; cx.lineWidth = 1.6 * K; cx.beginPath(); cx.arc(x + 7 * K, y + h / 2, 5 * K, 0, 7); cx.stroke();
        cx.beginPath(); cx.arc(x + 7 * K, y + h / 2, 1.6 * K, 0, 7); cx.fillStyle = '#ff6b5b'; cx.fill(); }}
      x += w + sp;
    }});
  }});
  cx.restore();
}}

function drawKD() {{
  bg(kx, 0);
  const kc = css('--series-1'), dc = css('--series-2'), ring = imgs[0] ? '#191919' : css('--surface-1');
  D.my_kills.forEach(k => {{ kx.beginPath(); kx.arc(k.p[0], k.p[1], 9 * K, 0, 7); kx.fillStyle = ring; kx.fill();
    kx.beginPath(); kx.arc(k.p[0], k.p[1], 7 * K, 0, 7); kx.fillStyle = kc; kx.fill(); }});
  D.my_deaths.forEach(k => {{ const [x, y] = k.p, s = 8 * K; kx.lineCap = 'round';
    kx.strokeStyle = ring; kx.lineWidth = 7 * K; kx.beginPath(); kx.moveTo(x - s, y - s); kx.lineTo(x + s, y + s);
    kx.moveTo(x + s, y - s); kx.lineTo(x - s, y + s); kx.stroke();
    kx.strokeStyle = dc; kx.lineWidth = 3.5 * K; kx.stroke(); }});
}}
// where your grenades went off (Utility tab)
const ut = document.getElementById('ut-canvas'), ux = ut ? ut.getContext('2d') : null;
if (ut) {{ ut.width = R0.width; ut.height = R0.height; }}
const UCOL = {{flash: '#f5e27a', smoke: '#aebfd0', he: css('--critical'), molotov: css('--series-2')}};
let utFilter = 'all';
const QCOL = {{great: '#3be36a', good: css('--good'), none: '#6b7f92', bad: css('--critical'), neutral: '#aebfd0'}};
function drawUT() {{
  if (!ux || !D.util) return;
  bg(ux, 0);
  ux.fillStyle = 'rgba(8,14,24,0.35)'; ux.fillRect(0, 0, R0.width, R0.height);
  const ring = '#0c1624';
  D.util.filter(g => utFilter === 'all' || g.k === utFilter).forEach(g => {{
    const [x, y] = g.p, r = (g.q === "great" ? 19 : 17) * K;
    const col = g.k === 'smoke' ? '#aebfd0' : QCOL[g.q] || '#fff';
    if (g.k === 'smoke') {{ cloud(ux, x, y, 16 * K, 0.85, '#aebfd0'); }}
    else {{
      nadeIcon(ux, g.k, x, y, r, col);
      if (g.q === 'great') {{ ux.beginPath(); ux.arc(x, y, r * 0.78 + 5 * K, 0, 7); ux.strokeStyle = '#7dffa0'; ux.lineWidth = 2.5 * K; ux.stroke(); }}
      if (g.q === 'none' || g.q === 'bad') {{ const s = r * 0.42, ox = x + r * 0.6, oy = y + r * 0.6;
        ux.beginPath(); ux.arc(ox, oy, s * 0.9, 0, 7); ux.fillStyle = g.q === 'bad' ? QCOL.bad : '#3a4756'; ux.fill();
        ux.strokeStyle = '#fff'; ux.lineWidth = 1.8 * K; const z = s * 0.45; ux.beginPath();
        ux.moveTo(ox - z, oy - z); ux.lineTo(ox + z, oy + z); ux.moveTo(ox + z, oy - z); ux.lineTo(ox - z, oy + z); ux.stroke(); }}
    }}
    if (g.v && g.k !== 'smoke') {{ ux.font = `700 ${{12 * K}}px system-ui,sans-serif`; ux.textAlign = 'left';
      ux.lineWidth = 3 * K; ux.strokeStyle = 'rgba(0,0,0,.8)'; ux.fillStyle = '#fff';
      ux.strokeText(String(g.v), x + r + 4 * K, y - r); ux.fillText(String(g.v), x + r + 4 * K, y - r); }}
  }});
  ux.textAlign = 'left'; ux.textBaseline = 'alphabetic';
}}
const utf = document.getElementById('ut-filter');
if (utf) utf.querySelectorAll('button').forEach(b => b.onclick = () => {{
  utf.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); utFilter = b.dataset.k; drawUT(); }});
function nearUT(e) {{
  const b = ut.getBoundingClientRect(), x = (e.clientX - b.left) * ut.width / b.width, y = (e.clientY - b.top) * ut.height / b.height;
  let best = null, bd = 18 * K;
  (D.util || []).filter(g => utFilter === 'all' || g.k === utFilter)
    .forEach(g => {{ const d = Math.hypot(g.p[0] - x, g.p[1] - y); if (d < bd) {{ bd = d; best = g; }} }});
  return best;
}}
if (ut) {{
  const tip = document.getElementById('ut-tip'), NAME = {{flash: 'Flash', smoke: 'Smoke', he: 'HE grenade', molotov: 'Molotov'}};
  ut.addEventListener('mousemove', e => {{ const g = nearUT(e); ut.style.cursor = g ? 'pointer' : 'default';
    tip.textContent = g ? `${{NAME[g.k] || g.k}} · round ${{g.r ?? '?'}}${{g.n && g.k !== 'smoke' ? ' · ' + g.n : ''}}` : ''; }});
  ut.addEventListener('click', e => {{ const g = nearUT(e); if (g) rpJump(g.tick); }});
}}
kd.addEventListener('click', e => {{
  const b = kd.getBoundingClientRect(), x = (e.clientX - b.left) * kd.width / b.width, y = (e.clientY - b.top) * kd.height / b.height;
  let best = null, bd = 18 * K;
  [...D.my_kills, ...D.my_deaths].forEach(k => {{ const d = Math.hypot(k.p[0] - x, k.p[1] - y); if (d < bd) {{ bd = d; best = k; }} }});
  if (best) rpJump(best.tick);
}});

function loop(ts) {{
  if (playing) {{ const R = D.rounds[ri]; t += (ts - last) / 1000 * TPS * (boost || parseFloat(speedSel.value));
    if (t >= R.t1) {{
      if (autoChk && autoChk.checked && ri < D.rounds.length - 1) {{ setRound(ri + 1); }}
      else {{ t = R.t1; playing = false; playBtn.textContent = 'Play'; }}
    }}
    scrub.value = t; draw(); deadBuy(); liveScore(); }}
  last = ts; requestAnimationFrame(loop);
}}
playBtn.onclick = () => {{ const R = D.rounds[ri]; if (t >= R.t1) t = R.t0; playing = !playing; playBtn.textContent = playing ? 'Pause' : 'Play'; }};
scrub.oninput = () => {{ t = +scrub.value; draw(); deadBuy(); liveScore(); }};
const pp = document.getElementById('rp-pp');
// click = play / pause; hold the left button (or a finger) on the map = play at 1.5x while held
let boost = null, holdT = null, held = false, wasPlaying = false;
const flashPP = txt => {{ pp.textContent = txt; pp.classList.remove('show', 'hold'); void pp.offsetWidth; pp.classList.add('show'); }};
cv.addEventListener('pointerdown', e => {{
  if (e.button !== 0) return;
  holdT = setTimeout(() => {{
    held = true; wasPlaying = playing; boost = 1.5;
    const R = D.rounds[ri]; if (t >= R.t1) t = R.t0;
    playing = true; playBtn.textContent = 'Pause';
    pp.textContent = '1.5× ▶▶'; pp.classList.remove('show'); pp.classList.add('hold');
  }}, 250);
}});
const release = () => {{
  clearTimeout(holdT); holdT = null;
  if (!held) return;
  boost = null; playing = wasPlaying; playBtn.textContent = playing ? 'Pause' : 'Play'; pp.classList.remove('hold');
  setTimeout(() => {{ held = false; }}, 0);                 // swallow the click that ends the hold
}};
['pointerup', 'pointerleave', 'pointercancel'].forEach(ev => cv.addEventListener(ev, release));
cv.addEventListener('contextmenu', e => {{ if (held) e.preventDefault(); }});
cv.addEventListener('click', () => {{ if (held) return; playBtn.click(); flashPP(playing ? '▶' : '❚❚'); }});
sel.onchange = () => setRound(+sel.value);
document.getElementById('rp-prev').onclick = () => setRound(ri - 1);
document.getElementById('rp-next').onclick = () => setRound(ri + 1);
namesChk.onchange = draw; nadeChk.onchange = draw;
if (layerBtn) layerBtn.onclick = () => {{ layer = 1 - layer; layerBtn.setAttribute('aria-pressed', layer === 1);
  layerBtn.textContent = layer ? 'Upper level' : 'Lower level'; draw(); }};
document.addEventListener('keydown', e => {{ if (e.target.closest('input,select,textarea,[role=tab]')) return;
  const tp = document.getElementById('tab-review'); if (tp && tp.hidden) return;
  if (e.code === 'Space') {{ e.preventDefault(); playBtn.click(); }}
  if (e.code === 'ArrowRight') seek(t + 2 * TPS); if (e.code === 'ArrowLeft') seek(t - 2 * TPS); }});
const firstFlag = D.rounds.findIndex(r => r.flagged.length);
renderScore(); setRound(firstFlag >= 0 ? firstFlag : 0); drawKD(); drawUT(); requestAnimationFrame(loop);
}})();
</script>"""
    parts = dict(replay=replay_html, kd=kd_html, buy=buy_html, script=script_html)
    return parts[part] if part in parts else replay_html + kd_html + script_html


REPLAY_CSS = """
.rp{max-width:760px}
.rp-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px}
.rp-bar select,.rp-bar button{font:inherit;font-size:14px;padding:5px 10px;border-radius:8px;border:1px solid var(--border);
background:var(--surface-2);color:var(--text-primary);cursor:pointer}
.rp-bar button.primary{background:var(--text-primary);color:var(--surface-1);min-width:70px}
.chk{font-size:14px;color:var(--text-secondary)} .clock{margin-left:auto;font-variant-numeric:tabular-nums;font-size:17px;font-weight:600;color:var(--text-primary)}
.rp-time{position:relative;margin-bottom:14px} .rp-time input{width:100%}
.legend .hpb{display:inline-block;width:18px;height:4px;border-radius:2px;background:linear-gradient(90deg,#ff6b5b,#f3c969,#5fe07a);vertical-align:middle;margin-right:4px}
.legend .bm{display:inline-block;width:10px;height:10px;border-radius:50%;border:2px solid #ff3b30;vertical-align:middle;margin-right:4px}
.marks{position:relative;height:10px} .marks i{position:absolute;top:0;width:3px;height:10px;margin-left:-1px;border-radius:2px;cursor:pointer}
.marks .mk{background:var(--text-secondary)} .marks .mk.t{background:var(--series-2)} .marks .mk.ct{background:var(--series-1)} .marks .mf{background:var(--warning);width:7px;height:7px;top:1.5px;margin-left:-3.5px;border-radius:50%;box-shadow:0 0 0 1.5px #0b1322}
.marks .mn{height:6px;top:4px} .marks .mn.smoke{background:#c9d3dd} .marks .mn.flash{background:#fff6b0}
.marks .mb{background:#ff3b30;width:5px;margin-left:-2px} .marks .md{background:var(--series-1);width:5px;margin-left:-2px}
.marks .mx{background:#ff9a2e;width:5px;margin-left:-2px} .marks .mn.he{background:var(--critical)} .marks .mn.molotov{background:var(--series-2)}
.ni{display:inline-block;width:14px;height:14px;border-radius:50%;background:#0a101a;border:2px solid #8fa3b5;position:relative}
.ni::after{content:"";position:absolute;inset:3px;border-radius:2px}
.ni.smoke::after{background:#b9c4cf} .ni.flash::after{background:linear-gradient(#f3d23c 30%,#f4f6f8 30%);left:4.5px;right:4.5px}
.ni.he::after{background:#5e7a3a;border-radius:50%} .ni.molotov::after{background:linear-gradient(#ff8a1f 35%,#7b4a1e 35%)}
.nz{width:12px;height:12px;border-radius:50%;display:inline-block} .nz.smoke{background:#c9d3dd} .nz.molotov{background:var(--series-2);opacity:.8}
.nz.flash{border:2px solid #fff6b0;width:8px;height:8px} .nz.he{border:2px solid var(--critical);width:8px;height:8px}
#rp-canvas,#kd-canvas,#ut-canvas{width:100%;height:auto;border-radius:10px;border:1px solid var(--border);display:block}
#kd-canvas,#rp-canvas{cursor:pointer}
.rp-stage{position:relative}
.rsc{display:flex;flex-wrap:nowrap;align-items:stretch;gap:2px;margin:0 0 12px}
.rc{display:flex;flex-direction:column;align-items:center;gap:3px;flex:1 1 0;min-width:0;max-width:40px;padding:4px 0 3px;border:0;border-top:3px solid #5d6b7a;
 background:rgba(255,255,255,.04);color:#eef3f7;font:inherit;cursor:pointer}
.rc.t{border-top-color:var(--series-2)} .rc.ct{border-top-color:var(--series-1)}
.rc.won{background:rgba(255,255,255,.10)} .rc.lost{opacity:.55}
.rc i{display:flex;align-items:center;justify-content:center;width:18px;height:18px}
.rc i svg,.rc i img{max-width:18px;max-height:18px;display:block} .rc i svg{width:18px;height:18px}
.rc b{font-size:13px;font-weight:700;color:var(--text-secondary);font-variant-numeric:tabular-nums}
.rc.on{outline:2px solid #fff;outline-offset:-2px;opacity:1} .rc:hover{background:rgba(255,255,255,.16);opacity:1}
.rc-half{flex:none;align-self:center;padding:0 8px;font-size:16px;font-weight:700;color:#e6eef4;font-variant-numeric:tabular-nums}
.rc-half.end{margin-left:auto;font-size:22px}
.rp-pp{position:absolute;left:50%;top:50%;width:76px;height:76px;margin:-38px 0 0 -38px;display:grid;place-items:center;
 font-size:28px;color:#fff;background:rgba(8,14,22,.6);border-radius:50%;opacity:0;pointer-events:none}
.rp-pp.show{animation:rpPop .6s ease-out}
.rp-pp.hold{opacity:1;width:auto;height:auto;padding:8px 16px;margin:0;top:16px;left:16px;border-radius:999px;font-size:15px;font-weight:600;
 background:rgba(8,14,22,.8);border:1px solid rgba(255,255,255,.25)}
@keyframes rpPop{0%{opacity:.95;transform:scale(.85)}100%{opacity:0;transform:scale(1.15)}}
.buy{display:flex;flex-direction:column;gap:14px;text-align:left;margin-top:10px}
.bt .bh{display:flex;align-items:center;gap:8px;padding-bottom:6px;margin-bottom:4px;border-bottom:1px solid var(--border);font-size:13px}
.bt .bh b{font-size:14px} .bt .bh span{color:var(--text-secondary)} .bt .bh em{margin-left:auto;font-style:normal;font-variant-numeric:tabular-nums;color:#e6eef4}
.br{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr) 52px 34px 16px 54px;gap:8px;align-items:center;padding:5px 0;font-size:13px;
 border-bottom:1px solid rgba(255,255,255,.04)}
.br .bn,.br .bw{justify-self:start;text-align:left;min-width:0}
.br .bn{color:#e6eef4;max-width:100%;display:flex;flex-direction:column;gap:3px} .br.me .bn{font-weight:700;color:#fff}
.br .bnn{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.br .bhp{display:flex;align-items:center;gap:6px} .br .bhp[hidden]{display:none}
.br .bt-tr{width:64px;height:4px;border-radius:2px;background:rgba(255,255,255,.1);overflow:hidden} .br .bt-tr i{display:block;height:100%;border-radius:2px}
.br .bhp b{font-size:11px;font-weight:600;color:var(--text-secondary);font-variant-numeric:tabular-nums}
.br .bw{display:flex;align-items:center;gap:6px;color:#cfdbe4;max-width:100%}
.br .wi{flex:none;display:inline-flex;width:40px;height:14px;color:#eef3f7} .br .wi.pistol{color:#b7c3ce}
.br .wi svg{width:100%;height:100%;fill:currentColor}
.br .wn{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:12px;color:var(--text-secondary)}
.br .bg{display:flex;gap:1px;justify-content:flex-end} .br .gn{display:inline-flex;width:10px;height:16px} .br .gn svg{width:100%;height:100%}
.br .ba{display:flex;gap:2px}
.br .gi{display:inline-flex;width:16px;height:16px;color:#eef3f7} .br .gi svg{width:100%;height:100%;fill:currentColor}
.br .gi.off{color:rgba(255,255,255,.12)} .br .gi.off img{opacity:.12}
.ni.gimg-on{display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px}
.ni.gimg-on::after{content:none} .ni.gimg-on img{max-width:10px;max-height:11px}
.br .wimg{height:20px;width:auto;max-width:100%;display:block} .br .wimg.pistol{height:16px;opacity:.85}
.br .gimg{height:100%;width:auto;display:block} .br .gn.img{width:auto;height:15px} .br .gi img{height:15px}
.br .be{text-align:right;font-variant-numeric:tabular-nums;color:#e6eef4}
.fl{width:14px;height:14px;border-radius:50%;display:inline-block;background:radial-gradient(#fff 30%,rgba(255,255,255,0) 70%);box-shadow:0 0 0 2px #fff inset}
.br.dead{opacity:.35} .br.dead .bn{text-decoration:line-through}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--text-secondary);margin-top:8px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.dot{width:12px;height:12px;border-radius:50%;display:inline-block} .dot.t{background:var(--series-2)}
.dot.ct,.dot.kill{background:var(--series-1)} .dot.me{background:var(--text-secondary);box-shadow:0 0 0 2px #fff,0 0 0 3px var(--border)}
.xk{width:12px;height:12px;display:inline-block;background:
linear-gradient(45deg,transparent 42%,var(--text-secondary) 42% 58%,transparent 58%),
linear-gradient(-45deg,transparent 42%,var(--text-secondary) 42% 58%,transparent 58%)}
.xk.d{background:linear-gradient(45deg,transparent 40%,var(--series-2) 40% 60%,transparent 60%),
linear-gradient(-45deg,transparent 40%,var(--series-2) 40% 60%,transparent 60%)}
.ln{width:18px;border-top:2px dashed var(--text-secondary);display:inline-block}
.tr{width:18px;border-top:2px solid var(--text-secondary);display:inline-block}
.rw{font:inherit;font-size:12.5px;padding:2px 8px;border-radius:6px;border:1px solid var(--border);background:var(--surface-2);
color:var(--text-primary);cursor:pointer}
"""
