const sign = (x, d) => (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x).toFixed(d);

export function fmt(v, f) {
  if (v === null || v === undefined || Number.isNaN(v)) return '–';
  switch (f) {
    case 'text': return String(v);
    case 'epa': return sign(v, 2);
    case 'signed1': return sign(v, 1);
    case 'pct': return Math.round(v * 100) + '%';
    case 'pct0': return Math.round(v * 100) + '%';
    case 'pct1': return (v * 100).toFixed(1) + '%';
    case 'signedpct1': return sign(v, 1) + '%';
    case 'num1': return v.toFixed(1);
    case 'signed0': return sign(v, 0);
    case 'signed2': return sign(v, 2);
    case 'sv': return v >= 1 ? '1.000' : v.toFixed(3).replace(/^0/, '');
    case 'toi': { const m = Math.floor(v), s = Math.round((v - m) * 60); return s === 60 ? `${m + 1}:00` : `${m}:${String(s).padStart(2, '0')}`; }
    case 'num2': return v.toFixed(2);
    case 'int': return String(Math.round(v));
    case 'sec': return v.toFixed(2) + 's';
    case 'fieldpos': { const y = Math.round(v); return y === 50 ? 'Midfield' : y < 50 ? `Own ${y}` : `Opp ${100 - y}`; }
    default: return String(v);
  }
}

export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const ord = n => n + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');

// A value chip shaded by percentile: purple below the median, green above,
// deeper the further from 50. `meta` feeds the tap-to-explain popover:
// {label, med, n, pool, rank, of}.
export function chip(cell, f, meta) {
  const p = cell?.p;
  const text = esc(fmt(cell?.v, f));
  const m = meta || {};
  const med = cell?.m ?? m.med;
  const n = cell?.n ?? m.n;
  const data = m.label ? ` data-l="${esc(m.label)}" data-f="${esc(f)}" data-v="${esc(cell?.v ?? '')}"${p != null ? ` data-p="${p}"` : ''}${med != null ? ` data-m="${med}"` : ''}${n ? ` data-n="${n}"` : ''}${m.pool ? ` data-pool="${esc(m.pool)}"` : ''}${cell?.rank ? ` data-r="${cell.rank}" data-of="${esc(m.of ?? '')}"` : ''} tabindex="0" role="button"` : '';
  if (p === null || p === undefined) return `<span class="pc na"${data}><span class="v">${text}</span></span>`;
  const t = Math.min(1, Math.abs(p - 50) / 50).toFixed(2);
  return `<span class="pc ${p < 50 ? 'lo' : 'hi'}" style="--t:${t}"${data}><i></i><span class="v">${text}</span><span class="pv">${p}</span></span>`;
}

// "Updated 11:37 AM", "Updated yesterday 4:05 PM", "Updated Dec 18, 4:05 PM" in the viewer's time zone.
export function updatedText(iso) {
  if (!iso) return '';
  const d = new Date(iso.length <= 17 ? iso.replace('Z', ':00Z') : iso);
  if (Number.isNaN(+d)) return '';
  const now = new Date();
  const t = d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  const day = x => x.toDateString();
  const y = new Date(now); y.setDate(now.getDate() - 1);
  if (day(d) === day(now)) {
    const min = Math.round((now - d) / 60000);
    return `Updated ${t}${min < 60 ? ` (${Math.max(1, min)} min ago)` : min < 360 ? ` (${Math.round(min / 60)} hr ago)` : ''}`;
  }
  if (day(d) === day(y)) return `Updated yesterday ${t}`;
  return `Updated ${d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}, ${t}`;
}

// "Jayson Tatum" -> "J. Tatum" for tight leader lists; keeps suffixes ("Jr.", "III").
export function shortName(n) {
  const s = String(n ?? '').trim();
  if (s.length <= 15) return s;
  const parts = s.split(/\s+/);
  if (parts.length < 2) return s;
  return `${parts[0][0]}. ${parts.slice(1).join(' ')}`;
}
