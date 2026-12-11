const API_URL='./latest.json';let allSignals=[];let scanData=null;const $=id=>document.getElementById(id);
function escapeHtml(v){return String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function securityLabel(s){if(s.security_score!==null&&s.security_score!==undefined)return (s.security_source==='RUGCHECK'?'RUGCHECK':s.security_source==='SOLANA_MINT_CHECK'?'BASIC MINT CHECK':'CHECKED')+' · '+s.security_score+'/100';if(s.asset?.market==='MIDAS_KRIPTO')return 'MINT MAPPING NEEDED';if(s.asset?.market==='SOLANA_DEX')return 'CHECK FAILED';return 'NOT ASSESSED';}
function render(filter='ALL'){
 const rows=allSignals.filter(s=>filter==='ALL'||s.hunter===filter).sort((a,b)=>Number(b.opportunity_score||0)-Number(a.opportunity_score||0)||Number(b.confidence_score||0)-Number(a.confidence_score||0)).slice(0,5);
 $('signals').innerHTML=rows.length?rows.map(s=>`<article class="signal"><div class="top"><div><div class="symbol">${escapeHtml(s.asset?.symbol||'UNNAMED')} <span class="tag">${escapeHtml(s.hunter)}</span></div><div class="muted">${escapeHtml(s.asset?.market||'')} · ${escapeHtml(s.asset?.source||'')} · ${escapeHtml(s.asset?.asset_id||'')}</div></div><div class="score">${Number(s.opportunity_score)||0}<small>/100</small></div></div><div class="bars"><div class="bar">RISK<b>${Number(s.risk_score)||0}/100</b></div><div class="bar">SECURITY<b>${escapeHtml(securityLabel(s))}</b></div><div class="bar">CONFIDENCE<b>${Number(s.confidence_score)||0}/100</b></div></div>${s.reasons?.length?`<div class="reason">${s.reasons.map(escapeHtml).join(' · ')}</div>`:''}${s.warnings?.length?`<div class="warning">${s.warnings.map(escapeHtml).join(' · ')}</div>`:''}${s.vetoed?'<div class="warning">VETOED — DO NOT TREAT AS AN OPPORTUNITY</div>':''}</article>`).join(''):'<div class="empty">No matching signals in the latest scan.</div>';
}
function diagnostics(){
 if(!scanData)return;
 let el=$('diagnostics');if(!el)return;
 const sources=scanData.source_status||{};
 const errors=scanData.errors||[];
 const coverage=scanData.security_coverage||{};
 el.innerHTML='<div class="diag-title">DATA SOURCES & SECURITY COVERAGE</div><div class="diag-row"><span>Midas directory assets</span><b>'+Number(scanData.midas_universe_count||0)+'</b></div><div class="diag-row"><span>Midas assets with Binance proxy candles</span><b>'+Number(scanData.midas_market_data_count||0)+'</b></div><div class="diag-row"><span>RugCheck reports</span><b>'+Number(coverage.rugcheck||0)+'</b></div><div class="diag-row"><span>Basic Solana mint checks</span><b>'+Number(coverage.basic_mint_check||0)+'</b></div><div class="diag-row"><span>Signals without on-chain assessment</span><b>'+Number(coverage.not_assessed||0)+'</b></div>'+Object.entries(sources).map(([k,v])=>`<div class="diag-row"><span>${escapeHtml(k)}</span><b>${escapeHtml(v)}</b></div>`).join('')+(Number(scanData.midas_uncovered_count||0)?'<div class="warning">'+Number(scanData.midas_uncovered_count||0)+' Midas-listed symbols are not covered by the Binance USDT candle proxy or fall below the liquidity threshold.</div>':'')+(errors.length?'<div class="warning">'+errors.map(escapeHtml).join('<br>')+'</div>':'<div class="reason">No source errors reported.</div>');
}

function performance(){
 const el=$('performance');if(!el)return;
 const data=scanData?.performance?.by_hunter||{};
 const horizons=['1h','4h','24h','72h'];
 el.innerHTML='<div class="diag-title">FORWARD PERFORMANCE · PAPER OBSERVATIONS</div><div class="muted">Observed price change after each signal appeared. Not a backtest and not net of fees or slippage.</div>'+['NEW','BREAKOUT','TREND','RECOVERY'].map(h=>'<div class="perf-hunter"><b>'+h+'</b><div class="perf-grid">'+horizons.map(t=>{const x=data[h]?.[t]||{};return '<div class="perf-cell"><small>'+t+'</small><strong>'+(x.samples?Number(x.avg_return_pct).toFixed(2)+'%':'—')+'</strong><span>'+(x.samples?x.win_rate_pct+'% wins · n='+x.samples:'No samples')+'</span></div>';}).join('')+'</div></div>').join('');
}
function paperTrading(){
 const el=$("paper");if(!el)return;
 const p=scanData?.paper_trading;
 if(!p){el.innerHTML="<div class='diag-title'>PAPER TRADING</div><div class='muted'>Paper portfolio has not been initialized yet.</div>";return;}
 const money=v=>"$"+Number(v||0).toFixed(2);
 const positions=p.open_positions||[];
 const metrics=[["EQUITY",money(p.equity_usd)],["CASH",money(p.cash_usd)],["TOTAL RETURN",Number(p.total_return_pct||0).toFixed(2)+"%"],["DAILY P/L",Number(p.daily_pnl_pct||0).toFixed(2)+"%"],["REALIZED P/L",money(p.realized_pnl_usd)],["UNREALIZED P/L",money(p.unrealized_pnl_usd)]];
 el.innerHTML="<div class='diag-title'>AUTOMATED STRATEGY · PAPER ONLY</div>"+
  "<div class='paper-warning'>SIMULATION ONLY · No exchange orders. Prices are Binance proxies, not Midas fills.</div>"+
  "<div class='paper-grid'>"+metrics.map(x=>"<div class='paper-cell'><small>"+x[0]+"</small><b>"+x[1]+"</b></div>").join("")+"</div>"+
  "<div class='diag-row'><span>Open positions</span><b>"+p.open_count+"/"+(p.rules?.max_positions||2)+"</b></div>"+
  "<div class='diag-row'><span>Closed trades</span><b>"+p.closed_count+"</b></div>"+
  "<div class='diag-row'><span>Win rate</span><b>"+(p.win_rate_pct==null?"—":p.win_rate_pct+"%")+"</b></div>"+
  "<div class='diag-row'><span>Daily loss lock</span><b>"+(p.daily_loss_locked?"ACTIVE":"OFF")+"</b></div>"+
  "<div class='diag-title' style='margin-top:12px'>OPEN POSITIONS</div>"+
  (positions.length?positions.map(x=>"<div class='paper-position'><b>"+escapeHtml(x.symbol)+" · "+escapeHtml(x.hunter)+"</b>"+
   "<span>Entry "+money(x.entry_price)+" · Now "+money(x.mark_price)+"</span>"+
   "<span>Stop "+money(x.stop_price)+" · Target "+money(x.take_profit_price)+"</span>"+
   "<span>Unrealized "+money(x.unrealized_pnl_usd)+" · Security "+escapeHtml(x.security_status)+"</span></div>").join(""):"<div class='muted'>No open paper positions.</div>")+
  "<div class='muted' style='margin-top:10px'>Rules: risk "+p.rules.risk_per_trade_pct+"% per trade · max daily loss "+p.rules.max_daily_loss_pct+"% · stop 2× ATR (3–8%) · target 2R · fees and slippage included.</div>";
}
async function load(){
 try{
  const res=await fetch(API_URL,{cache:'no-store'});if(!res.ok)throw new Error('No scan artifact yet');
  scanData=await res.json();allSignals=scanData.signals||[];
  $('count').textContent=scanData.asset_count??0;
  $('updated').textContent=scanData.generated_at?new Date(scanData.generated_at).toLocaleString():'Not supplied';
  $('status').textContent=scanData.status==='ok'?'LIVE DATA':'PARTIAL DATA';
  render(document.querySelector('nav button.active')?.dataset.filter||'ALL');diagnostics();performance();paperTrading();
 }catch(e){$('status').textContent='NO SCAN DATA';$('signals').innerHTML='<div class="empty">No scan result is published yet. The scheduled scan may not have completed.</div>';}
}
document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('nav button').forEach(x=>x.classList.remove('active'));b.classList.add('active');render(b.dataset.filter);}));
if('serviceWorker'in navigator)window.addEventListener('load',()=>navigator.serviceWorker.register('./sw.js').catch(()=>{}));
load();
