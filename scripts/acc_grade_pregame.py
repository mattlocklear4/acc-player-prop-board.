#!/usr/bin/env python3
"""Grade actual archived browser-priced quotes and latest pregame player forecasts.
Original morning projection and direction-only odds reports remain unchanged.
"""
import argparse, csv, datetime as dt, json, statistics
from collections import defaultdict
from zoneinfo import ZoneInfo
from acc_grade_daily import ROOT, LOGS, norm, num, timestamp, team_matches, FIELDS, resolve_actual
from acc_game_identity import canonical_record, load_aliases

ARCHIVES=ROOT/'data/archives/pregame'
OUT=ROOT/'data/pregame_edge_grading.json'
PENDING=ROOT/'data/pregame_pending.json'
MARKETS={'Points':'points','Rebounds':'reb','Assists':'assists','Threes':'three_pm'}

def summary(rows):
    settled=[r for r in rows if r['result'] in ('win','loss','push')]
    profit=sum(r['profit_units'] for r in settled)
    return {'selections':len(rows),'settled':len(settled),'wins':sum(r['result']=='win' for r in settled),
            'losses':sum(r['result']=='loss' for r in settled),'pushes':sum(r['result']=='push' for r in settled),
            'profit_units':round(profit,4),'roi_percent':round(100*profit/len(settled),2) if settled else None,
            'mean_expected_roi_percent':round(statistics.mean(r['expected_roi_percent'] for r in settled),2) if settled else None}

def tier(x):
    return '0–5%' if x<5 else '5–10%' if x<10 else '10–20%' if x<20 else '20%+'

def select_snapshots(records, include_date):
    latest={}; latest_odds={}; issues=[]
    aliases=load_aliases()
    for raw in records:
        r=canonical_record(raw,aliases)
        date=r.get('date_eastern','')
        if not include_date(date):continue
        game=r.get('game') or {}; gid=game.get('game_id')
        captured=timestamp(r.get('captured_at_utc')); projected=timestamp(r.get('projection_utc')); tip=timestamp(game.get('tipoff_utc'))
        if not gid or not captured or not projected or not tip or not projected<=captured<tip:
            issues.append({'date':date,'game_id':gid,'reason':'invalid_pregame_capture'});continue
        key=(date,gid)
        rank=(projected,captured)
        if key not in latest or rank>latest[key][0]:latest[key]=(rank,r)
        odds=timestamp(r.get('odds_snapshot_utc'))
        if odds and odds<=captured and odds<tip and (r.get('quotes') or any((r.get('experimental_quotes') or {}).values())):
            rank=(projected,odds,captured)
            if key not in latest_odds or rank>latest_odds[key][0]:latest_odds[key]=(rank,r)
    return latest, latest_odds, issues

def valid_quotes(date,gid,r,issues):
    seen=set()
    for q in r.get('quotes') or []:
        identity=(q.get('bookmaker'),q.get('market'),norm(q.get('player')),q.get('line'),q.get('side'))
        if identity in seen:
            issues.append({'date':date,'game_id':gid,'reason':'duplicate_archived_quote'});continue
        seen.add(identity)
        expected=num(q.get('expected_roi_percent'));line=num(q.get('line'));price=num(q.get('american_odds'));p=num(q.get('win_probability'))
        side=q.get('side');obs=MARKETS.get(q.get('market'))
        updated=timestamp(q.get('quote_updated_utc')); odds=timestamp(r.get('odds_snapshot_utc'))
        if q.get('game_id')!=gid or not updated or not odds or updated>odds or q.get('projection_utc')!=r.get('projection_utc') or q.get('odds_snapshot_utc')!=r.get('odds_snapshot_utc') or expected is None or line is None or price is None or abs(price)<100 or p is None or not 0<=p<=1 or not obs or side not in ('over','under'):
            issues.append({'date':date,'game_id':gid,'reason':'invalid_archived_quote'});continue
        yield q

def closing_line_report(records,today,window_minutes=60):
    """First positive signal vs last observed same-book pregame market.
    No settlement or repricing needed; report only prior Eastern game dates.
    Repeated captures of old odds never become new market observations.
    """
    from math import isfinite
    aliases=load_aliases()
    entries={}; markets={}
    def identity(date,gid,q):
        return (date,gid,q.get('team'),norm(q.get('player')),q.get('market'),q.get('bookmaker'),q.get('side'))
    def implied(price):
        return -price/(100-price) if price<0 else 100/(100+price)
    def mean(vals):
        return round(statistics.mean(vals),4) if vals else None
    for raw in records:
        r=canonical_record(raw,aliases)
        date=r.get('date_eastern','')
        game=r.get('game') or {};gid=game.get('game_id')
        cap=timestamp(r.get('captured_at_utc'));proj=timestamp(r.get('projection_utc'))
        snap=timestamp(r.get('odds_snapshot_utc'));tip=timestamp(game.get('tipoff_utc'))
        if not date or date>=today or not gid or not all((cap,proj,snap,tip)) or not (proj<=cap<tip and snap<=cap):continue
        pools={'v4':r.get('quotes') or [],**(r.get('experimental_quotes') or {})}
        for version,quotes in pools.items():
            for q in valid_quotes(date,gid,{**r,'quotes':quotes},[]):
                line=num(q['line']);price=num(q['american_odds']);edge=num(q['expected_roi_percent'])
                if not all(isfinite(v) for v in (line,price,edge)):continue
                updated=timestamp(q['quote_updated_utc'])
                k=identity(date,gid,q)
                if not all(k):continue
                # Rank by odds observation, not forecast regeneration time.
                rank=(snap,updated)
                prev=markets.get(k)
                if prev is None or rank>prev[0]:
                    markets[k]=(rank,{(line,price)},tip)
                elif rank==prev[0]:
                    prev[1].add((line,price))
                if edge>0:
                    ek=(version,*k);erank=(cap,snap,updated)
                    prev=entries.get(ek)
                    if prev is None or erank<prev[0]:
                        entries[ek]=(erank,line,price,edge,tip)
    rows=[]
    for (version,*k),entry in sorted(entries.items(),key=lambda item:str(item[0])):
        rank,line,price,edge,tip=entry
        date,gid,team,player,market,book,side=k
        (snap,updated),prices,close_tip=markets[tuple(k)]
        age=(close_tip-snap).total_seconds()/60
        quote_age=(close_tip-updated).total_seconds()/60
        row={'date':date,'game_id':gid,'team':team,'player':player,'market':market,'bookmaker':book,'side':side,'model':version,
             'entry_line':line,'entry_odds':price,'entry_roi_percent':edge,'entry_capture_utc':rank[0].isoformat(),
             'last_snapshot_utc':snap.isoformat(),'minutes_before_tip':round(age,1),'quote_age_minutes':round(quote_age,1)}
        if close_tip!=tip:status='tipoff_mismatch'
        elif snap<=rank[0]:status='no_later_observation'
        elif age>window_minutes or quote_age>window_minutes:status='stale_last_quote'
        elif len(prices)!=1:status='ambiguous_last_market'
        else:
            cl,cp=next(iter(prices));movement=(cl-line)*(1 if side=='over' else -1)
            row.update(last_line=cl,last_odds=cp,line_movement=round(movement,4))
            if movement==0:
                # Raw implied probability movement, not no-vig market EV.
                delta=100*(implied(cp)-implied(price))
                row.update(price_clv_pp=round(delta,4),direction='positive' if delta>1e-9 else 'negative' if delta< -1e-9 else 'unchanged')
            else:
                # Different lines have different payoff events. Never convert
                # raw prices into a common probability or monetary CLV.
                row.update(price_clv_pp=None,direction='line_favorable' if movement>0 else 'line_unfavorable')
            status='matched'
        row['status']=status
        rows.append(row)
    def metrics(rs):
        matched=[x for x in rs if x['status']=='matched']
        same=[x for x in matched if x.get('price_clv_pp') is not None]
        changed=[x for x in matched if x['line_movement']!=0]
        return {'signals':len(rs),'matched':len(matched),'same_line':len(same),'changed_line':len(changed),
                'mean_price_clv_pp':mean([x['price_clv_pp'] for x in same]),
                'price_positive':sum(x['direction']=='positive' for x in same),
                'price_negative':sum(x['direction']=='negative' for x in same),
                'price_unchanged':sum(x['direction']=='unchanged' for x in same),
                'line_favorable':sum(x['direction']=='line_favorable' for x in changed),
                'line_unfavorable':sum(x['direction']=='line_unfavorable' for x in changed),
                'mean_minutes_before_tip':mean([x['minutes_before_tip'] for x in matched]),
                'coverage_reasons':{s:sum(x['status']==s for x in rs) for s in sorted({x['status'] for x in rs})}}
    return {'window_minutes':window_minutes,'overall':metrics(rows),
            'models':{v:metrics([x for x in rows if x['model']==v]) for v in sorted({x['model'] for x in rows})},
            'v11_by_market':{m:metrics([x for x in rows if x['model']=='v11-combined' and x['market']==m]) for m in sorted({x['market'] for x in rows if x['model']=='v11-combined'})},
            'rows':rows,
            'method':'First archived positive signal per model, game, player, market, book and side versus the last observed same-book quote. A later snapshot and quote update within 60 minutes of tipoff are required. Same-line CLV is raw implied probability movement in percentage points, not de-vigged EV. Changed-line direction is reported separately and does not account for juice changes. Not verified official closes; missing or stale quotes are excluded from CLV averages. Model signals and books are correlated.'}

def pending_report(records, today):
    """Only today's genuine immutable captures; no results or repricing."""
    latest, latest_odds, issues=select_snapshots(records, lambda date: date==today)
    quotes=[]
    for (date,gid),(_,r) in sorted(latest_odds.items()):
        for q in valid_quotes(date,gid,r,issues):
            quotes.append(q)
    positive=[q for q in quotes if q['expected_roi_percent']>0]
    def breakdown(key):
        groups=defaultdict(list)
        for q in positive:groups[key(q)].append(q['expected_roi_percent'])
        return {str(k):{'selections':len(v),'mean_expected_roi_percent':round(statistics.mean(v),2)} for k,v in sorted(groups.items())}
    experimental={}
    for _,r in latest.values():
        for t in r['game'].get('teams') or []:
            for p in t.get('players') or []:
                for v,x in (p.get('ExperimentalModels') or {}).items():
                    m=experimental.setdefault(v,{'player_projections':0,'quotes_priced':0,'positive_selections':0,'shot_fallbacks':0,'edges':[]})
                    m['player_projections']+=1
                    m['shot_fallbacks']+=int(x.get('ShotStatus')=='fallback_rotation_only_missing_shots')
    for (date,gid),(_,r) in latest_odds.items():
        for v,qs in (r.get('experimental_quotes') or {}).items():
            m=experimental.setdefault(v,{'player_projections':0,'quotes_priced':0,'positive_selections':0,'shot_fallbacks':0,'edges':[]})
            for q in valid_quotes(date,gid,{**r,'quotes':qs},issues):
                m['quotes_priced']+=1
                if q['expected_roi_percent']>0:m['edges'].append(q['expected_roi_percent'])
    for m in experimental.values():
        edges=m.pop('edges');m['positive_selections']=len(edges);m['mean_expected_roi_percent']=round(statistics.mean(edges),2) if edges else None
    captures=[timestamp(r['captured_at_utc']) for _,r in list(latest.values())+list(latest_odds.values())]
    return {'date_eastern':today,'generated_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
            'status':'PARTIAL' if issues else 'OK' if latest else 'NO_ARCHIVES',
            'latest_capture_utc':max(captures).isoformat() if captures else None,
            'games':len(latest),'games_with_priced_quotes':len({q['game_id'] for q in quotes}),
            'player_projections':sum(len(t.get('players') or []) for _,r in latest.values() for t in r['game'].get('teams') or []),
            'quotes_priced':len(quotes),'positive_selections':len(positive),
            'mean_expected_roi_percent':round(statistics.mean(q['expected_roi_percent'] for q in positive),2) if positive else None,
            'by_tier':breakdown(lambda q:tier(q['expected_roi_percent'])),
            'by_model_version':breakdown(lambda q:q.get('model_version') or 'unknown'),
            'issues':issues,'experimental_models':experimental,
            'method':'Latest valid archived pregame projection and latest odds-backed capture per game, same selection and validation as grading. Today is pending until the next-day grading run. Individual sportsbook quote sides are hypothetical opportunities, not placed bets.'}

def grade(records, logs, today):
    latest, latest_odds, issues=select_snapshots(records, lambda date: date<today)
    projections=[]; quotes=[]; exclusions=[]
    for (date,gid),(_,r) in sorted(latest.items()):
        for t in r['game'].get('teams') or []:
            for p in t.get('players') or []:
                a,reason=resolve_actual(logs,date,gid,t.get('team'),p.get('Player'),p.get('AthleteId'))
                if a is None:
                    item={'date':date,'game_id':gid,'team':t.get('team'),'player':p.get('Player'),'reason':reason}
                    (exclusions if reason in ('confirmed_did_not_play','not_listed_in_final_stats') else issues).append(item)
                    continue
                stats={}
                for field,(pred,obs) in FIELDS.items():
                    x=num(p.get(pred));y=num(a.get(obs))
                    if x is not None and y is not None:stats[field]={'projection':x,'actual':y,'error':x-y}
                if stats:projections.append({'date':date,'game_id':gid,'player':p.get('Player'),'team':t.get('team'),'model_version':p.get('ModelVersion','unknown'),'projection_utc':r['projection_utc'],'stats':stats})
    for (date,gid),(_,r) in sorted(latest_odds.items()):
        for q in valid_quotes(date,gid,r,issues):
            line=num(q.get('line')); price=num(q.get('american_odds')); side=q.get('side'); obs=MARKETS[q['market']]
            a,reason=resolve_actual(logs,date,gid,q.get('team'),q.get('player'),q.get('athlete_id'))
            value=num(a.get(obs)) if a else None
            if value is None:result='ungraded';pnl=None
            elif value==line:result='push';pnl=0
            else:
                result='win' if (value>line)==(side=='over') else 'loss'
                pnl=(price/100 if price>0 else 100/abs(price)) if result=='win' else -1
            quotes.append({**q,'date':date,'captured_at_utc':r['captured_at_utc'],'pricing_version':r.get('pricing_version'),'actual':value,'result':result,'settlement_reason':reason if result=='ungraded' else 'matched','profit_units':round(pnl,6) if pnl is not None else None})
    pos=[q for q in quotes if q['expected_roi_percent']>0]
    def groups(key):
        out=defaultdict(list)
        for q in pos:out[key(q)].append(q)
        return {str(k):summary(v) for k,v in sorted(out.items())}
    metrics={}
    for field in FIELDS:
        errors=[p['stats'][field]['error'] for p in projections if field in p['stats']]
        metrics[field]={'n':len(errors),'mae':round(statistics.mean(map(abs,errors)),3) if errors else None,'bias':round(statistics.mean(errors),3) if errors else None}
    return {'generated_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'method':'Latest actually captured pre-tipoff projection per game; latest odds-backed capture per game. Each distinct sportsbook/market/player/line/side priced quote is graded independently; positive expected ROI only in summaries. Flat 1-unit hypothetical stake; correlated quotes are not independent bets. No backfill or post-tipoff repricing.','status':'PARTIAL' if issues or any(q['result']=='ungraded' for q in pos) else 'OK','games':len(latest),'players_graded':len(projections),'projection_metrics':metrics,'quotes_priced':len(quotes),'positive_roi':summary(pos),'by_tier':groups(lambda q:tier(q['expected_roi_percent'])),'by_bookmaker':groups(lambda q:q['bookmaker']),'by_market':groups(lambda q:q['market']),'by_model_version':groups(lambda q:q.get('model_version') or 'unknown'),'by_date':groups(lambda q:q['date']),'issues':issues,'participation_exclusions':exclusions,'projection_rows':projections,'rows':quotes}

# A model's primary research record must not count the same player's stat
# multiple times. Choose entirely from archived pregame inputs, never results.
UNIQUE_METHOD = ('One positive-ROI selection per model, Eastern game date, canonical game, '
                 'team, player and stat market. From the latest valid odds-backed pregame '
                 'snapshot choose the highest archived expected ROI across all books, '
                 'lines and sides; ties use deterministic book/side/line/odds order. '
                 'Select before considering settlement; ungraded picks stay ungraded. '
                 'Flat one-unit hypothetical stake. Different players and stats can still '
                 'be correlated. Model records must not be summed.')

def unique_rows(rows):
    import math
    chosen = {}
    for q in rows:
        edge = num(q.get('expected_roi_percent'))
        if edge is None or not math.isfinite(edge) or edge <= 0:
            continue
        key = (q.get('date'), q.get('game_id'), norm(q.get('team') or ''),
               norm(q.get('player') or ''), q.get('market'))
        if not all(key):
            continue
        rank = (-edge, str(q.get('bookmaker') or ''), str(q.get('side') or ''),
                str(q.get('line')), str(q.get('american_odds')))
        if key not in chosen or rank < chosen[key][0]:
            chosen[key] = (rank, q)
    return [chosen[k][1] for k in sorted(chosen)]

def unique_tier(x):
    return ('0–5%' if x < 5 else '5–10%' if x < 10 else '10–20%' if x < 20
            else '20–30%' if x < 30 else '30–40%' if x < 40 else '40%+')

def unique_summary(rows):
    s = summary(rows)
    decisions = [q for q in rows if q['result'] in ('win', 'loss')]
    probs = [q['win_probability'] for q in decisions]
    s['hit_rate_percent'] = round(100*s['wins']/len(decisions), 2) if decisions else None
    s['mean_win_probability_percent'] = round(100*statistics.mean(probs), 2) if probs else None
    return s

def unique_model_summary(rows):
    pos = [q for q in rows if q['expected_roi_percent'] > 0]
    chosen = unique_rows(pos)
    def groups(key):
        g = defaultdict(list)
        for q in chosen:
            g[key(q)].append(q)
        return {k: unique_summary(v) for k,v in sorted(g.items())}
    return {'positive_roi': unique_summary(chosen), 'all_quotes': summary(pos),
            'duplicates_removed': len(pos)-len(chosen),
            'by_tier': groups(lambda q: unique_tier(q['expected_roi_percent'])),
            'by_market': groups(lambda q: q['market']),
            'by_side': groups(lambda q: q['side']),
            'by_date': groups(lambda q: q['date'])}

def unique_opportunity_report(records, logs, today, base):
    from acc_combined_model import ACTIVE_VERSION
    _, latest_odds, _ = select_snapshots(records, lambda date: date < today)
    pools = defaultdict(list)
    for _, r in latest_odds.values():
        for version, quotes in (r.get('experimental_quotes') or {}).items():
            if quotes:
                pools[version].append({**r, 'quotes': quotes, 'experimental_quotes': {}})
    models = {'v4': unique_model_summary(base['rows'])}
    for version, snapshots in sorted(pools.items()):
        models[version] = unique_model_summary(grade(snapshots, logs, today)['rows'])
    return {'method': UNIQUE_METHOD, 'active_model': ACTIVE_VERSION,
            'through_date_exclusive': today, 'models': models}


def entry_research_report(records, logs, today):
    """First actual archived positive signal per player-market and strategy.
    Each strategy is a separate hypothetical record; never add them together.
    Selection uses only contemporaneous pregame inputs, never outcome or future quotes.
    """
    from acc_combined_model import ACTIVE_VERSION, VERSION as COMBINED_VERSION
    from math import isfinite
    aliases=load_aliases()
    eligible=[]
    for raw in records:
        r=canonical_record(raw,aliases)
        date=r.get('date_eastern','')
        g=r.get('game') or {};gid=g.get('game_id')
        cap=timestamp(r.get('captured_at_utc'));proj=timestamp(r.get('projection_utc'))
        odds=timestamp(r.get('odds_snapshot_utc'));tip=timestamp(g.get('tipoff_utc'))
        if date and date<today and gid and all((cap,proj,odds,tip)) and proj<=cap<tip and odds<=cap:
            eligible.append((cap,proj,odds,date,gid,r))
    eligible.sort(key=lambda item:item[:5])
    strategies={k:{} for k in ('all_v12','assists_only','edge_10_to_20','three_model_consensus')}
    def exact(q):
        return (norm(q.get('team')),norm(q.get('player')),q.get('market'),q.get('bookmaker'),q.get('side'),q.get('line'),q.get('american_odds'))
    for cap,proj,odds,date,gid,r in eligible:
        exp=r.get('experimental_quotes') or {}
        v12=list(valid_quotes(date,gid,{**r,'quotes':exp.get(ACTIVE_VERSION) or []},[]))
        if not v12:continue
        c4={exact(q):q['expected_roi_percent'] for q in valid_quotes(date,gid,r,[]) if q['expected_roi_percent']>0}
        c11={exact(q):q['expected_roi_percent'] for q in valid_quotes(date,gid,{**r,'quotes':exp.get(COMBINED_VERSION) or []},[]) if q['expected_roi_percent']>0}
        rows=[{**q,'date':date,'captured_at_utc':r['captured_at_utc']} for q in v12 if isfinite(q['expected_roi_percent']) and q['expected_roi_percent']>0]
        filters={'all_v12':rows,'assists_only':[q for q in rows if q['market']=='Assists'],
                 'edge_10_to_20':[q for q in rows if 10<=q['expected_roi_percent']<20],
                 'three_model_consensus':[{**q,'minimum_model_roi_percent':min(q['expected_roi_percent'],c4[exact(q)],c11[exact(q)])} for q in rows if exact(q) in c4 and exact(q) in c11]}
        for strategy,qs in filters.items():
            for q in unique_rows(qs):
                key=(date,gid,norm(q.get('team')),norm(q.get('player')),q['market'])
                strategies[strategy].setdefault(key,q)
    def settle(q):
        a,reason=resolve_actual(logs,q['date'],q['game_id'],q.get('team'),q.get('player'),q.get('athlete_id'))
        value=num(a.get(MARKETS[q['market']])) if a else None
        if value is None:result='ungraded';pnl=None
        elif value==q['line']:result='push';pnl=0
        else:
            result='win' if (value>q['line'])==(q['side']=='over') else 'loss'
            price=q['american_odds'];pnl=(price/100 if price>0 else 100/abs(price)) if result=='win' else -1
        return {**q,'actual':value,'result':result,'profit_units':round(pnl,6) if pnl is not None else None}
    out={}
    for k,picks in strategies.items():
        rows=[settle(q) for q in picks.values()]
        out[k]=unique_model_summary(rows)
        if k=='three_model_consensus':
            # Reporting-only cross tabs of the existing first-positive cohort.
            # Do not select a later signal after seeing results.
            out[k]['by_market_and_threshold']={}
            for market in MARKETS:
                market_rows=[q for q in rows if q['market']==market]
                groups={'v12_20_plus':[q for q in market_rows if q['expected_roi_percent']>=20],
                        'all_three_20_plus':[q for q in market_rows if q.get('minimum_model_roi_percent',0)>=20]}
                out[k]['by_market_and_threshold'][market]={name:{'all':unique_summary(group),
                    'forward_dec2':unique_summary([q for q in group if q['date']>='2026-12-02']),
                    'over':unique_summary([q for q in group if q['side']=='over']),
                    'under':unique_summary([q for q in group if q['side']=='under']),
                    'by_date':{date:unique_summary([q for q in group if q['date']==date]) for date in sorted({q['date'] for q in group})}}
                    for name,group in groups.items()}
    return {'method':'First qualifying positive-ROI archived snapshot per Eastern date, game, team, player and market, independently for each strategy. Within that snapshot choose highest qualifying expected ROI; consensus requires V4/V11/V12 all positive on the exact same book, side, line and price. No post-tipoff repricing. These retrospective strategy definitions were chosen on December 2; earlier dates are exploratory, not an out-of-sample test. Forward results begin December 2. Cohorts overlap; do not sum them.',
            'forward_start':'2026-12-02','strategies':out}


def line_drop_report(records, logs, today, observations, closing=None):
    """First observed raw market, first contemporaneously priced signal, and timing.
    Historical capture gaps are never treated as proof of true sportsbook opening.
    """
    from math import isfinite
    tz=ZoneInfo('America/New_York')
    version='v12-active-minutes'
    raw_markets={'player_points':'Points','player_rebounds':'Rebounds',
                 'player_assists':'Assists','player_threes':'Threes'}
    aliases=load_aliases()
    def mean(xs):
        return round(statistics.mean(xs),2) if xs else None
    def hour(t):
        return t.astimezone(tz).strftime('%H:00')
    def identity(q):
        return (q['date'],q['game_id'],norm(q['team']),norm(q['player']),q['market'])
    def same_book(q):
        return (*identity(q),q['bookmaker'],q['side'])
    def exact(q):
        return (*same_book(q),q['line'],q['american_odds'])
    def group(rows,key,fn):
        g=defaultdict(list)
        for x in rows:g[key(x)].append(x)
        return {k:fn(v) for k,v in sorted(g.items())}
    # Raw observations include both positive and empty successful responses.
    # A failed query is not a negative observation.
    games={}; captures=[]
    for raw in records:
        r=canonical_record(raw,aliases)
        date=r.get('date_eastern','');g=r.get('game') or {};gid=g.get('game_id')
        cap=timestamp(r.get('captured_at_utc'));proj=timestamp(r.get('projection_utc'))
        odds=timestamp(r.get('odds_snapshot_utc'));tip=timestamp(g.get('tipoff_utc'))
        if not date or date>today or not gid or not tip:continue
        games[(date,gid)]=tip
        if all((cap,proj,odds)) and proj<=cap<tip and odds<=cap:
            captures.append((cap,odds,date,gid,r))
    captures.sort(key=lambda x:x[:4])
    raw_first={}; book_first={}; prior={}; drops=[]
    for date,o,stamp in sorted(observations,key=lambda x:(x[2],x[0])):
        gid=o.get('schedule_game_id')
        tip=timestamp(o.get('tipoff_utc')) or games.get((date,gid))
        if not gid or not stamp or date>today or (tip and stamp>=tip):continue
        if o.get('status') not in ('ODDS_RETRIEVED','NO_REQUESTED_BOOK_PROPS_RETURNED'):continue
        if o.get('identity_verified') is False:continue
        props=[p for p in o.get('props') or [] if p.get('bookmaker') and p.get('player') and p.get('market') in raw_markets]
        books={p['bookmaker'] for p in props}
        for b in sorted(books):
            k=(date,gid,b)
            if k not in book_first:
                previous=prior.get((date,gid))
                row={'date':date,'game_id':gid,'game':str(o.get('away_team',''))+' @ '+str(o.get('home_team','')),
                     'book':b,'first_utc':stamp.isoformat(),'hour':hour(stamp),
                     'previous_empty_for_book_utc':previous.isoformat() if previous and previous<stamp else None,
                     'window_minutes':round((stamp-previous).total_seconds()/60,1) if previous and previous<stamp else None,
                     'minutes_before_tip':round((tip-stamp).total_seconds()/60,1) if tip else None}
                book_first[k]=row;drops.append(row)
        for p in props:
            k=(date,gid,norm(p['player']),raw_markets[p['market']])
            raw_first.setdefault(k,stamp)
        prior[(date,gid)]=stamp
    # Earliest priced version of each quote for each odds observation; never
    # substitute a later forecast for a forecast that was available at entry.
    seen=set(); first={}; opening={}; timeline=defaultdict(list); opening_priced=set(); opening_locked=set()
    for cap,odds,date,gid,r in captures:
        pool=(r.get('experimental_quotes') or {}).get(version) or []
        rows=[]
        for q in valid_quotes(date,gid,{**r,'quotes':pool},[]):
            if not all(isfinite(q[k]) for k in ('line','american_odds','expected_roi_percent','win_probability')):continue
            q={**q,'date':date,'captured_at_utc':cap.isoformat(),'entry_hour':hour(cap),
               'minutes_before_tip':round((games[(date,gid)]-cap).total_seconds()/60,1)}
            k=identity(q); observation=(*same_book(q),odds)
            # Keep all distinct lines within the first capture of this side.
            token=(*observation,q['line'],q['american_odds'])
            if token in seen:continue
            seen.add(token)
            raw_key=(date,gid,norm(q['player']),q['market'])
            raw_stamp=raw_first.get(raw_key)
            q['opening_quote']=raw_stamp is not None and odds==raw_stamp and cap-odds<=dt.timedelta(minutes=30)
            if q['opening_quote']:opening_priced.add(k)
            timeline[same_book(q)].append(q)
            rows.append(q)
        for q in unique_rows(rows):
            first.setdefault(identity(q),q)
        fresh_open=[q for q in rows if q['opening_quote'] and identity(q) not in opening_locked]
        for q in unique_rows(fresh_open):opening.setdefault(identity(q),q)
        opening_locked.update(identity(q) for q in fresh_open)
    def settle(q):
        a,_=resolve_actual(logs,q['date'],q['game_id'],q['team'],q['player'],q.get('athlete_id')) if q['date']<today else (None,None)
        actual=num(a.get(MARKETS[q['market']])) if a else None
        if actual is None:result='ungraded';pnl=None
        elif actual==q['line']:result='push';pnl=0
        else:
            result='win' if (actual>q['line'])==(q['side']=='over') else 'loss'
            price=q['american_odds'];pnl=(price/100 if price>0 else 100/abs(price)) if result=='win' else -1
        return {**q,'result':result,'profit_units':round(pnl,6) if pnl is not None else None}
    # Strict opening cohort is first raw market observation across books;
    # only a contemporaneous V12 quote can enter it.
    opening_rows=[settle(q) for q in opening.values()]
    first_rows=[settle(q) for q in first.values()]
    close_index={}
    for q in (closing or {}).get('rows',[]):
        if q.get('model')==version and q.get('status')=='matched':
            close_index[(q['date'],q['game_id'],norm(q['team']),norm(q['player']),q['market'],q['bookmaker'],q['side'])]=q
    for q in first_rows:
        entry=timestamp(q['captured_at_utc'])
        later=[x for x in timeline[same_book(q)] if timestamp(x['odds_snapshot_utc'])>timestamp(q['odds_snapshot_utc'])]
        vanished=next((x for x in later if x['expected_roi_percent']<=0),None)
        q['observed_nonpositive_minutes']=round((timestamp(vanished['captured_at_utc'])-entry).total_seconds()/60,1) if vanished else None
        cl=close_index.get(same_book(q))
        if cl and cl['entry_line']==q['line'] and cl['entry_odds']==q['american_odds'] and timestamp(cl['entry_capture_utc'])==entry:
            q['clv_direction']=cl['direction'];q['price_clv_pp']=cl.get('price_clv_pp')
    def metrics(rows):
        m=summary(rows);m['mean_expected_roi_percent']=mean([q['expected_roi_percent'] for q in rows])
        m['mean_minutes_before_tip']=mean([q['minutes_before_tip'] for q in rows])
        cl=[q for q in rows if q.get('clv_direction')]
        m.update(clv_matched=len(cl),favorable=sum(q['clv_direction'] in ('positive','line_favorable') for q in cl),
                 unfavorable=sum(q['clv_direction'] in ('negative','line_unfavorable') for q in cl),
                 unchanged=sum(q['clv_direction']=='unchanged' for q in cl),
                 mean_price_clv_pp=mean([q['price_clv_pp'] for q in cl if q.get('price_clv_pp') is not None]),
                 observed_nonpositive=len([q for q in rows if q.get('observed_nonpositive_minutes') is not None]),
                 mean_minutes_to_nonpositive=mean([q['observed_nonpositive_minutes'] for q in rows if q.get('observed_nonpositive_minutes') is not None]))
        return m
    # Copy exact CLV/lifespan from identical first-positive entries only.
    entry_map={exact(q):q for q in first_rows}
    for q in opening_rows:
        old=entry_map.get(exact(q))
        if old and old['captured_at_utc']==q['captured_at_utc']:
            for k in ('clv_direction','price_clv_pp','observed_nonpositive_minutes'):
                if k in old:q[k]=old[k]
    def book_metrics(rows):
        bounded=[r for r in rows if r['window_minutes'] is not None]
        return {'drops':len(rows),'bounded':len(bounded),'median_hour_et':round(statistics.median([timestamp(r['first_utc']).astimezone(tz).hour+timestamp(r['first_utc']).astimezone(tz).minute/60 for r in rows]),2),
                'mean_minutes_before_tip':mean([r['minutes_before_tip'] for r in rows if r['minutes_before_tip'] is not None]),
                'mean_window_minutes':mean([r['window_minutes'] for r in bounded])}
    def cohort(rs):
        return {'overall':metrics(rs),'by_hour':group(rs,lambda q:q['entry_hour'],metrics),
                'by_market':group(rs,lambda q:q['market'],metrics),'by_edge':group(rs,lambda q:unique_tier(q['expected_roi_percent']),metrics),
                'by_book':group(rs,lambda q:q['bookmaker'],metrics)}
    opening_ids={identity(q) for q in opening_rows}
    return {'method':'ET. First returned game/book props from successful raw snapshots (including empty observations); not verified sportsbook release. Unbounded drops may have existed earlier. Strict opening = first raw player/market capture across books with V12 pricing archived within 30 minutes of the raw observation; later positive edges are separate. One selection per player/game/market, flat 1u, DNP/missing results excluded. CLV uses exact matching first-positive entry and fresh same-book observation; price CLV is raw implied pp at unchanged line. Lifespan is time to first observed nonpositive reprice, not exact disappearance; unobserved/stale outcomes are not imputed.',
            'forward_start':'2026-12-02','raw_markets_seen':len(raw_first),'opening_markets_priced':len(opening_priced),
            'book_drops':group(drops,lambda q:q['book'],book_metrics),
            'drop_hours':group(drops,lambda q:q['hour'],book_metrics),
            'recent_drops':sorted(drops,key=lambda q:q['first_utc'],reverse=True)[:100],
            'opening':cohort(opening_rows),'first_positive':cohort(first_rows),
            'later_positive':cohort([q for q in first_rows if identity(q) not in opening_ids and identity(q) in opening_priced]),
            'unclassified_positive':cohort([q for q in first_rows if identity(q) not in opening_priced]),
            'forward_opening':cohort([q for q in opening_rows if q['date']>='2026-12-02']),
            'forward_first_positive':cohort([q for q in first_rows if q['date']>='2026-12-02']),
            'today_opening':cohort([q for q in opening_rows if q['date']==today]),
            'today_first_positive':cohort([q for q in first_rows if q['date']==today])}

def load_line_drop_observations():
    root=ROOT/'data/odds_snapshots'
    out=[]
    for p in sorted(root.glob('????-??-??.json')):
        d=json.loads(p.read_text())
        for o in d.get('events') or []:
            stamp=timestamp(o.get('generated_at_utc') or d.get('generated_at_utc'))
            if stamp:out.append((p.stem,o,stamp))
    for p in sorted((root/'intraday').glob('????-??-??.json')):
        d=json.loads(p.read_text())
        for o in d.get('observations') or []:
            stamp=timestamp(o.get('generated_at_utc'))
            if stamp:out.append((p.stem,o,stamp))
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pending-only',action='store_true')
    args=parser.parse_args()
    records=[json.loads(p.read_text()) for p in sorted(ARCHIVES.glob('*/*.json'))]
    today=dt.datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    logs=defaultdict(list)
    if LOGS.exists():
        with LOGS.open(newline='',encoding='utf-8') as f:
            for r in csv.DictReader(f):logs[r['game_id']].append(r)
    closing=closing_line_report(records,today)
    pending=pending_report(records,today)
    pending['line_drop_research']=line_drop_report(records,logs,today,load_line_drop_observations(),closing)
    # A no-change 15-minute poll must not trigger a new deployment solely
    # because the report generation timestamp advanced.
    previous={}
    if PENDING.exists():
        try:previous=json.loads(PENDING.read_text())
        except (ValueError,OSError):pass
    comparable=lambda d:{k:v for k,v in d.items() if k!='generated_at_utc'}
    if comparable(previous)!=comparable(pending):
        PENDING.write_text(json.dumps(pending,indent=2)+'\n')
    print(json.dumps({k:pending[k] for k in ('date_eastern','games','player_projections','quotes_priced','positive_selections','mean_expected_roi_percent')}))
    if args.pending_only:return
    result=grade(records,logs,today)
    from acc_model_comparison import compare
    result['experimental_comparison']=compare(records,logs,today)
    result['closing_line_value']=closing
    result['unique_opportunities']=unique_opportunity_report(records,logs,today,result)
    result['entry_research']=entry_research_report(records,logs,today)
    OUT.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'games':result['games'],'players_graded':result['players_graded'],'positive_roi':result['positive_roi']}))
if __name__=='__main__':main()
