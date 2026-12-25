/* NFL previews: roof and weather for the header, and the "Scheme & Strategy"
   section (scheme.json, from pipeline/sports/nfl/scheme.py). */
import { esc, fmt, chip, ord } from '../format.js';
import { badge, H } from '../ui.js';

const ROOFS = { outdoors: 'Outdoors', dome: 'Dome', canopy: 'Partial dome', retractable: 'Partial dome' };
const pct = x => Math.round(100 * x) + '%';

export function weatherStrip(env) {
  if (!env?.roof) return '';
  const r = env.roof, w = env.wx, inside = r.kind === 'dome';
  const [shut, of] = r.closed || [];
  const roof = r.kind === 'canopy' ? 'fixed roof, open sides' : r.kind === 'retractable' ? `retractable roof${of ? `, closed for ${shut} of ${of} games there this season` : ''}` : inside ? 'weather is not a factor' : '';
  const bits = [];
  if (w && !inside) {
    if (w.temp != null) bits.push(`<b>${w.temp}°F</b>${w.feels != null && w.temp - w.feels >= 3 ? ` (feels like ${w.feels}°)` : ''}`);
    if (w.sky) bits.push(esc(w.sky));
    if (w.wind != null) bits.push(w.wind < 3 && w.gust < 10 ? 'Calm wind' : `Wind ${w.wind} mph${w.gust >= w.wind + 5 ? `, gusts to ${w.gust}` : ''}`);
    if (w.precip != null) bits.push(w.precip < 5 ? 'No rain or snow expected' : `${w.precip}% chance of ${esc(w.type)}`);
  }
  const lead = r.kind === 'retractable' && bits.length ? 'Outside: ' : '';
  return `<div class="wx"><p><span class="roof">${ROOFS[r.kind]}</span>${roof ? ` <span>${esc(roof)}</span>` : ''}</p>
    ${bits.length ? `<p>${lead}${bits.join(' · ')}</p>` : inside ? '' : '<p>The forecast appears about 10 days before kickoff.</p>'}
    ${bits.length ? `<p class="wxn">Forecast for kickoff, updated ${esc(new Date(env.at).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }))}${w.wind == null ? '. Wind and rain chances appear about a week out' : ''}</p>` : ''}</div>`;
}

// percentage bars, with a tick at the league average
const bars = (rows, extra) => `<ul class="mix">${rows.map(r => `<li><span class="ml">${esc(r.l)}</span><b>${pct(r.v)}</b>
  <span class="mb" aria-hidden="true"><i style="width:${Math.min(100, 100 * r.v).toFixed(1)}%"></i>${r.lg != null ? `<u style="left:${Math.min(100, 100 * r.lg).toFixed(1)}%"></u>` : ''}</span>
  <small>${r.lg != null ? `League ${pct(r.lg)}` : ''}${extra ? extra(r) : ''}</small></li>`).join('')}</ul>`;

export function schemeCard(D, a, h, T, sport) {
  const A = D?.teams?.[a], B = D?.teams?.[h];
  if (!A || !B) return '';
  const both = (title, body, note = '') => { const x = [a, h].map(t => [t, body(D.teams[t], t)]); return x.some(([, y]) => y) ? `<h3 class="sct">${esc(title)}</h3>
    <div class="two">${x.map(([t, y]) => `<div><h4 class="sh">${badge(t, T, 'sm')} ${esc(T[t]?.name)}</h4>${y || '<p class="dim">Not available yet.</p>'}</div>`).join('')}</div>${note ? `<p class="note">${note}</p>` : ''}` : ''; };
  // both teams' tendencies side by side, with the league average
  const table = (get, ranked) => { const x = get(A) || [], y = get(B) || [];
    const cell = (r, f) => r ? `${ranked && r.p != null ? chip({ v: r.v, p: r.p }, f) : `<b>${esc(fmt(r.v, f))}</b>`}<span class="rank">${ord(r.r)}</span>${r.of ? `<br><small class="dim">${r.of[0]} of ${r.of[1]}</small>` : ''}` : '–';
    const rows = (x.length >= y.length ? x : y).map(r => r.k);
    return `<div class="scroll"><table class="cmp sch"><thead><tr><th class="lbl"></th><th>${badge(a, T)}</th><th>${badge(h, T)}</th><th class="dim">League</th></tr></thead><tbody>
      ${rows.map(k => { const p = x.find(r => r.k === k), q = y.find(r => r.k === k), r = p || q; return `<tr><td class="lbl">${esc(r.l)}</td><td>${cell(p, r.f)}</td><td>${cell(q, r.f)}</td><td class="dim">${esc(fmt(r.lg, r.f))}</td></tr>`; }).join('')}</tbody></table></div>`; };
  const year = D.src.year, old = year !== D.season;
  const warn = x => x.new_coach ? `<p class="warnx">New head coach since ${year}, so this may have changed a lot.</p>` : '';

  const fourth = x => { const f = x.fourth; if (!f) return '';
    return `<p class="lede"><b>${esc(f.coach)}</b><br>Aggressiveness: <b>${esc(f.style)}</b><br>Decision quality: <b>${esc(f.grade)}</b></p>
      <p>Converted ${f.conv[0]} of ${f.conv[1]} tries.${f.worst ? ` Costliest call: ${esc(f.worst.text)}, <a href="${H.game(sport, f.worst.game)}">Week ${f.worst.week} vs. ${esc(f.worst.opp)}</a> (−${f.worst.lost.toFixed(1)} expected points).` : ''}</p>`; };
  const cover = x => { const d = x.def; return d.types ? `${warn(x)}<h5>Man or zone</h5>${bars(d.split)}<h5>Specific coverages</h5>${bars(d.types.filter(r => r.v >= .005))}` : ''; };
  const top = t => { const x = D.teams[t], p = x.off.forms?.[0], b = x.def.rows.find(r => r.k === 'blitz'), f = x.fourth;
    return `<span class="ci">${badge(t, T, 'sm')} ${[p && `<b>${pct(p.v)}</b> ${esc(p.l.toLowerCase())}`, b && `blitz <b>${pct(b.v)}</b>`, f && `4th downs: <b>${esc(f.style.toLowerCase())}</b>`].filter(Boolean).join(' <span class="dim">·</span> ')}</span>`; };

  return `<section class="card" id="scheme"><h2>Scheme &amp; Strategy</h2><div class="csum">${top(a)}${top(h)}</div>
    ${both('Offensive identity', x => `<p class="lede">${esc(x.off.text)}</p>`)}
    ${table(x => x.off.rows)}
    ${both(`Offensive personnel${old ? `, ${year} season` : ''}`, x => x.off.pers && warn(x) + bars(x.off.pers))}
    ${A.off.field.length ? `<h5>Players on the field per snap, ${D.season}</h5>${table(x => x.off.field)}` : ''}
    ${both('Offensive formations', x => x.off.forms && bars(x.off.forms, r => ` · passes ${pct(r.pass)} · ${fmt(r.epa, 'epa')} EPA/play`))}
    ${both('Coach on 4th down', fourth)}
    ${table(x => x.fourth?.rows, true)}
    ${both(`Defensive coverage${old ? `, ${year} season` : ''}`, cover)}
    <h3 class="sct">Pressure and the box</h3>${table(x => x.def.rows)}
    <details class="howto"><summary><span aria-hidden="true">ⓘ</span> How to read this</summary>
    <p class="note">Ranks count from the highest number in the league, not the best, except the shaded 4th-down rows, where 1st is best. The tick on each bar is the league average. Personnel names give running backs, then tight ends: 11 is one back and one tight end. Formations, motion, play action, blitzes and boxes are charted by FTN (FTN Data via nflverse, CC-BY-SA 4.0), through Week ${esc(D.src?.through)}.</p>
    <p class="note">4th downs cover the current head coach's games with this team this season, leaving out the last five minutes, overtime, the last minute of the first half, and games already decided (win chance under 5% or over 95%). Aggressiveness compares how often the coach goes for it with how often the league does at the same distance and part of the field. Decision quality is the expected points lost against this app's 4th-down model, which knows distance and field position but not the score, the weather or the kicker. "Clearly" means going for it is worth at least 0.3 points more than kicking. One season is a small sample.</p>
    <p class="note">Personnel groupings and coverages come from nflverse participation data.${old ? ` It is only published once a season ends, so those bars are from ${year}; everything else here is from ${D.season}. Players on the field per snap comes from this season's snap counts, and shows whether a team has moved toward more receivers, tight ends or backs.` : ''} Some snaps swap a receiver for an extra lineman.</p></details>
  </section>`;
}
