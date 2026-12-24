/* Collapsible sections.
   Every card with a heading on the game, preview, team, player, leaders and
   compare pages folds up behind its heading. A folded card shows a one-line
   summary instead: a view can supply its own as a <div class="csum"> right
   after the h2; otherwise one is worked out from what the card holds (who
   won more of the stat rows, a percentile bar strip, the top players, the
   last results, the first sentence...). Folded sections are remembered per
   page type, and a button folds or opens them all. */
import { esc } from './format.js';

const VIEWS = new Set(['game', 'preview', 'team', 'player', 'leaders', 'compare']);
const KEY = 'bsl-fold';  // new key: sections now start folded
let shut = {};
try { shut = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(shut)); } catch {} };

const num = s => parseFloat(String(s ?? '').replace('−', '-').replace(/[^0-9.+-]/g, ''));
const txt = el => (el?.textContent || '').replace(/\s+/g, ' ').trim();
// a player cell's name without the team badge in front of it
const who = el => { const a = el?.querySelector('a.who') || el; return [...(a?.childNodes || [])].filter(n => !n.classList?.contains('badge')).map(n => n.textContent).join('').replace(/\s+/g, ' ').trim(); };
const sentence = s => { const m = String(s).match(/^.{20,170}?[.!?](?=\s+[A-Z“"(]|$)/); const x = m ? m[0] : s; return x.length > 170 ? x.slice(0, 167).trimEnd() + '…' : x; };
const pOf = cell => { const pv = cell?.querySelector('.pc .pv'); return pv ? +pv.textContent : null; };
const badgeColor = b => b?.style?.background || 'var(--mute)';

// tiny percentile bar strip: one bar per stat, green above the middle, purple below
export const pbars = ps => `<span class="mbars" aria-hidden="true">${ps.slice(0, 30).map(p => p == null ? '<i class="na"></i>'
  : `<i class="${p < 50 ? 'lo' : 'hi'}" style="--h:${Math.max(8, p)}%;--t:${Math.min(1, Math.abs(p - 50) / 50).toFixed(2)}"></i>`).join('')}</span>`;
// split bar between two sides: how many rows each one won
export const edgeBar = (l, r, nl, nr, cl, cr) => `<span class="edge">${l}<b>${nl}</b><span class="esplit" aria-hidden="true"><i style="flex:${nl || 0.0001};background:${cl}"></i><i style="flex:${nr || 0.0001};background:${cr}"></i></span><b>${nr}</b>${r}</span>`;
// W/L pills, oldest first
export const pills = rs => `<span class="wlp" aria-hidden="true">${rs.map(r => `<i class="${r === 'W' ? 'w' : r === 'L' ? 'l' : r === 'O' ? 'o' : 't'}" title="${r === 'O' ? 'Overtime loss' : ''}">${r}</i>`).join('')}</span>`;
// a game's result letter: W, L, O (overtime or shootout loss, in hockey) or T
export const res = (g, hockey) => g.us > g.them ? 'W' : g.us < g.them ? (hockey && g.ot ? 'O' : 'L') : 'T';
// a small line of points [x, y] with y in 0..1, 0.5 drawn as a middle rule
export function spark(pts, { w = 120, h = 26, color = 'currentColor' } = {}) {
  if (!pts?.length) return '';
  const x0 = pts[0][0], x1 = pts.at(-1)[0] || 1;
  const X = x => ((x - x0) / ((x1 - x0) || 1)) * w, Y = y => (1 - y) * h;
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><line x1="0" x2="${w}" y1="${h / 2}" y2="${h / 2}" class="mid"/><path d="${pts.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('')}" fill="none" stroke="${color}" stroke-width="1.6"/></svg>`;
}

const PRIORITY = ['xGameSc', 'GameSc', 'EPA', 'Total EPA', 'EPA/play', 'EPA/Play', 'PTS', 'P'];

function summarize(sec) {
  const own = sec.querySelector(':scope > .csum');
  if (own) return own.innerHTML;
  const table = sec.querySelector('table:not(.sthc)');
  // two teams side by side: who had the better percentile on more rows
  if (table?.classList.contains('cmp') && !table.classList.contains('one') && !table.classList.contains('pbuild')) {
    const ths = table.tHead?.rows[0]?.cells;
    if (ths?.length === 3) {
      const rows = [...table.tBodies[0].rows];
      let nl = 0, nr = 0, gap = null;
      if (table.classList.contains('vs2')) {
        rows.forEach(r => { if (r.cells[1].classList.contains('win')) nl++; else if (r.cells[2].classList.contains('win')) nr++; });
        return edgeBar(`<span class="enm">${esc(txt(ths[1]))}</span>`, `<span class="enm">${esc(txt(ths[2]))}</span>`, nl, nr, 'var(--c1,#2563eb)', 'var(--c2,#9aa5b5)') + ` <span class="dim">better in ${nl} and ${nr} of ${rows.length} stats</span>`;
      }
      rows.forEach(r => {
        const a = pOf(r.cells[1]), b = pOf(r.cells[2]);
        if (a == null || b == null) return;
        if (a - b >= 5) nl++; else if (b - a >= 5) nr++;
        if (!gap || Math.abs(a - b) > gap.d) gap = { d: Math.abs(a - b), label: txt(r.cells[0]), side: a > b ? 1 : 2 };
      });
      const bl = ths[1].querySelector('.badge'), br = ths[2].querySelector('.badge');
      if (nl + nr) return edgeBar(bl?.outerHTML || '', br?.outerHTML || '', nl, nr, badgeColor(bl), badgeColor(br)) +
        ` <span class="dim">stats won</span>` + (gap ? ` <span class="dim">· Biggest gap: ${esc(gap.label)} (${esc((gap.side === 1 ? bl : br)?.textContent || '')})</span>` : '');
    }
  }
  // one team, ranked: a percentile strip plus best and worst
  if (table?.classList.contains('one')) {
    const rows = [...table.tBodies[0].rows].map(r => ({ label: txt(r.cells[0]), p: pOf(r.cells[1]), rank: txt(r.querySelector('.rank')) }));
    const ok = rows.filter(r => r.p != null).sort((x, y) => y.p - x.p);
    if (ok.length) return pbars(rows.map(r => r.p)) + ` <span class="dim">Best: ${esc(ok[0].label)} ${esc(ok[0].rank)}${ok.length > 1 ? ` · ${ok.at(-1).p >= 50 ? 'Lowest' : 'Worst'}: ${esc(ok.at(-1).label)} ${esc(ok.at(-1).rank)}` : ''}</span>`;
  }
  if (table?.classList.contains('pt')) {
    const heads = [...(table.tHead?.rows[0]?.cells || [])].map(txt);
    const body = [...table.tBodies[0].rows].filter(r => !r.classList.contains('tot'));
    const ci = PRIORITY.map(l => heads.indexOf(l)).find(i => i > 0);
    const players = body.length && body[0].cells[0].querySelector('a.who[href*="-p-"]');
    // a box score or roster: the top three by the headline stat
    if (players && ci) {
      const top = body.map(r => ({ n: who(r.cells[0]), v: num(txt(r.cells[ci].querySelector('.v') || r.cells[ci])), s: txt(r.cells[ci].querySelector('.v') || r.cells[ci]) }))
        .filter(x => !Number.isNaN(x.v)).sort((x, y) => y.v - x.v).slice(0, 3);
      if (top.length) return `<span class="dim">${esc(heads[ci])} leaders:</span> ${top.map(x => `<b>${esc(x.n)}</b> ${esc(x.s)}`).join(' · ')}`;
    }
    // a player's game log: the headline stat game by game, then season averages
    const tot = table.querySelector('tr.tot');
    if (tot && ci) {
      const ps = body.map(r => pOf(r.cells[ci]));
      const show = heads.map((h, i) => [h, i]).filter(([h, i]) => i > 0 && !/^(MIN|TOI|Comp\/Att)$/.test(h)).slice(0, 4);
      return pbars(ps) + ` <span class="dim">${esc(heads[ci])} by game · ${esc(txt(tot.cells[0]))}:</span> ${show.map(([h, i]) => `${esc(h)} <b>${esc(txt(tot.cells[i]))}</b>`).join(' · ')}`;
    }
    // a team's schedule: record and the last ten results
    const res = body.map(r => r.querySelector('b.ok,b.no')).filter(Boolean).map(b => b.classList.contains('ok') ? 'W' : 'L');
    if (res.length >= 2) {
      const w = res.filter(r => r === 'W').length;
      return `<b>${w}-${res.length - w}</b> ${pills(res.slice(-10))} <span class="dim">last ${Math.min(10, res.length)}</span>`;
    }
  }
  const plays = sec.querySelector('ol.plays li');
  if (plays) return `<b>${esc(txt(plays.querySelector('.ph b')))}</b> ${esc(sentence(txt(plays.querySelector('p'))))}`;
  const nb = sec.querySelectorAll('ul.nb li');
  if (nb.length) return `<b>${nb.length} mark${nb.length > 1 ? 's' : ''}</b> <span class="dim">${[...nb].slice(0, 2).map(li => esc(txt(li.querySelector('span')))).join(' · ')}</span>`;
  const lg = [...sec.querySelectorAll('.lg > div')];
  if (lg.length) return lg.slice(0, 3).map(d => { const li = d.querySelector('li'); return `<span class="dim">${esc(txt(d.querySelector('h3')))}:</span> <b>${esc(who(li?.querySelector('a')))}</b> ${esc(txt(li?.querySelector('b')))}`; }).join(' · ');
  const kp = sec.querySelectorAll('ul.kp');
  if (kp.length) return [...kp].map(u => [...u.querySelectorAll('li > a')].slice(0, 3).map(a => `<b>${esc(txt(a))}</b>`).join(', ')).join(' <span class="dim">·</span> ');
  const mu = sec.querySelectorAll('.sw > div');
  if (mu.length && sec.querySelector('ul.mu')) return [...mu].map(d => `<span class="dim">${esc(txt(d.querySelector('h3')))}:</span> ${[...d.querySelectorAll(':scope > ul.mu > li > a.who')].slice(0, 3).map(a => esc(txt(a))).join(', ')}`).join(' · ');
  const lede = sec.querySelector('.lede');
  if (lede) return esc(sentence(txt(lede)));
  // a splits table: name its rows
  if (table?.tBodies[0]) return `<span class="dim">${[...table.tBodies[0].rows].slice(0, 6).map(r => esc(txt(r.cells[0]))).join(' · ')}</span>`;
  return '';
}

function set(sec, closed) {
  sec.classList.toggle('shut', closed);
  sec.querySelector(':scope > h2 > .ctog')?.setAttribute('aria-expanded', String(!closed));
}

let current = null;
export function collapsibles(root, view) {
  if (view) current = view;
  if (!VIEWS.has(current)) return;
  const cards = [...root.querySelectorAll('section.card')].filter(s => s.querySelector(':scope > h2'));
  cards.forEach((sec, i) => {
    if (sec.dataset.cl) return;
    sec.dataset.cl = '1';
    const h2 = sec.querySelector(':scope > h2');
    const key = `${current}:${sec.id || txt(h2).slice(0, 40)}`;
    sec.dataset.ck = key;
    const html = summarize(sec);
    let sum = sec.querySelector(':scope > .csum');
    if (!sum) { sum = document.createElement('div'); sum.className = 'csum'; }
    h2.after(sum);
    sum.innerHTML = html || '<span class="dim">Tap to show</span>';
    const btn = document.createElement('button');
    btn.className = 'ctog';
    btn.type = 'button';
    btn.setAttribute('aria-label', `Show or hide ${txt(h2)}`);
    h2.classList.add('ch');
    h2.append(btn);
    const flip = () => { const c = !sec.classList.contains('shut'); set(sec, c); shut[key] = c ? 1 : 0; save(); allLabel(); };
    h2.addEventListener('click', e => { if (!e.target.closest('a')) flip(); });
    sum.addEventListener('click', e => { if (!e.target.closest('a')) flip(); });
    set(sec, key in shut ? !!shut[key] : true);  // folded until the reader opens it
  });
  // fold / open everything
  if (cards.length >= 2 && !root.querySelector('.callbtn')) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'callbtn';
    b.addEventListener('click', () => {
      const all = [...root.querySelectorAll('section.card[data-ck]')];
      const close = all.some(s => !s.classList.contains('shut'));
      all.forEach(s => { set(s, close); shut[s.dataset.ck] = close ? 1 : 0; });
      save(); allLabel();
    });
    const nav = root.querySelector('.jump.sticky');
    if (nav) nav.append(b);
    else { const bar = document.createElement('div'); bar.className = 'cbar'; bar.append(b); cards[0].before(bar); }
  }
  allLabel();
}
function allLabel() {
  const b = document.querySelector('.callbtn');
  if (!b) return;
  const open = [...document.querySelectorAll('section.card[data-ck]')].some(s => !s.classList.contains('shut'));
  b.textContent = open ? 'Collapse all' : 'Expand all';
  b.setAttribute('aria-pressed', String(!open));
}
// a section link opens its section first
document.addEventListener('click', e => {
  const l = e.target.closest('[data-j]');
  const s = l && document.getElementById(l.getAttribute('href').slice(1));
  if (s?.classList.contains('shut')) { set(s, false); shut[s.dataset.ck] = 0; save(); allLabel(); }
}, true);
