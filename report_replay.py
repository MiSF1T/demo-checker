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
<p class="desc">Top-down replay of every round, 8 frames per second. Your dot has the white ring and view cone.
Markers under the timeline: kills (grey), your hesitations/freezes (amber) and your grenades (small, coloured).
Grenades fly along their real path (dashed line in the thrower's team colour) with an icon for each type; smokes become a grey cloud and fires burn for their duration, flashes and HEs pop briefly. {src}</p>
<div class="rp">
 <div class="rp-bar">
  <select id="rp-round" aria-label="Round"></select>
  <button type="button" id="rp-prev" aria-label="Previous round">◀</button>
  <button type="button" id="rp-play" class="primary">Play</button>
  <button type="button" id="rp-next" aria-label="Next round">▶</button>
  <select id="rp-speed" aria-label="Speed"><option value="0.5">0.5×</option><option value="1" selected>1×</option>
   <option value="2">2×</option><option value="4">4×</option></select>
  <label class="chk"><input type="checkbox" id="rp-names" checked> names</label>
  <label class="chk"><input type="checkbox" id="rp-nades" checked> grenades</label>
  {layer_btn}
  <span id="rp-clock" class="clock">0:00</span>
 </div>
 <div class="rp-time"><input type="range" id="rp-scrub" min="0" max="1" step="1" value="0" aria-label="Round time">
  <div id="rp-marks" class="marks"></div></div>
 <canvas id="rp-canvas" width="1024" height="1024" role="img" aria-label="Top-down replay of the selected round"></canvas>
 <div class="legend">
  <span><i class="dot t"></i>T</span><span><i class="dot ct"></i>CT</span>
  <span><i class="dot me"></i>You (with view cone)</span><span><i class="xk"></i>death</span>
  <span><i class="ln"></i>kill line</span><span><i class="tr"></i>your shot</span>
  <span><i class="ni smoke"></i>smoke</span><span><i class="ni flash"></i>flash</span>
  <span><i class="ni he"></i>HE</span><span><i class="ni molotov"></i>molotov</span>
  <span><i class="ln"></i>grenade flight (team colour)</span>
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
  R.kills.forEach(k => add(k.tick, 'mk', (D.players[k.a]?.name ?? '?') + ' killed ' + (D.players[k.v]?.name ?? '?')));
  R.flagged.forEach(f => add(f.tick, 'mf', f.kind + (f.ms != null ? ' ' + f.ms + ' ms' : '')));
  (R.nades || []).filter(g => g.me).forEach(g => add(g.t, 'mn ' + g.k, 'your ' + g.k));
  draw();
}}
function seek(tick) {{ const R = D.rounds[ri]; t = Math.max(R.t0, Math.min(R.t1, tick)); scrub.value = t; draw(); }}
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
  const u = s / 10;
  if (k === 'smoke') {{                       // grey canister with vent band
    rr(c, -2.6 * u, -3.6 * u, 5.2 * u, 7.6 * u, 1.2 * u); c.fillStyle = '#b9c4cf'; c.fill();
    c.fillStyle = '#6d7a87'; c.fillRect(-2.6 * u, -1.2 * u, 5.2 * u, 1.4 * u);
    c.fillStyle = '#8c98a4'; c.fillRect(-1.4 * u, -4.8 * u, 2.8 * u, 1.3 * u);
  }} else if (k === 'flash') {{                // white canister, yellow cap, spark
    rr(c, -2.3 * u, -2.8 * u, 4.6 * u, 6.8 * u, 1 * u); c.fillStyle = '#f4f6f8'; c.fill();
    c.fillStyle = '#f3d23c'; c.fillRect(-2.3 * u, -2.8 * u, 4.6 * u, 1.6 * u);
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
    const dx = Math.cos(a), dy = -Math.sin(a);
    if (me) {{ cx.fillStyle = imgs[0] ? 'rgba(255,255,255,0.16)' : 'rgba(128,128,128,0.22)'; cx.beginPath(); cx.moveTo(x, y);
      cx.arc(x, y, 90 * K, -a - 0.78, -a + 0.78); cx.closePath(); cx.fill(); now.me = [x, y, dx, dy]; }}
    cx.strokeStyle = col; cx.lineWidth = 2.5 * K; cx.beginPath(); cx.moveTo(x, y);
    cx.lineTo(x + dx * (me ? 22 : 15) * K, y + dy * (me ? 22 : 15) * K); cx.stroke();
    const r = (me ? 9 : 7) * K;
    cx.beginPath(); cx.arc(x, y, r + (me ? 3 : 2) * K, 0, 7); cx.fillStyle = me ? (imgs[0] ? '#ffffff' : css('--text-primary')) : ring; cx.fill();
    cx.beginPath(); cx.arc(x, y, r, 0, 7); cx.fillStyle = col; cx.fill();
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
  const secs = Math.max(0, (t - R.freeze_end) / TPS), post = t > R.end;
  clock.textContent = (post ? 'round over · ' : '') + Math.floor(secs / 60) + ':' + String(Math.floor(secs % 60)).padStart(2, '0')
    + `   T ${{alive[2]}} v ${{alive[3]}} CT`;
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
  if (playing) {{ const R = D.rounds[ri]; t += (ts - last) / 1000 * TPS * parseFloat(speedSel.value);
    if (t >= R.t1) {{ t = R.t1; playing = false; playBtn.textContent = 'Play'; }}
    scrub.value = t; draw(); }}
  last = ts; requestAnimationFrame(loop);
}}
playBtn.onclick = () => {{ const R = D.rounds[ri]; if (t >= R.t1) t = R.t0; playing = !playing; playBtn.textContent = playing ? 'Pause' : 'Play'; }};
scrub.oninput = () => {{ t = +scrub.value; draw(); }};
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
setRound(firstFlag >= 0 ? firstFlag : 0); drawKD(); drawUT(); requestAnimationFrame(loop);
}})();
</script>"""
    parts = dict(replay=replay_html, kd=kd_html, script=script_html)
    return parts[part] if part in parts else replay_html + kd_html + script_html


REPLAY_CSS = """
.rp{max-width:760px}
.rp-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px}
.rp-bar select,.rp-bar button{font:inherit;font-size:14px;padding:5px 10px;border-radius:8px;border:1px solid var(--border);
background:var(--surface-2);color:var(--text-primary);cursor:pointer}
.rp-bar button.primary{background:var(--text-primary);color:var(--surface-1);min-width:70px}
.chk{font-size:14px;color:var(--text-secondary)} .clock{margin-left:auto;font-variant-numeric:tabular-nums;font-size:14px}
.rp-time{position:relative;margin-bottom:14px} .rp-time input{width:100%}
.marks{position:relative;height:10px} .marks i{position:absolute;top:0;width:3px;height:10px;margin-left:-1px;border-radius:2px;cursor:pointer}
.marks .mk{background:var(--text-secondary)} .marks .mf{background:var(--warning);width:5px;margin-left:-2px}
.marks .mn{height:6px;top:4px} .marks .mn.smoke{background:#c9d3dd} .marks .mn.flash{background:#fff6b0}
.marks .mn.he{background:var(--critical)} .marks .mn.molotov{background:var(--series-2)}
.ni{display:inline-block;width:14px;height:14px;border-radius:50%;background:#0a101a;border:2px solid #8fa3b5;position:relative}
.ni::after{content:"";position:absolute;inset:3px;border-radius:2px}
.ni.smoke::after{background:#b9c4cf} .ni.flash::after{background:linear-gradient(#f3d23c 30%,#f4f6f8 30%)}
.ni.he::after{background:#5e7a3a;border-radius:50%} .ni.molotov::after{background:linear-gradient(#ff8a1f 35%,#7b4a1e 35%)}
.nz{width:12px;height:12px;border-radius:50%;display:inline-block} .nz.smoke{background:#c9d3dd} .nz.molotov{background:var(--series-2);opacity:.8}
.nz.flash{border:2px solid #fff6b0;width:8px;height:8px} .nz.he{border:2px solid var(--critical);width:8px;height:8px}
#rp-canvas,#kd-canvas,#ut-canvas{width:100%;height:auto;border-radius:10px;border:1px solid var(--border);display:block}
#kd-canvas{cursor:pointer}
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
