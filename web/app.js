const API_URL = './latest.json';
let allSignals = [];
const $ = (id) => document.getElementById(id);
function render(filter='ALL') {
  const rows = allSignals.filter(s => filter === 'ALL' || s.hunter === filter);
  $('signals').innerHTML = rows.length ? rows.map(s => `<article class="signal"><div class="top"><div><div class="symbol">${escapeHtml(s.asset?.symbol || 'UNKNOWN')} <span class="tag">${escapeHtml(s.hunter)}</span></div><div class="muted">${escapeHtml(s.asset?.market || '')} · ${escapeHtml(s.asset?.source || '')}</div></div><div class="score">${Number(s.opportunity_score)||0}<small>/100</small></div></div><div class="bars"><div class="bar">RISK<b>${Number(s.risk_score)||0}/100</b></div><div class="bar">SECURITY<b>${s.security_score == null ? 'UNKNOWN' : `${s.security_score}/100`}</b></div><div class="bar">CONFIDENCE<b>${Number(s.confidence_score)||0}/100</b></div></div>${s.reasons?.length ? `<div class="reason">${s.reasons.map(escapeHtml).join(' · ')}</div>` : ''}${s.warnings?.length ? `<div class="warning">${s.warnings.map(escapeHtml).join(' · ')}</div>` : ''}${s.vetoed ? '<div class="warning">VETOED — DO NOT TREAT AS AN OPPORTUNITY</div>' : ''}</article>`).join('') : '<div class="empty">No matching signals in the latest scan.</div>';
}
function escapeHtml(value) { return String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
async function load() {
  try {
    const res = await fetch(API_URL, {cache:'no-store'}); if (!res.ok) throw new Error('No scan artifact yet');
    const data = await res.json(); allSignals = data.signals || [];
    $('count').textContent = data.asset_count ?? allSignals.length;
    $('updated').textContent = data.generated_at ? new Date(data.generated_at).toLocaleString() : 'Not supplied';
    $('status').textContent = data.status === 'ok' ? 'LIVE DATA FILE' : 'PARTIAL DATA';
    render(document.querySelector('nav button.active')?.dataset.filter || 'ALL');
  } catch (_) { $('status').textContent='NO SCAN DATA'; $('signals').innerHTML='<div class="empty">No scan result is published yet. Run the scanner and publish a latest.json artifact to populate this dashboard.</div>'; }
}
document.querySelectorAll('nav button').forEach(button => button.addEventListener('click', () => { document.querySelectorAll('nav button').forEach(b=>b.classList.remove('active')); button.classList.add('active'); render(button.dataset.filter); }));
if ('serviceWorker' in navigator) window.addEventListener('load', () => navigator.serviceWorker.register('./sw.js').catch(()=>{}));
load();
