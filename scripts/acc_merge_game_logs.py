"""Merge current-season CBBD and final ESPN box scores without double-counting.
ESPN identity is a provider ID, not a CBBD athlete ID. No fuzzy player matching.
"""
from collections import defaultdict, Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo
import math
import re

ACC_DISPLAY = {
    'Boston College Eagles':'Boston College','California Golden Bears':'California',
    'Clemson Tigers':'Clemson','Duke Blue Devils':'Duke','Florida State Seminoles':'Florida State',
    'Georgia Tech Yellow Jackets':'Georgia Tech','Louisville Cardinals':'Louisville',
    'Miami Hurricanes':'Miami','NC State Wolfpack':'NC State','North Carolina Tar Heels':'North Carolina',
    'Notre Dame Fighting Irish':'Notre Dame','Pittsburgh Panthers':'Pittsburgh','SMU Mustangs':'SMU',
    'Stanford Cardinal':'Stanford','Syracuse Orange':'Syracuse','Virginia Cavaliers':'Virginia',
    'Virginia Tech Hokies':'Virginia Tech','Wake Forest Demon Deacons':'Wake Forest',
}
SCHOOLS = set(ACC_DISPLAY.values())
FIELDS = ('minutes','points','reb','assists','three_pm')
def n(s): return ''.join(c for c in str(s or '').lower() if c.isalnum())
def school(s):
    x=str(s or '').strip()
    return ACC_DISPLAY.get(x,x if x in SCHOOLS else None)
def valid(r):
    try:
        vals=[float(r[k]) for k in FIELDS]
        return all(math.isfinite(x) and x>=0 for x in vals) and vals[0]>0 and all(x.is_integer() for x in vals[1:])
    except (KeyError,ValueError,TypeError):return False
def opponent_matches(a,b):
    def key(v):
        v=re.sub(r'\bstate\b','st',str(v or '').lower())
        return n(v)
    a,b=key(a),key(b)
    if not a or not b:return False
    aliases={'uconn':'connecticut','uconnhuskies':'connecticuthuskies','ualbany':'albany','ualbanygreatdanes':'albanygreatdanes','olemiss':'mississippi','olemissrebels':'mississippirebels'}
    a,b=aliases.get(a,a),aliases.get(b,b)
    return a==b or (min(len(a),len(b))>=4 and (a.startswith(b) or b.startswith(a)))

def merge_current_games(cbbd,espn,as_of,identity_rows=()):
    """Reconcile provider event IDs and Eastern dates before merging players.

    Cached CBBD dates may be UTC calendar dates. Only a unique opponent/event
    match can shift a legacy date; ambiguous matches are quarantined.
    """
    def in_season(r):
        return str(r.get('season'))=='2027' and '2026-11-01'<=str(r.get('game_date',''))<=as_of
    cbbd=[r for r in cbbd if in_season(r)]
    espn=[r for r in espn if in_season(r) and r.get('source')=='ESPN_UNOFFICIAL' and school(r.get('team'))]
    # Never let target-date player records supply an identity crosswalk.
    links=defaultdict(set);reverse=defaultdict(set)
    for r in [*identity_rows,*(r for r in cbbd if r['game_date']<as_of)]:
        e,a=str(r.get('athlete_source_id') or '').strip(),str(r.get('athlete_id') or '').strip()
        if e.isdigit() and a.isdigit():links[e].add(a);reverse[a].add(e)
    def espn_id(e):
        a=links.get(e,set())
        if len(a)>1:return None
        if len(a)==1:
            aid=next(iter(a))
            if len(reverse[aid])!=1:return None
            return aid
        return 'espn:'+e
    merged=[];issues=defaultdict(list);coverage=defaultdict(Counter)
    def warn(t,day,reason):issues[t].append(day+': '+reason)
    def group(rows):
        out=defaultdict(list)
        for r in rows:
            t=school(r.get('team'));gid=str(r.get('game_id') or '')
            if t and gid:out[t,gid].append(r)
        result={}
        for key,rr in out.items():
            days={x['game_date'] for x in rr}
            opponents={n(x.get('opponent')) for x in rr}
            if len(days)!=1 or len(opponents)!=1 or not next(iter(opponents)):
                warn(key[0],min(days),'ambiguous provider event identity; omitted');continue
            result[key]=rr
        return result
    cg,eg=group(cbbd),group(espn)
    def east_day(rr):
        stamps={str(x.get('game_start_utc') or '') for x in rr}
        if len(stamps)!=1 or not next(iter(stamps)):return None
        try:
            stamp=datetime.fromisoformat(next(iter(stamps)).replace('Z','+00:00'))
            return stamp.astimezone(ZoneInfo('America/New_York')).date().isoformat() if stamp.tzinfo else None
        except ValueError:return None
    def agrees(cr,er):
        # Adjacent-day legacy match must have at least one verified athlete
        # identity AND identical core box-score stats, not just opponent text.
        by_id={str(x.get('athlete_source_id') or ''):x for x in cr if valid(x)}
        return any(valid(x) and str(x.get('athlete_id')) in by_id and
                   all(float(x[k])==float(by_id[str(x['athlete_id'])][k]) for k in FIELDS)
                   for x in er)
    candidates=defaultdict(list);reverse_candidates=defaultdict(list)
    for ck,cr in cg.items():
        cd=east_day(cr) or cr[0]['game_date']
        for ek,er in eg.items():
            if ck[0]!=ek[0] or not opponent_matches(cr[0].get('opponent'),er[0].get('opponent')):continue
            ed=er[0]['game_date']
            delta=(date.fromisoformat(cd)-date.fromisoformat(ed)).days
            if delta==0 or (delta==1 and east_day(cr) is None and agrees(cr,er)):
                candidates[ck].append(ek);reverse_candidates[ek].append(ck)
    pairs={ck:es[0] for ck,es in candidates.items() if len(es)==1 and len(reverse_candidates[es[0]])==1}
    used=set(pairs.values())
    events=[]
    for ck,cr in cg.items():
        if ck in pairs:
            er=eg[pairs[ck]];day=er[0]['game_date']
            if day<as_of:events.append((ck[0],day,cr,er))
        elif candidates[ck]:
            warn(ck[0],cr[0]['game_date'],'ambiguous cross-provider event; omitted')
        else:
            day=east_day(cr) or cr[0]['game_date']
            if day<as_of:events.append((ck[0],day,cr,[]))
    for ek,er in eg.items():
        day=er[0]['game_date']
        if day>=as_of or ek in used:continue
        if reverse_candidates[ek]:
            warn(ek[0],day,'ambiguous cross-provider event; omitted');continue
        # Do not duplicate a possible legacy game when its stats disagree.
        nearby=[cr for ck,cr in cg.items() if ck[0]==ek[0] and ck not in pairs
                and opponent_matches(cr[0].get('opponent'),er[0].get('opponent'))
                and abs((date.fromisoformat(cr[0]['game_date'])-date.fromisoformat(day)).days)<=1]
        if nearby:
            warn(ek[0],day,'unverified adjacent-day provider match; ESPN game omitted');continue
        events.append((ek[0],day,[],er))
    # Once matched to Eastern dates, conflicting same-day identities remain
    # ambiguous. Keep neither rather than accidentally double-counting.
    daily=Counter((t,day) for t,day,cr,er in events)
    for t,day,cr,er in sorted(events,key=lambda x:(x[0],x[1])):
        if daily[t,day]>1:
            warn(t,day,'ambiguous same-day team game after reconciliation; omitted');continue
        seen=set();primary={}
        counts=Counter(str(r.get('athlete_id') or '') for r in cr if valid(r))
        for r in cr:
            aid=str(r.get('athlete_id') or '')
            if not valid(r) or not aid or not r.get('player'):continue
            if counts[aid]!=1:
                warn(t,day,'duplicate CBBD athlete '+aid);continue
            x={**r,'game_date':day,'provider_game_date':r['game_date'],'team':t,'athlete_id':aid,'_source':'CBBD'}
            merged.append(x);seen.add(aid);primary[aid]=x;coverage[t]['CBBD_rows']+=1
        counts=Counter(str(r.get('athlete_id') or '') for r in er if valid(r))
        for r in er:
            eid=str(r.get('athlete_id') or '').strip()
            if not valid(r) or not eid.isdigit() or not r.get('player'):continue
            aid=espn_id(eid)
            if not aid or counts[eid]!=1:
                warn(t,day,'ambiguous ESPN athlete '+eid);continue
            if aid in seen:
                if any(float(r[k])!=float(primary[aid][k]) for k in FIELDS):
                    warn(t,day,'provider stat discrepancy for '+r['player']+'; retained CBBD')
                continue
            # If CBBD contains a same-name player without a verified crosswalk, don't duplicate.
            if any(n(x.get('player'))==n(r['player']) for x in cr if str(x.get('athlete_id'))!=aid):
                warn(t,day,'unverified cross-provider identity for '+r['player']);continue
            merged.append({**r,'team':t,'athlete_id':aid,'athlete_source_id':eid,'_source':'ESPN'})
            seen.add(aid);coverage[t]['ESPN_rows']+=1
        if cr:coverage[t]['CBBD_games']+=1
        if er:coverage[t]['ESPN_games']+=1
        if seen:coverage[t]['merged_games']+=1
    return merged,dict(issues),{k:dict(v) for k,v in coverage.items()}
