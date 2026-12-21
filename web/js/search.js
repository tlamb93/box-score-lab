import { esc } from './format.js';
import { get, badge, H } from './ui.js';
import { SPORTS } from './sports/index.js';

// Search every team and player in the latest season of each sport.
// The lists load the first time search opens.
const norm = s => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
let items, teamsBy = {};
async function load(manifest) {
  if (items) return items;
  const out = [];
  await Promise.all(manifest.sports.filter(s => SPORTS[s.id]).map(async s => {
    const y = s.seasons[0];
    const [idx, pl] = await Promise.all([get(`data/${s.id}/${y}/index.json`), get(`data/${s.id}/${y}/players.json`).catch(() => ({ players: {} }))]);
    teamsBy[s.id] = idx.teams;
    for (const [t, d] of Object.entries(idx.teams)) {
      if (s.id === 'cfb' && !d.fbs) continue;
      out.push({ k: 't', sport: s.id, y, id: t, name: `${d.city} ${d.name}`, sub: d.conf || '', key: norm(`${d.city} ${d.name} ${t}`), team: t });
    }
    for (const [pid, p] of Object.entries(pl.players || {})) {
      const t = p.teams?.at(-1);
      out.push({ k: 'p', sport: s.id, y, id: pid, name: p.name, sub: [p.pos, t].filter(Boolean).join(' · '), key: norm(p.name), team: t });
    }
  }));
  return (items = out);
}
function rank(q) {
  const words = norm(q).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const scored = [];
  for (const it of items) {
    let sc = 0, ok = true;
    for (const w of words) {
      const i = it.key.indexOf(w);
      if (i < 0) { ok = false; break; }
      sc += i === 0 ? 3 : it.key[i - 1] === ' ' || it.key[i - 1] === '-' ? 2 : 0.5;
    }
    if (!ok) continue;
    if (it.k === 't') sc += 1.5;
    if (it.key === words.join(' ')) sc += 3;
    scored.push([sc, it]);
  }
  return scored.sort((a, b) => b[0] - a[0] || a[1].name.length - b[1].name.length).slice(0, 24).map(x => x[1]);
}

export function initSearch(getManifest) {
  const btn = document.getElementById('sbtn');
  let box;
  const close = () => { box?.remove(); box = null; document.body.classList.remove('srch-open'); };
  const open = async () => {
    if (box) return;
    box = document.createElement('div');
    box.className = 'srch';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-label', 'Search');
    box.innerHTML = `<div class="srch-in"><div class="srch-bar"><input type="search" placeholder="Search teams and players…" aria-label="Search teams and players" autocomplete="off" spellcheck="false"><button class="x" aria-label="Close search">×</button></div><ul class="srch-res" role="listbox"></ul><p class="dim srch-hint">Loading…</p></div>`;
    document.body.append(box);
    document.body.classList.add('srch-open');
    const input = box.querySelector('input'), res = box.querySelector('.srch-res'), hint = box.querySelector('.srch-hint');
    input.focus();
    box.querySelector('.x').onclick = close;
    box.addEventListener('click', e => { if (e.target === box) close(); });
    let sel = 0, list = [];
    const draw = () => {
      list = rank(input.value);
      hint.textContent = input.value.trim() ? (list.length ? '' : 'No matches.') : 'Type a team, city or player name.';
      res.innerHTML = list.map((it, i) => `<li role="option" aria-selected="${i === sel}"><a href="${it.k === 't' ? H.team(it.sport, it.y, it.id) : H.player(it.sport, it.y, it.id)}">${badge(it.team, teamsBy[it.sport], 'sm')}<span class="nm">${esc(it.name)}<small>${esc(it.sub)}</small></span><span class="tag">${esc(SPORTS[it.sport].short || SPORTS[it.sport].name)}${it.k === 't' ? ' team' : ''}</span></a></li>`).join('');
    };
    try { await load(getManifest()); } catch (e) { hint.textContent = 'Couldn’t load the search lists.'; return; }
    draw();
    input.addEventListener('input', () => { sel = 0; draw(); });
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        sel = Math.max(0, Math.min(list.length - 1, sel + (e.key === 'ArrowDown' ? 1 : -1)));
        res.querySelectorAll('li').forEach((li, i) => li.setAttribute('aria-selected', i === sel));
        res.children[sel]?.scrollIntoView({ block: 'nearest' });
      } else if (e.key === 'Enter' && list[sel]) { e.preventDefault(); res.children[sel].querySelector('a').click(); }
    });
    res.addEventListener('click', e => { if (e.target.closest('a')) close(); });
  };
  btn?.addEventListener('click', open);
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && box) close();
    else if (e.key === '/' && !box && !e.target.closest('input,textarea,select')) { e.preventDefault(); open(); }
  });
  addEventListener('hashchange', close);
}
