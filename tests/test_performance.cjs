const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {series,chart,pendingPanel,easternDate,exactPanel,latestPanel,healthPanel}=require('../performance.js');
const dates={'2026-11-26':{settled:3,profit_units:-1},'2026-11-25':{settled:4,profit_units:2},'2026-11-27':{settled:0,profit_units:0}};
assert.deepEqual(series(dates).map(d=>[d.date,d.cumulative]),[['2026-11-25',2],['2026-11-26',1]]);
assert.ok(chart(dates).includes('polyline'));
assert.ok(!chart({}).includes('<svg'));
assert.ok(exactPanel({positive_roi:{settled:0},by_date:{}}).includes('first exact-edge results'));
assert.ok(latestPanel({projection_rows:[{model_version:'v2',stats:{Points:{error:-2}}}]}).includes('v2'));
assert.ok(healthPanel(null).includes('not available'));
const html=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');
const nav=html.match(/<nav id="nav"[\s\S]*?<\/nav>/)[0];
const primary=nav.split('<details')[0];
assert.deepEqual([...primary.matchAll(/data-tab="([^"]+)"/g)].map(x=>x[1]),['sportsbook','daily','players','accuracy','kenpom']);
for(const id of ['games','teams','projections','imports','odds'])assert.ok(nav.includes('data-tab="'+id+'"'));
for(const match of nav.matchAll(/data-tab="([^"]+)"/g))assert.ok(html.includes('id="'+match[1]+'" class="tab'));
assert.ok(html.includes('id="sportsbook" class="tab active"'));
assert.ok(!html.includes('id="games" class="tab active"'));
assert.ok(!fs.readFileSync(path.join(__dirname,'../daily-tab.js'),'utf8').includes('daily_grading.json'));
console.log('Performance chart, empty state, and navigation regression checks passed');

const pending={date_eastern:'2026-11-25',status:'OK',positive_selections:14,mean_expected_roi_percent:12.34,player_projections:83,quotes_priced:42,games:6,by_tier:{'10–20%':{selections:14,mean_expected_roi_percent:12.34}}};
assert.ok(pendingPanel(pending,'2026-11-25').includes('12.3%'));
assert.ok(pendingPanel(pending,'2026-11-25').includes('>14<'));
assert.ok(!pendingPanel(pending,'2026-11-26').includes('>14<'));
assert.ok(pendingPanel(null,'2026-11-25').includes('not been published'));
assert.ok(pendingPanel({date_eastern:'2026-11-25',status:'NO_ARCHIVES'},'2026-11-25').includes('No pregame archive'));
assert.equal(easternDate(new Date('2026-11-26T02:00:00Z')),'2026-11-25');
console.log('Pending report, stale-date and no-data checks passed');


const {resultDates,periodDates,periodSummary,resultSummary,mainResultsPanel,performanceLayout}=require('../performance.js');
const day=(wins,losses,profit_units,pushes=0)=>({selections:wins+losses+pushes,settled:wins+losses+pushes,wins,losses,pushes,profit_units});
const report={generated_at_utc:'2026-12-03T13:50:00Z',entry_research:{forward_start:'2026-12-02',strategies:{
 all_v12:{by_date:{'2026-12-01':day(36,32,2.06),'2026-12-02':day(23,18,3.0277),'2026-12-03':day(1,1,.2)}},
 three_model_consensus:{by_date:{'2026-12-01':day(31,27,.7696),'2026-12-02':day(18,10,6.761)}},
 assists_only:{by_date:{'2026-12-02':day(3,5,-1.33)}},
 edge_10_to_20:{by_date:{'2026-12-02':day(5,5,-1.2895)}}
}}};
const research=report.entry_research;
assert.deepEqual(resultDates(research),['2026-12-03','2026-12-02','2026-12-01']);
assert.deepEqual(periodDates(research,'forward'),['2026-12-03','2026-12-02']);
assert.equal(periodSummary(research.strategies.all_v12,periodDates(research,'forward')).settled,43);
assert.equal(periodSummary(research.strategies.all_v12,periodDates(research,'all')).settled,111);
assert.equal(periodSummary(research.strategies.all_v12,['2026-12-02']).wins,23);
assert.equal(periodSummary(research.strategies.three_model_consensus,['2026-12-02']).wins,18);
assert.equal(periodSummary(research.strategies.three_model_consensus,['2026-12-03']).roi_percent,null);
assert.equal(periodSummary(undefined,['2026-12-02']),null);
assert.equal(periodSummary({by_date:{a:day(1,1,0,1)}},['a']).hit_rate_percent,50);
const daily=resultSummary(report,'2026-12-02');
for(const value of ['23–18','18–10','+3.03u','+6.76u','7.4%','24.1%'])assert.ok(daily.includes(value),value);
assert.ok(mainResultsPanel(report,'2026-12-02').includes('value="2026-12-02" selected'));
assert.ok(resultSummary(null).includes('not been published'));
const layout=performanceLayout(report,null,null,null,null);
assert.ok(layout.indexOf('Primary betting research results')<layout.indexOf('Line drop timing'));
assert.ok(layout.indexOf('Three-Model Consensus')<layout.indexOf('Latest-line results · comparison only'));
assert.ok(!layout.includes('Unique Betting Opportunities · primary record'));
console.log('Primary results, exact-date filtering, weighted ROI, missing dates and research hierarchy passed');
