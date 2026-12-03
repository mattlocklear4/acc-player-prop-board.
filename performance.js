'use strict';
(function(root){
const esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const numeric=x=>typeof x==='number'&&Number.isFinite(x);
const val=(x,d=2)=>numeric(x)?x.toFixed(d):'—';
const percent=x=>numeric(x)?val(x,1)+'%':'—';
const pnl=x=>numeric(x)?(x>0?'+':'')+val(x)+'u':'—';
const cls=x=>numeric(x)&&x!==0?(x>0?'positive':'negative'):'';
const table=(head,rows)=>'<div class="tablewrap"><table><thead><tr>'+head.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const panel=(title,body)=>'<div class="panel"><h3>'+esc(title)+'</h3>'+body+'</div>';
const kpi=(label,value,style='')=>'<div class="perf-kpi"><small>'+esc(label)+'</small><strong class="'+style+'">'+esc(value)+'</strong></div>';
const note=s=>'<p class="note">'+esc(s)+'</p>';
const stats=['Minutes','Points','Rebounds','Assists','Threes'];
function series(byDate){
 let cumulative=0;
 return Object.entries(byDate||{}).filter(([date,m])=>/^\d{4}-\d{2}-\d{2}$/.test(date)&&m.settled>0&&numeric(m.profit_units)).sort(([a],[b])=>a.localeCompare(b)).map(([date,m])=>({date,daily:m.profit_units,cumulative:cumulative+=m.profit_units,settled:m.settled}));
}
function chart(byDate){
 const data=series(byDate);
 if(!data.length)return note('P/L chart will appear once the first exact-edge results are settled. Earlier direction-only results are not mixed in.');
 const W=720,H=245,L=58,R=18,T=16,B=38,lo=Math.min(0,...data.flatMap(d=>[d.daily,d.cumulative])),hi=Math.max(0,...data.flatMap(d=>[d.daily,d.cumulative]));
 const pad=Math.max((hi-lo)*.12,.25),min=lo-pad,max=hi+pad;
 const y=v=>T+(max-v)/(max-min)*(H-T-B),step=(W-L-R)/data.length,x=i=>L+step*(i+.5),bar=Math.min(38,step*.65);
 let svg='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Daily and cumulative hypothetical profit and loss in units">';
 for(let i=0;i<=4;i++){let v=min+(max-min)*i/4;svg+='<line class="axis" opacity=".35" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'"/><text x="'+(L-6)+'" y="'+(y(v)+4)+'" text-anchor="end">'+val(v,1)+'</text>';}
 svg+='<line class="axis" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(0)+'" y2="'+y(0)+'"/>';
 for(let i=0;i<data.length;i++){const d=data[i];svg+='<rect class="'+(d.daily>=0?'pos':'neg')+'" x="'+(x(i)-bar/2)+'" y="'+Math.min(y(d.daily),y(0))+'" width="'+bar+'" height="'+Math.max(1,Math.abs(y(d.daily)-y(0)))+'"><title>'+esc(d.date+' daily '+pnl(d.daily))+'</title></rect>';if(i===0||i===data.length-1||i%Math.max(1,Math.ceil(data.length/7))===0)svg+='<text x="'+x(i)+'" y="'+(H-12)+'" text-anchor="middle">'+esc(d.date.slice(5))+'</text>';}
 svg+='<polyline class="cumulative" points="'+data.map((d,i)=>x(i)+','+y(d.cumulative)).join(' ')+'"/>';
 data.forEach((d,i)=>{svg+='<circle class="dot" cx="'+x(i)+'" cy="'+y(d.cumulative)+'" r="3"><title>'+esc(d.date+' cumulative '+pnl(d.cumulative))+'</title></circle>';});
 return '<div class="perf-chart"><div class="perf-chart-key"><span>■ Daily P/L (green/red)</span><span style="color:#7aa8ff">● Cumulative P/L</span></div>'+svg+'</svg></div>';
}
function metrics(m){return table(['Stat','Sample','MAE','Bias'],stats.map(s=>[s,m?.[s]?.n??0,val(m?.[s]?.mae),val(m?.[s]?.bias)]));}
function groups(label,obj){
 let entries=Object.entries(obj||{});
 if(label==='Expected ROI tier')entries.sort(([a],[b])=>parseFloat(a)-parseFloat(b));
 if(!entries.length)return '';
 const names={draftkings:'DraftKings',fanduel:'FanDuel',williamhill_us:'Caesars',fanatics:'Fanatics',betonlineag:'BetOnline'};
 return '<h4>'+esc(label)+'</h4>'+table(['Group','Settled','W–L–P','Avg expected ROI','Realized ROI','Net units'],entries.map(([key,s])=>[names[key]||key,s.settled,s.wins+'–'+s.losses+'–'+s.pushes,percent(s.mean_expected_roi_percent),percent(s.roi_percent),pnl(s.profit_units)]));
}
function easternDate(now=new Date()){
 const parts=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(now);
 const get=t=>parts.find(p=>p.type===t)?.value;
 return get('year')+'-'+get('month')+'-'+get('day');
}
function pendingPanel(d,today=easternDate()){
 const title="Today's saved selections · awaiting grading";
 if(!d)return panel(title,note('Pending archive report has not been published yet. No zero count is inferred.'));
 if(d.date_eastern!==today)return panel(title,note('Last published pending report is for '+d.date_eastern+'. Awaiting the '+today+' archive summary.'));
 if(d.status==='NO_ARCHIVES')return panel(title,note('No pregame archive has been saved for '+today+' yet. This can mean no scheduled ACC games or that the next archive run is still pending.'));
 let html=note(d.date_eastern+' · Saved pregame snapshots; no results included. These are hypothetical selections, not actual wagers.');
 html+='<div class="perf-grid">'+kpi('Pending positive ROI',d.positive_selections??'—')+kpi('Average expected ROI',percent(d.mean_expected_roi_percent),cls(d.mean_expected_roi_percent))+kpi('Player projections saved',d.player_projections??'—')+kpi('Priced quote sides',d.quotes_priced??'—')+kpi('Games archived',d.games??'—')+'</div>';
 if(d.positive_selections===0)html+=note('No positive-ROI selections in the saved quotes. This is not a settled loss or a missing-results error.');
 const tiers=Object.entries(d.by_tier||{}).sort(([a],[b])=>parseFloat(a)-parseFloat(b));
 if(tiers.length)html+='<h4>Pending by expected ROI tier</h4>'+table(['Tier','Selections','Average expected ROI'],tiers.map(([k,v])=>[k,v.selections,percent(v.mean_expected_roi_percent)]));
 const versions=Object.entries(d.by_model_version||{});
 if(versions.length)html+='<h4>Pending model versions</h4>'+table(['Model version','Selections','Average expected ROI'],versions.map(([k,v])=>[k,v.selections,percent(v.mean_expected_roi_percent)]));
 html+=note('Latest capture: '+(d.latest_capture_utc?new Date(d.latest_capture_utc).toLocaleString():'—')+' · '+(d.games_with_priced_quotes??0)+' games with priced quotes · '+(d.issues||[]).length+' archive issues. Settled results are published after the next-day grading run.');
 return panel(title,html);
}
function clvPanel(d){
 const c=d?.closing_line_value;
 if(!c)return panel('Observed closing-line movement',note('Awaiting the next grading report with pregame quote movement.'));
 const o=c.overall||{}, models=Object.entries(c.models||{});
 let html=note(c.method||'Same-book pregame observations only.')+'<div class="perf-grid">'+kpi('First positive signals',o.signals??0)+kpi('Fresh later matches',o.matched??0)+kpi('Same-line matches',o.same_line??0)+kpi('Mean price movement',numeric(o.mean_price_clv_pp)?val(o.mean_price_clv_pp,2)+' pp':'—',cls(o.mean_price_clv_pp))+kpi('Mean minutes before tip',val(o.mean_minutes_before_tip,1))+'</div>';
 if(!o.matched)html+=note('No qualifying later quotes yet. Missing or stale closing observations are not zero CLV.');
 const head=['Model','Signals','Matched','Same line','Mean price Δ (pp)','Price + / − / flat','Line favorable / unfavorable'];
 const row=(k,m)=>[k,m.signals,m.matched,m.same_line,val(m.mean_price_clv_pp),[m.price_positive,m.price_negative,m.price_unchanged].join(' / '),[m.line_favorable,m.line_unfavorable].join(' / ')];
 if(models.length)html+='<h4>By model</h4>'+table(head,models.map(([k,m])=>row(k==='v4'?'V4 control':k,m)));
 if(Object.keys(c.v11_by_market||{}).length)html+='<h4>V11 by market</h4>'+table(['Market',...head.slice(1)],Object.entries(c.v11_by_market).map(([k,m])=>row(k,m)));
 const coverage=Object.entries(o.coverage_reasons||{});
 if(coverage.length)html+='<h4>Coverage and exclusions</h4>'+table(['Status','Signals'],coverage.map(([k,n])=>[k.replaceAll('_',' '),n]));
 return panel('Observed closing-line movement',html);
}
function commonCohortPanel(d){
 const c=d?.experimental_comparison?.common_cohort;
 if(!c)return panel('All-model common-sample leaderboard',note('Awaiting the next grading report with common-cohort diagnostics.'));
 const models=Object.entries(c.models||{}),label=v=>v==='v4'?'V4 control':v.split('-')[0].toUpperCase();
 let html=note(c.method||'Identical archived inputs only.')+'<div class="perf-grid">'+kpi('Matched player-games',c.paired_players??0)+kpi('Projection games',c.projection_games??0)+kpi('Common settled quote sides',c.paired_settled_quote_sides??0)+kpi('Distinct priced outcomes',c.unique_outcomes??0)+kpi('Quote games',c.quote_games??0)+'</div>';
 if(!c.paired_players&&!c.paired_settled_quote_sides)return panel('All-model common-sample leaderboard',html+note('No completed common-cohort observations yet. Empty samples are not zero errors.'));
 html+='<h4>Projection accuracy · MAE (lower is better)</h4>'+table(['Model',...stats],models.map(([v,m])=>[label(v),...stats.map(s=>val(m.projection_metrics?.[s]?.mae))]));
 html+=note('Matched sample by stat: '+stats.map(s=>s+' '+(models[0]?.[1]?.projection_metrics?.[s]?.n??0)).join(' · '));
 html+='<h4>Calibration and hypothetical returns</h4>'+table(['Model','Calibration N','Brier','Log loss','Positive sides','Expected ROI','Realized ROI','Net units'],models.map(([v,m])=>[label(v),m.calibration?.n??0,val(m.calibration?.brier,4),val(m.calibration?.log_loss,4),m.positive_roi?.settled??0,percent(m.positive_roi?.mean_expected_roi_percent),percent(m.positive_roi?.roi_percent),m.positive_roi?.settled?pnl(m.positive_roi?.profit_units):'—']));
 const v11=c.models?.['v11-combined'];
 if(v11){
  html+='<h4>V11 calibration by market</h4>'+table(['Market','N','Brier','Log loss'],Object.entries(v11.calibration_by_market||{}).map(([k,m])=>[k,m.n,val(m.brier,4),val(m.log_loss,4)]));
  html+='<h4>V11 predicted versus observed win frequency</h4>'+table(['Probability range','N','Mean predicted','Observed wins'],(v11.reliability||[]).map(b=>[b.range,b.n,percent(numeric(b.mean_probability)?100*b.mean_probability:null),percent(numeric(b.observed_win_rate)?100*b.observed_win_rate:null)]));
  html+=groups('V11 expected ROI tiers',v11.roi_by_tier);
 }
 return panel('All-model common-sample leaderboard',html+note('Small and correlated samples are descriptive only. No automatic model promotion or selection threshold tuning.'));
}
function comparisonPanel(d,pending){
 const m=d?.experimental_comparison?.models||{},p=pending?.date_eastern===easternDate()?pending.experimental_models||{}:{};
 let html=note('Research-only model diagnostics. V4 is the control; Sportsbook Edges defaults to V12. Same archived inputs and outcomes; no extra API credits.');
 if(Object.keys(p).length)html+='<h4>Today’s shadow projections awaiting grading</h4>'+table(['Model','Players saved','Priced sides','Positive ROI','Avg expected ROI','Shot fallbacks'],Object.entries(p).map(([k,v])=>[k,v.player_projections,v.quotes_priced,v.positive_selections,percent(v.mean_expected_roi_percent),v.shot_fallbacks]));
 if(!Object.values(m).some(v=>v.paired_players||v.paired_settled_quote_sides))html+=note('Awaiting first matched completed games for the experimental models.');
 for(const [version,v] of Object.entries(m)){
 if(!v.paired_players&&!v.paired_settled_quote_sides)continue;
 html+='<h4>'+esc(version)+'</h4>'+table(['Stat','Paired sample',(v.control_model||'v4')+' MAE','Experiment MAE',(v.control_model||'v4')+' RMSE','Experiment RMSE',(v.control_model||'v4')+' bias','Experiment bias'],Object.entries(v.projection_metrics||{}).map(([k,s])=>[k,s.control.n,val(s.control.mae),val(s.experimental.mae),val(s.control.rmse),val(s.experimental.rmse),val(s.control.bias),val(s.experimental.bias)]));
 if(version==='v11-combined')html+=note('V11 combines V9 rotations, V6 production, V8 matchup factors and V10 count pricing; paired against V4.');
 if(version==='v10-player-distributions')html+=note('V10 changes probabilities only; mean projection errors should match V6. Compare Brier score, log loss and hypothetical ROI.');
 html+=table(['Model','Paired quote sides','Brier','Log loss','Positive selections settled','ROI','Net units'],[[v.control_model||'v4 control',v.control_calibration.n,val(v.control_calibration.brier,4),val(v.control_calibration.log_loss,4),v.control_positive_roi.settled,percent(v.control_positive_roi.roi_percent),v.control_positive_roi.settled?pnl(v.control_positive_roi.profit_units):'—'],[version,v.experimental_calibration.n,val(v.experimental_calibration.brier,4),val(v.experimental_calibration.log_loss,4),v.experimental_positive_roi.settled,percent(v.experimental_positive_roi.roi_percent),v.experimental_positive_roi.settled?pnl(v.experimental_positive_roi.profit_units):'—']]);
 if(['v10-player-distributions','v11-combined'].includes(version)&&Object.keys(v.calibration_by_market||{}).length)html+=table(['Market','Paired quotes','Control Brier','Experiment Brier','Control log loss','Experiment log loss'],Object.entries(v.calibration_by_market).map(([k,a])=>[k,a.control.n,val(a.control.brier,4),val(a.experimental.brier,4),val(a.control.log_loss,4),val(a.experimental.log_loss,4)]));
 }
 return panel('Experimental model comparison',html+note(d?.experimental_comparison?.method||'Same-player prospective evaluation only; no backfilled predictions.'));
}

function uniquePanel(d){
 const u=d?.unique_opportunities;
 if(!u)return panel('Unique Betting Opportunities · latest-line comparison',note('Awaiting the rebuilt unique-opportunity grading report. Existing all-sportsbook records below are not deduplicated.'));
 const models=Object.entries(u.models||{}), active=u.active_model, m=u.models?.[active];
 const label=v=>v==='v4'?'V4 control':v;
 let body=note(u.method||'');
 if(m){
 const s=m.positive_roi||{}, old=m.all_quotes||{};
 body+='<h4>'+esc(label(active))+' · active model</h4><div class="perf-grid">'+kpi('Unique settled',s.settled??0)+kpi('W–L–P',s.settled?s.wins+'–'+s.losses+'–'+s.pushes:'—')+kpi('Hit rate',percent(s.hit_rate_percent))+kpi('Net P/L',s.settled?pnl(s.profit_units):'—',cls(s.profit_units))+kpi('Realized ROI',percent(s.roi_percent),cls(s.roi_percent))+kpi('Removed quote duplicates',m.duplicates_removed??0)+'</div>';
 body+=note('All-book comparison: '+(old.settled??0)+' settled · '+(old.wins??0)+'–'+(old.losses??0)+'–'+(old.pushes??0)+' · ROI '+percent(old.roi_percent)+'. '+((s.selections??0)-(s.settled??0))+' unique selections still ungraded.');
 body+=chart(m.by_date);
 const tiers=Object.entries(m.by_tier||{}).sort(([a],[b])=>parseFloat(a)-parseFloat(b));
 if(tiers.length)body+='<h4>Active model · edge calibration</h4>'+table(['Edge tier','Settled','W–L–P','Expected win %','Actual win %','Expected ROI','Realized ROI','Net units'],tiers.map(([k,t])=>[k,t.settled,t.wins+'–'+t.losses+'–'+t.pushes,percent(t.mean_win_probability_percent),percent(t.hit_rate_percent),percent(t.mean_expected_roi_percent),percent(t.roi_percent),pnl(t.profit_units)]));
 body+=groups('Stat category',m.by_market)+groups('Side',m.by_side)+groups('Game date',m.by_date);
 }else body+=note('The active model has no archived odds-backed observations yet; no zero record is inferred.');
 if(models.length)body+='<h4>Unique records by model · do not combine</h4>'+table(['Model','Unique settled','W–L–P','Hit rate','ROI','Net units','All-book settled','All-book ROI'],models.map(([v,x])=>{const s=x.positive_roi||{},a=x.all_quotes||{};return [label(v),s.settled??0,s.settled?s.wins+'–'+s.losses+'–'+s.pushes:'—',percent(s.hit_rate_percent),percent(s.roi_percent),s.settled?pnl(s.profit_units):'—',a.settled??0,percent(a.roi_percent)];}));
 for(const [v,x] of models){if(v===active)continue;body+='<details><summary>'+esc(label(v))+' · unique edge tiers</summary>'+groups('Expected ROI tier',x.by_tier)+'</details>';}
 return panel('Unique Betting Opportunities · latest-line comparison',body+note('Completed game dates before '+(u.through_date_exclusive||'—')+'. Hypothetical research only; model periods and coverage can differ.'));
}
function exactPanel(d){
 if(!d)return panel('Archived Sportsbook Edges',note('Exact-edge grading report is not available. Check the archive and grading workflows.'));
 const m=d.positive_roi||{};
 let html=note('Positive expected ROI only · latest archived pregame odds-backed snapshot per game · hypothetical flat 1-unit results, not actual bets.');
 if(!m.settled)html+=note('Awaiting first settled results; no wins, losses or realized ROI can be calculated yet.');
 html+='<div class="perf-grid">'+kpi('Settled selections',m.settled??0)+kpi('W–L–P',m.settled?(m.wins??0)+'–'+(m.losses??0)+'–'+(m.pushes??0):'—')+kpi('Net P/L',m.settled?pnl(m.profit_units):'—',cls(m.profit_units))+kpi('Expected ROI',percent(m.mean_expected_roi_percent))+kpi('Realized ROI',percent(m.roi_percent),cls(m.roi_percent))+'</div>';
 html+=chart(d.by_date);
 for(const [label,obj] of [['Expected ROI tier',d.by_tier],['Stat category',d.by_market],['Sportsbook',d.by_bookmaker],['Model version',d.by_model_version],['Game date',d.by_date]])html+=groups(label,obj);
 html+=note((d.quotes_priced??0)+' priced sides · '+(m.selections??0)+' positive selections · '+((m.selections??0)-(m.settled??0))+' not settled. Report: '+(d.generated_at_utc||'unknown'));
 html+=note(d.method||'');return panel('All Sportsbook Edges · secondary quote-level record',html);
}

function entryResearchPanel(d){
 const r=d?.entry_research;
 if(!r)return panel('Entry-time strategy research',note('Awaiting the first rebuilt entry-time report.'));
 const labels={all_v12:'All V12 positive edges',assists_only:'V12 assists',edge_10_to_20:'V12 10–20% projected ROI',three_model_consensus:'V4 + V11 + V12 agreement'};
 const entries=Object.entries(r.strategies||{});
 const fmt=(k,x)=>{const s=x.positive_roi||{};return [labels[k]||k,s.settled??0,s.settled?s.wins+'–'+s.losses+'–'+s.pushes:'—',percent(s.hit_rate_percent),percent(s.mean_win_probability_percent),percent(s.roi_percent),s.settled?pnl(s.profit_units):'—'];};
 let body=note(r.method||'');
 body+='<h4>All archived dates · exploratory</h4>'+table(['Strategy','Settled','W–L–P','Win %','Expected win %','ROI','Net units'],entries.map(([k,x])=>fmt(k,x)));
 const forward=entries.map(([k,x])=>{let n=0,w=0,l=0,p=0,u=0;for(const [date,s] of Object.entries(x.by_date||{})){if(date<r.forward_start)continue;n+=s.settled;w+=s.wins;l+=s.losses;p+=s.pushes;u+=s.profit_units;}return [labels[k]||k,n,n?w+'–'+l+'–'+p:'—',n?percent(100*u/n):'—',n?pnl(u):'—'];});
 body+='<h4>Forward test · since '+esc(r.forward_start)+'</h4>'+table(['Strategy','Settled','W–L–P','ROI','Net units'],forward);
 for(const [k,x] of entries)body+='<details><summary>'+esc(labels[k]||k)+' · daily entry results</summary>'+groups('Game date',x.by_date)+'</details>';
 return panel('Entry-time strategy research',body);
}

function lineDropPanel(p){
 const r=p?.line_drop_research;
 if(!r)return panel('Line Drop Research · Eastern time',note('Waiting for the automated timing report.'));
 const bookNames={betonlineag:'BetOnline',fanduel:'FanDuel',draftkings:'DraftKings',williamhill_us:'Caesars',fanatics:'Fanatics'};
 const time=s=>s?new Date(s).toLocaleString('en-US',{timeZone:'America/New_York',month:'numeric',day:'numeric',hour:'numeric',minute:'2-digit'}):'—';
 const hh=h=>numeric(h)?(Math.floor(h)%12||12)+':'+String(Math.min(59,Math.round((h%1)*60))).padStart(2,'0')+(h<12?' AM':' PM'):'—';
 const row=(k,m)=>[k,m.selections??0,m.settled??0,m.settled?m.wins+'–'+m.losses+'–'+m.pushes:'—',percent(m.mean_expected_roi_percent),percent(m.roi_percent),pnl(m.profit_units),m.clv_matched??0,(m.favorable??0)+' / '+(m.unfavorable??0)+' / '+(m.unchanged??0),val(m.mean_price_clv_pp),val(m.mean_minutes_to_nonpositive,0)];
 const head=['ET / cohort','Edges','Settled','W–L–P','Avg exp. ROI','Realized ROI','P/L','CLV matched','Fav / unfav / flat','Price CLV pp','Min to nonpositive'];
 let body=note(r.method||'');
 const opening=r.today_opening?.overall||{},positive=r.today_first_positive?.overall||{};
 body+='<div class="perf-kpis">'+kpi('Today · opening edges',opening.selections??0)+kpi('Today · first positive edges',positive.selections??0)+kpi('Opening markets priced',r.opening_markets_priced??0)+kpi('Raw markets observed',r.raw_markets_seen??0)+'</div>';
 body+='<h4>First observed prop release by sportsbook</h4>'+table(['Sportsbook','Game drops','Prior empty check','Median first seen ET','Avg min to tip','Avg detection window (min)'],Object.entries(r.book_drops||{}).map(([k,m])=>[bookNames[k]||k,m.drops,m.bounded,hh(m.median_hour_et),val(m.mean_minutes_before_tip,0),val(m.mean_window_minutes,0)]));
 body+='<h4>Release frequency by hour (ET)</h4>'+table(['Hour','Game/book drops','Bounded drops'],Object.entries(r.drop_hours||{}).map(([k,m])=>[k,m.drops,m.bounded]));
 body+='<h4>Forward test · since '+esc(r.forward_start)+'</h4>'+table(head,[row('First line drop',r.forward_opening?.overall||{}),row('First positive edge',r.forward_first_positive?.overall||{})]);
 body+='<h4>Opening line performance by entry hour · forward test</h4>'+table(head,Object.entries(r.forward_opening?.by_hour||{}).map(([k,m])=>row(k,m)));
 body+='<h4>First positive edge by entry hour · forward test</h4>'+table(head,Object.entries(r.forward_first_positive?.by_hour||{}).map(([k,m])=>row(k,m)));
 body+='<details><summary>All archived dates · exploratory timing and strategy comparisons</summary>'+table(head,[row('Opening lines',r.opening?.overall||{}),row('All first positive',r.first_positive?.overall||{}),row('Later positive after priced opener',r.later_positive?.overall||{}),row('Opening pricing unverified',r.unclassified_positive?.overall||{})]);
 for(const [label,cohort] of [['Opening',r.opening],['First positive',r.first_positive]])for(const [sub,key] of [['Entry hour','by_hour'],['Stat','by_market'],['Edge range','by_edge'],['Sportsbook','by_book']])body+='<h4>'+esc(label+' · '+sub)+'</h4>'+table(head,Object.entries(cohort?.[key]||{}).map(([k,m])=>row(bookNames[k]||k,m)));
 body+='</details><details open><summary>Recent first observed game/book releases</summary>'+table(['Game','Sportsbook','First seen ET','Previous check without book ET','Window min','Min to tip'],(r.recent_drops||[]).slice(0,40).map(x=>[x.game,bookNames[x.book]||x.book,time(x.first_utc),time(x.previous_empty_for_book_utc),val(x.window_minutes,0),val(x.minutes_before_tip,0)]))+'</details>';
 return panel('Line Drop Research · Eastern time',body);
}

function latestPanel(d){
 if(!d)return panel('Latest pregame projection accuracy',note('Exact pregame projection report not yet available.'));
 let html=note((d.players_graded??0)+' player-game projections graded · '+(d.games??0)+' archived games · '+(d.issues||[]).length+' unresolved identity / coverage issues.');
 if(d.participation_exclusions){const confirmed=d.participation_exclusions.filter(x=>x.reason==='confirmed_did_not_play').length,absent=d.participation_exclusions.filter(x=>x.reason==='not_listed_in_final_stats').length;html+=note(confirmed+' confirmed DNP · '+absent+' not listed in collected final stats (participation unverified). Excluded from accuracy; never imputed zero.');const latest=[...d.participation_exclusions].sort((a,b)=>b.date.localeCompare(a.date)).slice(0,80);if(latest.length)html+='<details><summary>Recent participation exclusions</summary>'+table(['Date','Team','Player','Reason'],latest.map(x=>[x.date,x.team,x.player,x.reason.replaceAll('_',' ')]))+'</details>';}
 html+=metrics(d.projection_metrics);
 const versionMap=new Map();
 for(const r of d.projection_rows||[]){const key=r.model_version||'unknown';if(!versionMap.has(key))versionMap.set(key,[]);versionMap.get(key).push(r);}
 if(versionMap.size){
 const rows=[];
 for(const [version,records] of versionMap)for(const stat of stats){const errors=records.map(r=>r.stats?.[stat]?.error).filter(numeric);if(errors.length)rows.push([version,stat,errors.length,val(errors.reduce((a,b)=>a+Math.abs(b),0)/errors.length),val(errors.reduce((a,b)=>a+b,0)/errors.length)]);}
 html+='<h4>Projection accuracy by model version</h4>'+table(['Model version','Stat','Sample','MAE','Bias'],rows)+note('Versions may cover different players and dates; these are not paired comparisons.');
 }
 return panel('Latest pregame projection accuracy',html);
}
function morningPanel(d){
 if(!d)return panel('Original morning projection archive',note('Morning grading report not available.'));
 let html=note((d.players_graded??0)+' of '+(d.projected_players??0)+' player-game projections graded. Original snapshots retained for comparison.')+metrics(d.metrics);
 const recent=(d.days||[]).slice(-14).reverse();
 if(recent.length)html+='<h4>Daily grading coverage</h4>'+table(['Date','Games with finals','Players graded','Projected players','Issues'],recent.map(x=>[x.date,x.games_with_final_logs+' / '+x.games,x.players_graded,x.projected_players,x.issues]));
 return panel('Original morning projection archive',html);
}
function healthPanel(d){
 if(!d)return panel('Pipeline health & automation',note('Health report not available yet. No successful audit is inferred.'));
 return panel('Pipeline health & automation',note(String(d.status||'unknown').toUpperCase()+' · '+(d.failures??0)+' failures · '+(d.warnings??0)+' warnings · audited '+(d.generated_at_utc||'unknown'))+table(['Check','Status','Evidence / gap'],(d.checks||[]).map(c=>[c.code,String(c.level||'').toUpperCase(),c.detail]))+'<p class="note"><a href="https://github.com/mattlocklear4/acc-player-prop-board./actions" target="_blank" rel="noopener">View GitHub Actions</a></p>');
}
function legacyPanel(d){
 if(!d)return '';
 return '<details class="panel performance-history"><summary>Legacy sportsbook evaluation · projection vs line</summary>'+note('Separate historical method; not the positive-ROI edge strategy.')+note((d.settled??0)+' settled · '+(d.wins??0)+' wins / '+(d.losses??0)+' losses / '+(d.pushes??0)+' pushes · '+(d.settled?pnl(d.profit_units):'—')+' · ROI '+percent(d.roi_percent))+table(['Date','Games checked','Quotes','Unmatched player/market','Selections'],(d.days||[]).slice(-14).reverse().map(x=>[x.date,x.events,x.quotes_offered,x.issues?.unmatched_player_or_market??0,x.hypothetical_selections]))+note(d.caution||'')+'</details>';
}

const PRIMARY_STRATEGIES=[['all_v12','First Positive Edge — V12','First observed positive V12 signal; one selection per player/game/market.'],['three_model_consensus','Three-Model Consensus — V4 + V11 + V12','First observation where all three models agree on the exact book, side, line and price.']];
const SECONDARY_STRATEGIES=[['assists_only','Assists only'],['edge_10_to_20','10–20% projected ROI']];
function resultDates(report){
 return [...new Set(Object.values(report?.strategies||{}).flatMap(s=>Object.keys(s.by_date||{})))].filter(d=>/^\d{4}-\d{2}-\d{2}$/.test(d)).sort().reverse();
}
function periodDates(report,period){
 const dates=resultDates(report);
 if(period==='all')return dates;
 if(period==='forward')return dates.filter(d=>report.forward_start&&d>=report.forward_start);
 return dates.filter(d=>d===period);
}
function periodSummary(strategy,dates){
 if(!strategy)return null;
 const rows=dates.map(d=>strategy.by_date?.[d]).filter(Boolean);
 const s={selections:0,settled:0,wins:0,losses:0,pushes:0,profit_units:0};
 for(const r of rows)for(const k of Object.keys(s))if(numeric(r[k]))s[k]+=r[k];
 s.roi_percent=s.settled?100*s.profit_units/s.settled:null;
 s.hit_rate_percent=s.wins+s.losses?100*s.wins/(s.wins+s.losses):null;
 return s;
}
const record=s=>s?.settled?s.wins+'–'+s.losses+(s.pushes?'–'+s.pushes:''):'—';
const resultRow=(label,s)=>[label,s?.settled??'—',record(s),percent(s?.hit_rate_percent),s?.settled?pnl(s.profit_units):'—',percent(s?.roi_percent)];
function resultSummary(d,period='forward'){
 const r=d?.entry_research;
 if(!r)return note('Entry-time grading has not been published yet. Missing results are not zero results.');
 const dates=periodDates(r,period);
 const isDate=/^\d{4}-\d{2}-\d{2}$/.test(period);
 const label=period==='forward'?'December forward test · since '+(r.forward_start||'—'):period==='all'?'All archived dates · includes exploratory results':period;
 let html='<h3>'+esc(label)+'</h3>';
 if(!dates.length)html+=note('No graded entry-time records in this period yet.');
 for(const [key,title,description] of PRIMARY_STRATEGIES){
  const s=periodSummary(r.strategies?.[key],dates);
  html+='<div class="panel"><h3>'+esc(title)+'</h3>'+note(description);
  html+='<div class="perf-grid">'+kpi('Net profit',s?.settled?pnl(s.profit_units):'—',cls(s?.profit_units))+kpi('Realized ROI',percent(s?.roi_percent),cls(s?.roi_percent))+kpi('Record (W–L–P)',record(s))+kpi('Win rate',percent(s?.hit_rate_percent))+kpi('Settled',s?.settled??'—')+'</div>';
  if(s&&s.selections>s.settled)html+=note((s.selections-s.settled)+' ungraded selections; excluded from realized ROI.');
  if(!s?.settled)html+=note('No settled selections for this period; ROI is not yet available.');
  html+='</div>';
 }
 const head=['Strategy','Settled','Record','Win %','Net profit','Realized ROI'];
 if(!isDate&&dates.length){
  const latest=dates[0];
  html+='<h3>Latest graded date · '+esc(latest)+'</h3>'+table(head,[...PRIMARY_STRATEGIES,...SECONDARY_STRATEGIES].map(([key,title])=>resultRow(title,periodSummary(r.strategies?.[key],[latest]))));
 }else{
  html+='<h3>Other tracked strategies</h3>'+table(head,SECONDARY_STRATEGIES.map(([key,title])=>resultRow(title,periodSummary(r.strategies?.[key],dates))));
 }
 if(!isDate&&dates.length){
  html+='<h3>Daily results · main strategies</h3>'+table(['Date (ET)','V12 record','V12 P/L','V12 ROI','Consensus record','Consensus P/L','Consensus ROI'],dates.map(date=>{
   const a=r.strategies?.all_v12?.by_date?.[date],b=r.strategies?.three_model_consensus?.by_date?.[date];
   return [date,record(a),a?.settled?pnl(a.profit_units):'—',percent(a?.roi_percent),record(b),b?.settled?pnl(b.profit_units):'—',percent(b?.roi_percent)];
  }));
  html+='<details><summary>Cumulative P/L charts and supporting strategies</summary><h4>First Positive Edge — V12</h4>'+chart(Object.fromEntries(dates.filter(date=>r.strategies?.all_v12?.by_date?.[date]).map(date=>[date,r.strategies.all_v12.by_date[date]])))+'<h4>Three-Model Consensus</h4>'+chart(Object.fromEntries(dates.filter(date=>r.strategies?.three_model_consensus?.by_date?.[date]).map(date=>[date,r.strategies.three_model_consensus.by_date[date]])))+table(head,SECONDARY_STRATEGIES.map(([key,title])=>resultRow(title,periodSummary(r.strategies?.[key],dates))))+'</details>';
 }
 return html+note('Flat one-unit research results at the locked entry price. Strategies overlap; do not add their profits. The consensus strategy may qualify later than the initial V12 signal.');
}
function mainResultsPanel(d,period='forward'){
 const r=d?.entry_research,dates=resultDates(r);
 const options=[['forward','December forward test (default)'],['all','All archived dates (exploratory + forward)'],...dates.map(date=>[date,date])];
 const selected=options.some(([key])=>key===period)?period:'forward';
 const updated=d?.generated_at_utc?new Date(d.generated_at_utc).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}):'not available';
 return panel('Primary betting research results',note('Start here. These are the entry-time records, not results graded against later lines.')+'<div class="toolbar"><label for="perfResultPeriod">Results period<select id="perfResultPeriod">'+options.map(([key,label])=>'<option value="'+esc(key)+'"'+(key===selected?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label></div>'+note('Last graded report: '+updated+' · Latest recorded game date: '+(dates[0]||'—'))+'<div id="perfMainSummary">'+resultSummary(d,selected)+'</div>');
}
function researchDetails(title,body){
 return '<details class="panel performance-history"><summary>'+esc(title)+'</summary>'+body+'</details>';
}
function performanceLayout(exact,pending,morning,health,legacy,period='forward'){
 return mainResultsPanel(exact,period)
 +researchDetails('Today’s pending selections · not graded',pendingPanel(pending))
 +researchDetails('Line drop timing & strict opening-line research',lineDropPanel(pending))
 +researchDetails('Closing-line movement (CLV) & coverage',clvPanel(exact))
 +researchDetails('Detailed first-entry strategy records · all dates',entryResearchPanel(exact))
 +researchDetails('Latest-line results · comparison only',uniquePanel(exact)+exactPanel(exact))
 +researchDetails('Projection accuracy & model diagnostics',commonCohortPanel(exact)+comparisonPanel(exact,pending)+latestPanel(exact)+morningPanel(morning))
 +researchDetails('Pipeline health & automation',healthPanel(health))
 +legacyPanel(legacy);
}

if(typeof module!=='undefined'&&module.exports)module.exports={series,chart,pendingPanel,easternDate,uniquePanel,exactPanel,latestPanel,morningPanel,healthPanel,legacyPanel,resultDates,periodDates,periodSummary,resultSummary,mainResultsPanel,performanceLayout};
if(!root.document)return;
const doc=root.document,el=doc.getElementById('performanceResults');if(!el)return;
let sequence=0,resultPeriod='forward';
async function load(){
 const token=++sequence;
 async function get(name){try{const r=await fetch('data/'+name+'.json?ts='+Date.now(),{cache:'no-store'});return r.ok?await r.json():null;}catch{return null;}}
 const [pending,exact,morning,health,legacy]=await Promise.all(['pregame_pending','pregame_edge_grading','daily_grading','pipeline_health','daily_odds_evaluation'].map(get));
 if(token!==sequence)return;
 el.innerHTML=performanceLayout(exact,pending,morning,health,legacy,resultPeriod);
 const picker=doc.getElementById('perfResultPeriod');
 if(picker){resultPeriod=picker.value;picker.addEventListener('change',()=>{resultPeriod=picker.value;const target=doc.getElementById('perfMainSummary');if(target)target.innerHTML=resultSummary(exact,resultPeriod);});}
}
doc.querySelector('[data-tab="accuracy"]')?.addEventListener('click',load);
doc.getElementById('refreshPerformance')?.addEventListener('click',load);
load();
})(typeof window!=='undefined'?window:globalThis);
