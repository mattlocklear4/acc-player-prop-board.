import unittest
import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from acc_grade_pregame import grade, pending_report

class TestGrade(unittest.TestCase):
    def test_latest_pregame_and_positive_only(self):
        date='2026-11-25';gid='espn_event_1';tip=date+'T20:00:00Z';odds=date+'T16:00:00Z'
        def record(hour,edge,projection):
            stamp=date+f'T{hour}:00:00Z'
            game={'game_id':gid,'tipoff_utc':tip,'teams':[{'team':'Duke','players':[{'Player':'Test Player','KenPomPoints':projection,'ModelVersion':'v2'}]}]}
            q={'game_id':gid,'team':'Duke','player':'Test Player','market':'Points','bookmaker':'fanduel','side':'over','line':14.5,'american_odds':-110,'projection':projection,'model_version':'v2','win_probability':.6,'expected_roi_percent':edge,'projection_utc':stamp,'odds_snapshot_utc':odds,'quote_updated_utc':odds}
            return {'date_eastern':date,'captured_at_utc':stamp,'projection_utc':stamp,'odds_snapshot_utc':odds,'game':game,'quotes':[q]}
        logs={'espn_1':[{'game_date':date,'source':'ESPN_UNOFFICIAL','team':'Duke Blue Devils','player':'Test Player','points':'18'}]}
        a=grade([record('17',-1,14),record('18',12,17),record('21',30,30)],logs,'2026-11-26')
        self.assertEqual(a['players_graded'],1)
        self.assertEqual(a['projection_metrics']['Points']['mae'],1)
        self.assertEqual(a['positive_roi']['wins'],1)
        self.assertEqual(a['by_tier']['10–20%']['settled'],1)
        self.assertAlmostEqual(a['positive_roi']['roi_percent'],90.91)
        self.assertEqual(grade([record('18',12,17)],{},'2026-11-26')['positive_roi']['settled'],0)
        self.assertEqual(grade([record('18',12,17)],logs,date)['quotes_priced'],0)

    def test_pending_matches_next_day_selection(self):
        date='2026-11-25';gid='espn_event_1';tip=date+'T20:00:00Z';odds=date+'T16:00:00Z'
        def rec(hour,edge,version='v4'):
            stamp=date+f'T{hour}:00:00Z'
            q={'game_id':gid,'team':'Duke','player':'Test Player','market':'Points','bookmaker':'fanduel','side':'over','line':14.5,'american_odds':-110,'projection':17,'model_version':version,'win_probability':.6,'expected_roi_percent':edge,'projection_utc':stamp,'odds_snapshot_utc':odds,'quote_updated_utc':odds}
            return {'date_eastern':date,'captured_at_utc':stamp,'projection_utc':stamp,'odds_snapshot_utc':odds,'game':{'game_id':gid,'tipoff_utc':tip,'teams':[{'team':'Duke','players':[{'Player':'Test Player','KenPomPoints':17}]}]},'quotes':[q]}
        old=rec('17',-1,'v3');latest=rec('18',12);invalid=rec('21',99)
        latest['quotes'].append(dict(latest['quotes'][0])) # duplicate must not count
        records=[old,latest,invalid]
        p=pending_report(records,date)
        self.assertEqual(p['games'],1)
        self.assertEqual(p['player_projections'],1)
        self.assertEqual(p['quotes_priced'],1)
        self.assertEqual(p['positive_selections'],1)
        self.assertEqual(p['mean_expected_roi_percent'],12)
        self.assertEqual(p['by_model_version']['v4']['selections'],1)
        self.assertEqual(p['positive_selections'],grade(records,{},'2026-11-26')['positive_roi']['selections'])
        self.assertEqual(grade(records,{},date)['positive_roi']['selections'],0)
        self.assertEqual(pending_report(records,'2026-11-26')['status'],'NO_ARCHIVES')
        self.assertIsNone(pending_report([old],date)['mean_expected_roi_percent'])

class GameIdentityTests(unittest.TestCase):
    def test_verified_alias_deduplicates_and_keeps_priced_capture(self):
        from acc_game_identity import load_aliases,canonical_record
        from acc_grade_pregame import select_snapshots
        date='2026-11-26';tip='2026-11-26T20:30:00Z'
        a={'date_eastern':date,'game':{'game_id':'espn_event_401920537','home_team':'Michigan Wolverines','away_team':'Miami Hurricanes','tipoff_utc':tip},'captured_at_utc':date+'T17:01:00Z','projection_utc':date+'T17:00:00Z','odds_snapshot_utc':date+'T15:54:00Z','quotes':[{'game_id':'espn_event_401920537'}]}
        b={**a,'game':{'game_id':'378713','home_team':'Michigan','away_team':'Miami','tipoff_utc':tip},'captured_at_utc':date+'T19:01:00Z','projection_utc':date+'T19:00:00Z','quotes':[]}
        latest,priced,issues=select_snapshots([a,b],lambda d:d==date)
        key=(date,'espn_event_401920537')
        self.assertEqual(len(latest),1)
        self.assertEqual(latest[key][1]['game']['provider_game_id'],'378713')
        self.assertEqual(priced[key][1]['projection_utc'],a['projection_utc'])
        self.assertEqual(b['game']['game_id'],'378713')
        self.assertEqual(issues,[])
        for g in ({**b['game'],'home_team':'Other school'},{**b['game'],'tipoff_utc':date+'T21:30:00Z'}):
            self.assertEqual(canonical_record({**b,'game':g},load_aliases())['game']['game_id'],'378713')


class CommonCohortTests(unittest.TestCase):
    def test_same_sample_duplicate_books_and_missing_models(self):
        from acc_model_comparison import compare, COMMON_VERSIONS
        date='2026-11-25';gid='espn_event_1';stamp=date+'T17:00:00Z';odds=date+'T16:00:00Z'
        versions=COMMON_VERSIONS[1:]
        def player(name,complete):
            return {'Player':name,'KenPomPoints':10,'ExperimentalModels':{v:{'KenPomPoints':12} for v in (versions if complete else versions[:-1])}}
        def quote(name,book,side,prob):
            return {'game_id':gid,'team':'Duke','player':name,'market':'Points','bookmaker':book,'side':side,'line':11.5,'american_odds':-110,'win_probability':prob,'expected_roi_percent':10,'projection_utc':stamp,'odds_snapshot_utc':odds,'quote_updated_utc':odds}
        base=[quote('Test Player',book,side,.6 if side=='over' else .4) for book in ('fanduel','draftkings') for side in ('over','under')]
        base.append(quote('Missing Model','fanduel','over',.6))
        exp={v:[{**q,'win_probability':.7 if q['side']=='over' else .3} for q in base if v!=versions[-1] or q['player']!='Missing Model'] for v in versions}
        r={'date_eastern':date,'captured_at_utc':stamp,'projection_utc':stamp,'odds_snapshot_utc':odds,'game':{'game_id':gid,'tipoff_utc':date+'T20:00:00Z','teams':[{'team':'Duke','players':[player('Test Player',True),player('Missing Model',False)]}]},'quotes':base,'experimental_quotes':exp}
        logs={'espn_1':[{'game_date':date,'source':'ESPN_UNOFFICIAL','team':'Duke Blue Devils','player':name,'points':'13'} for name in ('Test Player','Missing Model')]}
        c=compare([r],logs,'2026-11-26')['common_cohort']
        self.assertEqual(c['paired_players'],1)
        self.assertEqual(c['paired_settled_quote_sides'],4)
        self.assertEqual(c['unique_outcomes'],1)
        self.assertEqual(c['projection_games'],1)
        self.assertEqual(c['models']['v4']['projection_metrics']['Points']['mae'],3)
        self.assertEqual(c['models'][versions[-1]]['projection_metrics']['Points']['mae'],1)
        self.assertEqual(c['models']['v4']['calibration']['n'],1)
        self.assertEqual(c['models']['v4']['calibration']['brier'],.16)
        self.assertEqual(c['models'][versions[-1]]['calibration']['brier'],.09)
        self.assertEqual(c['models']['v4']['positive_roi']['settled'],4)
        self.assertEqual(sum(x['n'] for x in c['models']['v4']['reliability']),1)
        self.assertEqual(compare([r],logs,date)['common_cohort']['paired_players'],0)
        self.assertEqual(compare([],{},'2026-11-26')['common_cohort']['unique_outcomes'],0)


class ClosingLineTests(unittest.TestCase):
    def test_fresh_same_line_price_and_changed_line(self):
        from acc_grade_pregame import closing_line_report
        date='2026-11-25';gid='espn_event_1';tip=date+'T20:00:00Z'
        def rec(time,price,line=5.5,edge=10,side='over',updated=None):
            stamp=date+'T'+time+':00Z';update=date+'T'+(updated or time)+':00Z'
            q={'game_id':gid,'team':'Duke','player':'Test Player','market':'Assists','bookmaker':'fanduel','side':side,'line':line,'american_odds':price,'expected_roi_percent':edge,'win_probability':.6,'projection_utc':stamp,'odds_snapshot_utc':stamp,'quote_updated_utc':update}
            return {'date_eastern':date,'captured_at_utc':stamp,'projection_utc':stamp,'odds_snapshot_utc':stamp,'game':{'game_id':gid,'tipoff_utc':tip},'quotes':[q]}
        early=rec('16:00',-115)
        close=rec('19:45',-176,edge=-1)
        report=closing_line_report([close,early,early], '2026-11-26')
        self.assertEqual(report['models']['v4']['signals'],1)
        self.assertEqual(report['overall']['matched'],1)
        self.assertAlmostEqual(report['rows'][0]['price_clv_pp'],10.2797,places=3)
        self.assertEqual(report['rows'][0]['direction'],'positive')
        self.assertEqual(report['rows'][0]['minutes_before_tip'],15)
        row=closing_line_report([early,rec('19:45',100,6.5,-1)],'2026-11-26')['rows'][0]
        self.assertEqual(row['direction'],'line_favorable')
        self.assertIsNone(row['price_clv_pp'])
        row=closing_line_report([rec('16:00',-110,6.5,10,'under'),rec('19:45',-110,5.5,-1,'under')],'2026-11-26')['rows'][0]
        self.assertEqual(row['line_movement'],1)
        self.assertEqual(row['direction'],'line_favorable')
        for records,status in [([early],'no_later_observation'),([early,rec('18:00',-176)],'stale_last_quote'),([early,rec('19:45',-176,updated='16:00')],'stale_last_quote'),([early,rec('20:01',-176)],'no_later_observation')]:
            self.assertEqual(closing_line_report(records,'2026-11-26')['rows'][0]['status'],status)
        self.assertEqual(closing_line_report([early,close],date)['overall']['signals'],0)

 
class UniqueOpportunityRegressionTests(unittest.TestCase):
    def test_one_market_across_books_lines_and_sides_without_outcome_selection(self):
        from acc_grade_pregame import unique_rows, unique_model_summary
        def q(book, line, side, edge, result, pnl, market='Points', gid='g1'):
            return dict(date='2026-11-27',game_id=gid,team='Duke',player='Example Player',
                        market=market,bookmaker=book,line=line,side=side,american_odds=-110,
                        expected_roi_percent=edge,win_probability=.6,result=result,profit_units=pnl)
        rows=[q('a',10.5,'over',12,'win',.909091),
              q('b',10.5,'over',15,'win',.909091),
              q('c',11.5,'under',20,'loss',-1),
              q('a',4.5,'over',7,'win',.909091,'Rebounds'),
              q('a',10.5,'over',9,'ungraded',None,gid='g2'),
              q('b',10.5,'over',-2,'win',.909091,gid='g3')]
        picked=unique_rows(rows)
        self.assertEqual(len(picked),3)
        self.assertEqual(next(x for x in picked if x['market']=='Points' and x['game_id']=='g1')['bookmaker'],'c')
        report=unique_model_summary(rows)
        self.assertEqual(report['positive_roi']['settled'],2)
        self.assertEqual(report['positive_roi']['wins'],1)
        self.assertEqual(report['positive_roi']['losses'],1)
        self.assertEqual(report['duplicates_removed'],2)
        self.assertEqual(report['by_tier']['20–30%']['losses'],1)

    def test_ties_are_stable_and_ungraded_best_is_not_replaced(self):
        from acc_grade_pregame import unique_rows
        a=dict(date='2026-11-27',game_id='g',team='Duke',player='Example',market='Points',
               bookmaker='a',line=10.5,side='over',american_odds=-110,expected_roi_percent=10,result='ungraded')
        b={**a,'bookmaker':'b','result':'win'}
        self.assertEqual(unique_rows([b,a]),[a])
        self.assertEqual(unique_rows([a,b]),[a])

class FinalIdentityRegressionTests(unittest.TestCase):
    def test_short_school_and_verified_name_variant(self):
        from acc_grade_daily import resolve_actual, team_matches
        from unittest.mock import patch
        date='2026-12-01';gid='espn_event_1'
        self.assertTrue(team_matches('SMU','SMU Mustangs'))
        self.assertFalse(team_matches('Virginia','Virginia Tech Hokies'))
        logs={'espn_1':[dict(game_date=date,source='ESPN_UNOFFICIAL',team='SMU Mustangs',player='Alternate Name',athlete_id='123',points='8')]}
        with patch('acc_grade_daily.athlete_crosswalk',return_value={'456':'123'}):
            a,status=resolve_actual(logs,date,gid,'SMU','Original Name','456')
            self.assertEqual(status,'matched')
            self.assertEqual(a['points'],'8')
        self.assertEqual(resolve_actual(logs,date,gid,'SMU','Absent')[1],'not_listed_in_final_stats')
        self.assertEqual(resolve_actual({},date,gid,'SMU','Absent')[1],'final_boxscore_not_collected')
        with patch('acc_grade_daily.participation_evidence',return_value={'espn_1':[dict(date=date,team='SMU Mustangs',player='Absent',status='did_not_play')]}):
            self.assertEqual(resolve_actual(logs,date,gid,'SMU','Absent')[1],'confirmed_did_not_play')
        self.assertEqual(resolve_actual({'espn_1':logs['espn_1']*2},date,gid,'SMU','Alternate Name')[1],'ambiguous_player_identity')

class FirstEntryResearchTests(unittest.TestCase):
    def test_first_qualifying_quote_is_locked_and_consensus_exact(self):
        from acc_grade_pregame import entry_research_report
        from acc_combined_model import ACTIVE_VERSION, VERSION
        date='2026-12-01';gid='espn_event_1';tip=date+'T20:00:00Z'
        def record(hour,line,edge,agree=True):
            stamp=date+f'T{hour}:00:00Z'
            q=dict(game_id=gid,team='Duke',player='Test Player',market='Assists',bookmaker='fanduel',
                   side='over',line=line,american_odds=-110,win_probability=.6,expected_roi_percent=edge,
                   projection_utc=stamp,odds_snapshot_utc=stamp,quote_updated_utc=stamp)
            return dict(date_eastern=date,captured_at_utc=stamp,projection_utc=stamp,odds_snapshot_utc=stamp,
                        game=dict(game_id=gid,tipoff_utc=tip),quotes=[dict(q,expected_roi_percent=10 if agree else -1)],
                        experimental_quotes={VERSION:[q],ACTIVE_VERSION:[q]})
        early=record('16',3.5,12,False)
        later=record('18',4.5,25)
        invalid=record('21',1.5,90)
        logs={'espn_1':[dict(game_date=date,source='ESPN_UNOFFICIAL',team='Duke Blue Devils',player='Test Player',assists='4')]}
        report=entry_research_report([later,invalid,early,early],logs,'2026-12-02')['strategies']
        for name in ('all_v12','assists_only','edge_10_to_20'):
            self.assertEqual(report[name]['positive_roi']['wins'],1)
            self.assertEqual(report[name]['positive_roi']['settled'],1)
        self.assertEqual(report['three_model_consensus']['positive_roi']['losses'],1)


class LineDropTimingTests(unittest.TestCase):
    def test_opening_market_locked_even_when_negative_and_later_edge_separate(self):
        from acc_grade_pregame import line_drop_report
        from acc_grade_daily import timestamp
        from acc_combined_model import ACTIVE_VERSION
        date='2026-12-02';gid='espn_event_1';tip=date+'T23:00:00Z'
        def observation(hour,props,status='ODDS_RETRIEVED'):
            t=date+'T'+hour+':00Z'
            return (date,dict(schedule_game_id=gid,home_team='Duke',away_team='Other',tipoff_utc=tip,status=status,props=props),timestamp(t))
        def prop(player,book='fanduel'):
            return dict(player=player,bookmaker=book,market='player_assists')
        def record(hour,edge1,edge2,odds_hour=None):
            t=date+'T'+hour+':00Z';o=date+'T'+(odds_hour or hour)+':00Z'
            quotes=[dict(game_id=gid,team='Duke',player=player,market='Assists',bookmaker='fanduel',side='over',line=3.5,american_odds=-110,win_probability=.6,expected_roi_percent=edge,projection_utc=t,odds_snapshot_utc=o,quote_updated_utc=o) for player,edge in [('Opening Player',edge1),('Later Player',edge2)]]
            return dict(date_eastern=date,captured_at_utc=t,projection_utc=t,odds_snapshot_utc=o,game=dict(game_id=gid,tipoff_utc=tip),experimental_quotes={ACTIVE_VERSION:quotes})
        props=[prop('Opening Player'),prop('Later Player')]
        obs=[observation('13:00',[],'NO_REQUESTED_BOOK_PROPS_RETURNED'),observation('13:30',[],'REQUEST_FAILED'),observation('14:00',props),observation('15:00',props+[prop('Opening Player','betonlineag')])]
        early=record('14:00',12,-5);repeat=record('14:30',30,20,'14:00');late=record('15:00',-5,20)
        logs={'espn_1':[dict(game_date=date,source='ESPN_UNOFFICIAL',team='Duke Blue Devils',player=p,assists='4') for p in ('Opening Player','Later Player')]}
        r=line_drop_report([late,repeat,early,early],logs,'2026-12-03',obs)
        self.assertEqual(r['opening']['overall']['selections'],1)
        self.assertEqual(r['opening']['overall']['wins'],1)
        self.assertEqual(r['opening']['overall']['mean_expected_roi_percent'],12)
        self.assertEqual(r['first_positive']['overall']['selections'],2)
        self.assertEqual(r['later_positive']['overall']['selections'],1)
        self.assertEqual(r['opening']['overall']['mean_minutes_to_nonpositive'],60)
        self.assertEqual(r['book_drops']['fanduel']['mean_window_minutes'],60)
        self.assertEqual(r['book_drops']['betonlineag']['mean_window_minutes'],60)
        self.assertIn('09:00',r['opening']['by_hour'])
        self.assertEqual(line_drop_report([early],{},date,obs)['today_opening']['overall']['settled'],0)
