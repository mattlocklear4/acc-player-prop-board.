"""Isolated totals-feed diagnostic; no model, archive or production board changes."""
import json,os,math,re,statistics,time,urllib.parse,urllib.request,urllib.error
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo

BOOKS={'draftkings':'Draft Kings','bovada':'Bovada'}
EXTRA=['fanduel','betmgm','betrivers','betonlineag','betus','mybookieag','espnbet','hardrockbet']
ET=ZoneInfo('America/New_York')
def now():return datetime.now(timezone.utc)
def dt(s):return datetime.fromisoformat(s.replace('Z','+00:00'))
def norm(s):return re.sub('[^a-z0-9]','',str(s or '').lower())
def numeric(x):return type(x) in (float,int) and math.isfinite(x)
def stamp(t):return t.isoformat(timespec='seconds').replace('+00:00','Z')
def req(url,headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=35) as r:
            return json.load(r),dict((k.lower(),v) for k,v in r.headers.items()),now()
    except urllib.error.HTTPError as e:raise RuntimeError('Provider HTTP '+str(e.code)) from None
    except Exception:raise RuntimeError('Provider request failed') from None
def cb(endpoint,params={}):
    return req('https://api.collegebasketballdata.com/'+endpoint+'?'+urllib.parse.urlencode(params),{'Authorization':'Bearer '+os.environ['CBBD_API_KEY'],'Accept':'application/json'})
def odds(endpoint,params={}):
    return req('https://api.the-odds-api.com/v4/'+endpoint+'?'+urllib.parse.urlencode({'apiKey':os.environ['ODDS_API_KEY'],**params}),{'Accept':'application/json'})
def team_index(teams,schedule=()):
    index=defaultdict(set)
    for t in teams:
        id=t.get('id');school=t.get('school');mascot=t.get('mascot')
        if id is None or not school:continue
        for name in [school, str(school)+' '+str(mascot or ''),t.get('abbreviation')]:
            if name:index[norm(name)].add(id)
    for g in schedule:
        for side in ('home','away'):
            id=g.get(side+'TeamId');name=g.get(side+'Team')
            if id is not None and name:index[norm(name)].add(id)
    # Explicit school/mascot aliases; resolve only if exactly one directory identity.
    groups=[
      ('Western Illinois','Western Illinois Leathernecks'),
      ('Houston Christian','Houston Christian Huskies','Houston Baptist','Houston Baptist Huskies'),
      ('Washington State','Washington St.','Washington State Cougars','Washington St Cougars'),
      ('Murray State','Murray St.','Murray State Racers','Murray St Racers'),
      ('Montana State','Montana St.','Montana State Bobcats','Montana St Bobcats'),
      ('South Dakota','South Dakota Coyotes'),
      ('Binghamton','Binghamton Bearcats'),
      ('Fairleigh Dickinson','Fairleigh Dickinson Knights','FDU','FDU Knights'),
      ('Lindenwood','Lindenwood Lions'),
      ('Missouri State','Missouri St.','Missouri State Bears','Missouri St Bears'),
      ('Chicago State','Chicago St.','Chicago State Cougars','Chicago St Cougars'),
      ('Evansville','Evansville Purple Aces'),
      ('Montana','Montana Grizzlies'),
      ('Arizona State','Arizona St.','Arizona State Sun Devils','Arizona St Sun Devils'),
      ('Southeast Missouri','Southeast Missouri State','SE Missouri State','Southeast Missouri State Redhawks','Southeast Missouri Redhawks','SE Missouri State Redhawks','SE Missouri St. Redhawks','SEMO Redhawks'),
      ('Wichita State','Wichita St.','Wichita State Shockers','Wichita St Shockers'),
      ('Florida A&M','Florida A&M Rattlers','Florida AM'),
      ('Kennesaw State','Kennesaw St.','Kennesaw State Owls','Kennesaw St Owls'),
      ('Rider','Rider Broncs'),
      ('Connecticut','UConn','Connecticut Huskies','UConn Huskies'),
      ('NC State','North Carolina State','NC State Wolfpack','North Carolina State Wolfpack')]
    for group in groups:
        ids=set().union(*(index.get(norm(x),set()) for x in group))
        if len(ids)==1:
            for x in group:index[norm(x)]=set(ids)
    # Explicit reviewed provider spelling alternatives.
    for a,b in [('Connecticut Huskies','UConn Huskies'),('NC State Wolfpack','North Carolina State Wolfpack'),('Southeast Missouri State Redhawks','Southeast Missouri Redhawks'),('Houston Baptist Huskies','Houston Christian Huskies'),('Fairleigh Dickinson Knights','FDU Knights'),('Miami Hurricanes','Miami (FL) Hurricanes')]:
        ids=index.get(norm(a),set())|index.get(norm(b),set())
        if len(ids)==1:index[norm(a)]=set(ids);index[norm(b)]=set(ids)
    return index
def unique_team(index,name):
    ids=index.get(norm(name),set())
    return next(iter(ids)) if len(ids)==1 else None
def match(schedule,events,index,at):
    pairs=defaultdict(list);seen=Counter()
    for g in schedule:
        if g.get('season')!=2027 or not g.get('homeConference') or not g.get('awayConference') or g.get('status') not in ('scheduled','created','pre','pregame') or g.get('startTimeTbd') or dt(g['startDate'])<=at:continue
        pairs[g['homeTeamId'],g['awayTeamId']].append(g)
    found={}
    for e in events:
        if dt(e['commence_time'])<=at:continue
        h,a=unique_team(index,e['home_team']),unique_team(index,e['away_team'])
        if h is None or a is None:
            seen['unmapped_team']+=1
            if h is None:seen['unmapped:'+e['home_team']]+=1
            if a is None:seen['unmapped:'+e['away_team']]+=1
            continue
        candidates=[g for g in pairs.get((h,a),[]) if abs((dt(g['startDate'])-dt(e['commence_time'])).total_seconds())<=900]
        if len(candidates)!=1:seen['no_unique_oriented_tip_match']+=1;continue
        g=candidates[0]
        if g['id'] in found:seen['duplicate_event']+=1;found[g['id']]=None
        else:found[g['id']]=(g,e)
    return {k:v for k,v in found.items() if v is not None},dict(seen),sum(map(len,pairs.values()))
def quote(b,at):
    ms=[m for m in b.get('markets',[]) if m.get('key')=='totals']
    if len(ms)!=1:return None
    m=ms[0];o=m.get('outcomes',[])
    if len(o)!=2 or {v.get('name') for v in o}!={'Over','Under'}:return None
    x={v['name']:v for v in o}
    if not numeric(x['Over'].get('point')) or x['Over']['point']!=x['Under'].get('point'):return None
    prices=[x[k].get('price') for k in ('Over','Under')]
    if not all(numeric(p) and abs(p)>=100 for p in prices):return None
    try:
        age=(at-dt(m['last_update'])).total_seconds()
        if age< -30: return None
    except (KeyError,ValueError,TypeError):age=None
    return {'point':x['Over']['point'],'age':age,'prices':prices}
def med(xs):return round(statistics.median(xs),2) if xs else None
def report(rows):
    d=[r['odds']-r['cb'] for r in rows if numeric(r['odds']) and numeric(r['cb'])]
    a=[abs(x) for x in d];age=[r['age'] for r in rows if numeric(r['age'])]
    return {'matched_quotes':len(d),'exact':sum(x==0 for x in d),'within_half':sum(x<=.5 for x in a),'one_plus':sum(x>=1 for x in a),'two_plus':sum(x>=2 for x in a),'mean_abs_difference':round(statistics.mean(a),3) if a else None,'max_abs_difference':max(a,default=None),'odds_market_age_median_seconds':med(age),'odds_market_age_max_seconds':max(age,default=None)}
def snapshot(teams):
    start=now();end=start+timedelta(days=2);params={'season':2027,'startDateRange':stamp(start),'endDateRange':stamp(end)}
    games,_,_=cb('games',params);lines,_,ct=cb('lines',params)
    events,h,ot=odds('sports/basketball_ncaab/odds/',{'bookmakers':','.join([*BOOKS,*EXTRA]),'markets':'totals','oddsFormat':'american','dateFormat':'iso','commenceTimeFrom':stamp(start),'commenceTimeTo':stamp(end)})
    if not all(isinstance(x,list) and len(x)<3000 for x in (games,lines,events)):raise ValueError('Unexpected response or cap')
    if abs((ot-ct).total_seconds())>60:raise ValueError('Receipts too far apart')
    matched,excluded,eligible=match(games,events,team_index(teams,games),max(ct,ot))
    idx=defaultdict(list)
    for r in lines:idx[r['gameId']].append(r)
    coverage=Counter();cbcoverage=Counter();rows=[];book_rows=defaultdict(list)
    # Coverage for all valid upcoming CBBD game identities, including unmatched Odds API games.
    valid=[g for g in games if g.get('season')==2027 and g.get('homeConference') and g.get('awayConference') and g.get('status') in ('scheduled','created','pre','pregame') and not g.get('startTimeTbd') and dt(g['startDate'])>max(ct,ot)]
    def cb_quote(g,provider):
        rs=idx[g['id']]
        if len(rs)!=1:return None
        r=rs[0]
        if r.get('homeTeamId')!=g['homeTeamId'] or r.get('awayTeamId')!=g['awayTeamId'] or not r.get('startDate') or dt(r['startDate'])!=dt(g['startDate']):return None
        ls=[l for l in r.get('lines',[]) if l.get('provider')==provider]
        return ls[0]['overUnder'] if len(ls)==1 and numeric(ls[0].get('overUnder')) else None
    for g in valid:
        for p in [*BOOKS.values(),'ESPN BET']:
            if numeric(cb_quote(g,p)):cbcoverage[p]+=1
    for gid,(g,e) in matched.items():
        books=defaultdict(list)
        for b in e.get('bookmakers',[]):books[b['key']].append(b)
        for key,bs in books.items():
            q=quote(bs[0],ot) if len(bs)==1 else None
            if not q:continue
            coverage[key]+=1
            if key not in BOOKS:continue
            c=cb_quote(g,BOOKS[key])
            if not numeric(c):continue
            r={'id':gid,'book':key,'cb':c,'odds':q['point'],'age':q['age'],'prices':q['prices']}
            rows.append(r);book_rows[key].append(r)
    return rows,{'captured_at_et':ot.astimezone(ET).isoformat(),'source_receipt_gap_seconds':round((ot-ct).total_seconds(),2),'eligible_cbbd_games':eligible,'odds_events_returned':len(events),'identity_matched_games':len(matched),'unmatched':excluded,'cbbd_game_coverage':dict(cbcoverage),'odds_api_matched_game_coverage':dict(coverage),'same_book_comparison':{k:report(book_rows[k]) for k in BOOKS},'combined':report(rows),'odds_credits_used':h.get('x-requests-last'),'odds_credits_remaining':h.get('x-requests-remaining'),'matched_price_pairs':len(rows),'both_minus110':sum(r['prices']==[-110,-110] for r in rows)}
def change(a,b):
    a={(r['id'],r['book']):r for r in a};b={(r['id'],r['book']):r for r in b};ids=a.keys()&b.keys()
    return {'repeated_pairs':len(ids),'cbbd_changed':sum(a[k]['cb']!=b[k]['cb'] for k in ids),'odds_api_changed':sum(a[k]['odds']!=b[k]['odds'] for k in ids),'odds_only_changed':sum(a[k]['cb']==b[k]['cb'] and a[k]['odds']!=b[k]['odds'] for k in ids),'cbbd_only_changed':sum(a[k]['cb']!=b[k]['cb'] and a[k]['odds']==b[k]['odds'] for k in ids)}
def main():
    if not all(os.environ.get(k) for k in ('CBBD_API_KEY','ODDS_API_KEY')):raise SystemExit('Required existing secret missing')
    info,_,_=cb('info')
    if info.get('remainingCalls') is not None and info['remainingCalls']<1005:raise SystemExit('CBBD reserve protected')
    _,h,_=odds('sports',{'all':'false'})
    if int(h.get('x-requests-remaining','0'))<102:raise SystemExit('Odds API reserve protected')
    teams,_,_=cb('teams')
    if not isinstance(teams,list) or not team_index(teams):raise ValueError('Team directory schema mismatch')
    a,s=snapshot(teams);print('AUDIT_SNAPSHOT '+json.dumps(s),flush=True)
    # Scheduled limited trial: one second observation after 90 seconds.
    if os.getenv('AUDIT_REPEAT')=='true':
        time.sleep(90)
        b,t=snapshot(teams);print('AUDIT_SNAPSHOT '+json.dumps(t),flush=True)
        print('AUDIT_CHANGE '+json.dumps(change(a,b)),flush=True)
if __name__=='__main__':main()
