import sys, unittest, datetime as dt
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from acc_intraday_odds import budget,candidates,choose,initial_collection_due

class IntradayTests(unittest.TestCase):
    def test_initial_collection(self):
        from zoneinfo import ZoneInfo
        z=ZoneInfo('America/New_York')
        def at(h,m=0):return dt.datetime(2026,11,27,h,m,tzinfo=z)
        def board(h,day='2026-11-27'):
            return {'date_eastern':day,'games':[{'tipoff_utc':at(h).isoformat(),'teams':[{'players':[{}]}]}]}
        self.assertFalse(initial_collection_due(board(19),at(7,59)))
        self.assertTrue(initial_collection_due(board(19),at(8)))
        self.assertTrue(initial_collection_due(board(9),at(7)))
        self.assertFalse(initial_collection_due(board(11),at(11)))
        self.assertFalse(initial_collection_due(board(11,'2026-11-26'),at(9)))
    def test_provider_balance_only(self):
        b={'quota':{'remaining':100,'credits_spent_reported':24}}
        self.assertEqual(budget(b,[],100),50)
        self.assertEqual(budget(b,[{'quota':{'charged':60}}],5000),4950)
        self.assertEqual(budget(b,[],52),2)
        self.assertEqual(budget(b,[],None),0)
        self.assertEqual(budget(b,[],49),0)
    def test_full_slate_and_refresh(self):
        now=dt.datetime(2026,11,27,18,tzinfo=dt.timezone.utc)
        def game(i,mins):
            tip=(now+dt.timedelta(minutes=mins)).isoformat()
            h='School'+i;a='Visitor'+i
            return ({'game_id':i,'home_team':h,'away_team':a,'tipoff_utc':tip,'teams':[{'players':[{}]}]},
                    {'id':i,'home_team':h,'away_team':a,'commence_time':tip},
                    {'event_id':i,'schedule_game_id':i,'home_team':h,'away_team':a,'props':[{}]})
        a,b,c,d,e=[game(str(i),m) for i,m in enumerate((25,120,420,-5,3))]
        base={'generated_at_utc':(now-dt.timedelta(minutes=190)).isoformat(),'events':[a[2],b[2]]}
        board={'games':[x[0] for x in (a,b,c,d,e)]}
        api=[x[1] for x in (a,b,c,d,e)]
        due=candidates(base,board,api,[],now)
        self.assertEqual([(x['event']['event_id'],x['phase']) for x in due],[('2','opening'),('0','close'),('1','refresh')])
        self.assertEqual(len(choose(due,100,base,[],now,board)),3)
        self.assertEqual(len(choose(due,4,base,[],now,board)),1)
        empty={**c[2],'props':[],'status':'NO_REQUESTED_BOOK_PROPS_RETURNED','generated_at_utc':(now-dt.timedelta(minutes=30)).isoformat()}
        self.assertEqual(candidates(base,board,api,[empty],now)[0]['phase'],'opening')
        self.assertNotIn('2',[x['event']['event_id'] for x in candidates(base,board,api,[{**empty,'generated_at_utc':now.isoformat()}],now)])
        self.assertEqual(candidates(base,board,api,[],now,'2')[0]['phase'],'manual')
        self.assertEqual(candidates(base,board,api+[dict(c[1],id='ambiguous')],[],now,'2'),[])
        self.assertEqual(candidates(base,board,[dict(c[1],commence_time=b[1]['commence_time'])],[],now,'2'),[])

    def test_bounded_tip_tolerance_and_earliest_cutoff(self):
        now=dt.datetime(2026,12,12,16,0,tzinfo=dt.timezone.utc)
        tip=now+dt.timedelta(hours=1)
        game={'game_id':'unc','home_team':'Georgetown Hoyas','away_team':'North Carolina Tar Heels','tipoff_utc':tip.isoformat(),'teams':[{'players':[{}]}]}
        event={'id':'unc-api','home_team':'North Carolina Tar Heels','away_team':'Georgetown Hoyas','commence_time':(tip-dt.timedelta(minutes=15)).isoformat()}
        board={'games':[game]}
        logs=[]
        due=candidates({},board,[event],[],now,diagnostics=logs)
        self.assertEqual(len(due),1)
        self.assertEqual(due[0]['tip'],tip)
        self.assertEqual(due[0]['cutoff'],tip-dt.timedelta(minutes=15))
        self.assertEqual(logs[0]['reason'],'SELECTABLE')
        self.assertEqual(candidates({},board,[event,dict(event,id='duplicate')],[],now),[])
        logs=[]
        self.assertEqual(candidates({},board,[dict(event,commence_time=(tip+dt.timedelta(minutes=31)).isoformat())],[],now,diagnostics=logs),[])
        self.assertEqual(logs[0]['reason'],'PROVIDER_TIME_MISMATCH')
        self.assertEqual(candidates({},board,[event],[],tip-dt.timedelta(minutes=20)),[])
        self.assertEqual(candidates({},board,[event],[],tip-dt.timedelta(minutes=10)),[])
        known={'event_id':'unc-api','schedule_game_id':'unc','home_team':event['home_team'],'away_team':event['away_team'],'props':[{}]}
        base={'events':[known],'generated_at_utc':(now-dt.timedelta(minutes=60)).isoformat()}
        self.assertEqual(candidates(base,board,[event],[],now)[0]['phase'],'close')
        logs=[]
        self.assertEqual(candidates({},board,[],[],now,diagnostics=logs),[])
        self.assertEqual(logs[0]['reason'],'PROVIDER_MATCHUP_NOT_FOUND')

    def test_existing_markets_are_resampled_on_half_hour_schedule(self):
        now=dt.datetime(2026,12,2,15,tzinfo=dt.timezone.utc)
        tip=(now+dt.timedelta(hours=8)).isoformat()
        game={'game_id':'g','home_team':'School One','away_team':'School Two','tipoff_utc':tip,'teams':[{'players':[{}]}]}
        event={'id':'api','home_team':'School One','away_team':'School Two','commence_time':tip}
        old={'event_id':'api','schedule_game_id':'g','home_team':'School One','away_team':'School Two','props':[{}]}
        board={'games':[game]}
        for age,expected in [(15,[]),(30,['refresh'])]:
            base={'generated_at_utc':(now-dt.timedelta(minutes=age)).isoformat(),'events':[old]}
            self.assertEqual([x['phase'] for x in candidates(base,board,[event],[],now)],expected)

if __name__=='__main__':unittest.main()
