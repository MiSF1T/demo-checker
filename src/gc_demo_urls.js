#!/usr/bin/env node
// Turn match share codes into demo download URLs via the CS2 Game Coordinator.
// The Steam Web API only gives share codes; the demo URL has to come from the GC,
// which needs a logged-in Steam account "playing" CS2 (app 730).
//
//   node gc_demo_urls.js codes.txt          (codes.txt: one CSGO-xxxxx-... per line)
// Credentials: env STEAM_BOT_USER / STEAM_BOT_PASS (get_latest.py sets these from config.json).
// Results are appended to demo_urls.jsonl (UTF-8).
//
// The first login asks for your Steam Guard code; after that a login token is kept in
// cache/steam_login_<user>.token so you are not asked again.
// Use a secondary account if you can: logging in here while you are playing CS2 on the
// same account will kick your game session.
const fs = require('fs');
const path = require('path');
const SteamUser = require('steam-user');
const GlobalOffensive = require('globaloffensive');

const file = process.argv[2] || 'sharecodes.txt';
const OUT = 'demo_urls.jsonl';
const done = new Set(fs.existsSync(OUT)
  ? fs.readFileSync(OUT, 'utf8').split('\n').filter(Boolean)
      .map(l => { try { return JSON.parse(l).sharecode; } catch { return null; } })
  : []);
const codes = [...new Set(fs.readFileSync(file, 'utf8').split(/\s+/)
  .filter(c => c.startsWith('CSGO-') && !done.has(c)))];

if (!codes.length) { console.error('nothing new to look up'); process.exit(0); }
const userName = process.env.STEAM_BOT_USER;
if (!userName) { console.error('set STEAM_BOT_USER (and STEAM_BOT_PASS for the first login)'); process.exit(1); }

fs.mkdirSync('cache', { recursive: true });
const tokenFile = path.join('cache', `steam_login_${userName.toLowerCase()}.token`);
const user = new SteamUser({ autoRelogin: false, renewRefreshTokens: true });
const cs = new GlobalOffensive(user);

user.on('refreshToken', t => fs.writeFileSync(tokenFile, t));

function findDemoUrl(match) {
  const stats = match.roundstatsall || (match.roundstats_legacy ? [match.roundstats_legacy] : []);
  for (let i = stats.length - 1; i >= 0; i--) {
    if (stats[i] && typeof stats[i].map === 'string' && stats[i].map.startsWith('http')) return stats[i].map;
  }
  return null;
}

// who queued together: the reservation lists every player's account id with a parallel party id
function findParties(match) {
  const stats = match.roundstatsall || (match.roundstats_legacy ? [match.roundstats_legacy] : []);
  for (const s of stats) {
    const r = s && s.reservation;
    const acc = r && (r.account_ids || r.accountIds), party = r && (r.party_ids || r.partyIds);
    if (acc && party && acc.length && acc.length === party.length) {
      const out = {};
      acc.forEach((a, i) => { out[(76561197960265728n + BigInt(a)).toString()] = Number(party[i]); });
      return out;
    }
  }
  return null;
}

function lookup(code) {
  return new Promise(resolve => {
    const timer = setTimeout(() => { cs.removeListener('matchList', onList); resolve({ sharecode: code, error: 'timeout' }); }, 25000);
    function onList(matches) {
      clearTimeout(timer);
      cs.removeListener('matchList', onList);
      const m = matches && matches[0];
      if (!m) return resolve({ sharecode: code, error: 'no match data (too old, or not a Valve match)' });
      resolve({ sharecode: code, matchid: String(m.matchid), matchtime: m.matchtime, url: findDemoUrl(m), parties: findParties(m) });
    }
    cs.on('matchList', onList);
    cs.requestGame(code);
  });
}

let triedToken = false;
user.on('error', e => {
  if (triedToken && fs.existsSync(tokenFile) && /InvalidPassword|AccessDenied|Expired|Revoked/i.test(String(e.message))) {
    fs.unlinkSync(tokenFile);
    console.error('saved login expired; run again to log in with your password');
  } else {
    console.error('steam error:', e.message);
  }
  process.exit(1);
});
user.on('loggedOn', () => { console.error('logged in, starting CS2 session (Game Coordinator)...'); user.gamesPlayed([730]); });

let started = false;
cs.on('connectedToGC', async () => {
  if (started) return; started = true;
  for (const code of codes) {
    const res = await lookup(code);
    if (res.url) {
      fs.appendFileSync(OUT, JSON.stringify(res) + '\n', 'utf8');
      console.error(`ok  ${code}`);
    } else {
      console.error(`--  ${code}: ${res.error || 'no demo url (the demo has probably expired)'}`);
    }
    await new Promise(r => setTimeout(r, 1500));
  }
  user.gamesPlayed([]); user.logOff();
  setTimeout(() => process.exit(0), 1000);
});

setTimeout(() => { console.error('timed out waiting for the Game Coordinator'); process.exit(1); }, 180000).unref();

if (fs.existsSync(tokenFile)) {
  triedToken = true;
  user.logOn({ refreshToken: fs.readFileSync(tokenFile, 'utf8').trim() });
} else {
  if (!process.env.STEAM_BOT_PASS) { console.error('first login needs STEAM_BOT_PASS'); process.exit(1); }
  user.logOn({ accountName: userName, password: process.env.STEAM_BOT_PASS });
}
