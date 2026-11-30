import unittest
from research.market_source_audit import team_index,match,dt,quote,report,change
class FeedAuditTests(unittest.TestCase):
    def test_identity_and_orientation(self):
        idx=team_index([{'id':1,'school':'North Carolina','mascot':'Tar Heels'},{'id':2,'school':'North Carolina State','mascot':'Wolfpack'}])
        g={'id':12,'season':2027,'homeTeamId':1,'awayTeamId':2,'homeConference':'ACC','awayConference':'ACC','status':'scheduled','startDate':'2026-12-01T23:00:00Z'}
        e={'home_team':'North Carolina Tar Heels','away_team':'NC State Wolfpack','commence_time':'2026-12-01T23:05:00Z'}
        self.assertEqual(set(match([g],[e],idx,dt('2026-12-01T20:00:00Z'))[0]),{12})
        self.assertFalse(match([g],[dict(e,home_team=e['away_team'],away_team=e['home_team'])],idx,dt('2026-12-01T20:00:00Z'))[0])
        self.assertFalse(match([g],[e,e],idx,dt('2026-12-01T20:00:00Z'))[0])
    def test_quote_and_change(self):
        m={'key':'totals','last_update':'2026-12-01T20:00:00Z','outcomes':[{'name':'Over','point':140.5,'price':-115},{'name':'Under','point':140.5,'price':-105}]}
        self.assertEqual(quote({'markets':[m]},dt('2026-12-01T20:01:00Z'))['age'],60)
        a=[{'id':1,'book':'draftkings','cb':140.5,'odds':140.5,'age':60}]
        b=[dict(a[0],odds=141.5)]
        self.assertEqual(report(b)['one_plus'],1)
        self.assertEqual(change(a,b)['odds_only_changed'],1)
if __name__=='__main__':unittest.main()
