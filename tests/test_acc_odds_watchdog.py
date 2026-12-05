import datetime as dt
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from acc_odds_watchdog import recovery_reason

NOW=dt.datetime(2026,12,5,15,0,tzinfo=dt.timezone.utc)
BOARD={'date_eastern':'2026-12-05','games':[{'game_id':'g','tipoff_utc':'2026-12-05T17:00:00Z','teams':[{'players':[{'Player':'Test'}]}]}]}
class WatchdogTests(unittest.TestCase):
    def test_missing_overdue(self):
        self.assertEqual(recovery_reason(BOARD,{},[],NOW),'Initial odds snapshot overdue')
    def test_no_early_or_off_day_recovery(self):
        self.assertIsNone(recovery_reason(BOARD,{},[],NOW-dt.timedelta(hours=3)))
        self.assertIsNone(recovery_reason({**BOARD,'date_eastern':'2026-12-04'},{},[],NOW))
        self.assertIsNone(recovery_reason({**BOARD,'games':[]},{},[],NOW))
    def test_fresh_empty_response_is_valid(self):
        base={'generated_at_utc':'2026-12-05T14:40:00Z','events':[{'schedule_game_id':'g','status':'NO_REQUESTED_BOOK_PROPS_RETURNED','props':[]}]}
        self.assertIsNone(recovery_reason(BOARD,base,[],NOW))
        self.assertIn('Stale',recovery_reason(BOARD,base,[],NOW+dt.timedelta(minutes=26)))
    def test_fresh_intraday_overrides_base(self):
        base={'generated_at_utc':'2026-12-05T13:00:00Z','events':[{'schedule_game_id':'g'}]}
        self.assertIsNone(recovery_reason(BOARD,base,[{'schedule_game_id':'g','generated_at_utc':'2026-12-05T14:55:00Z'}],NOW))
    def test_closing_gap_and_completed_close(self):
        now=NOW+dt.timedelta(minutes=80)
        base={'generated_at_utc':'2026-12-05T15:20:00Z','events':[{'schedule_game_id':'g'}]}
        self.assertIn('Final pregame',recovery_reason(BOARD,base,[],now))
        self.assertIsNone(recovery_reason(BOARD,base,[{'schedule_game_id':'g','generated_at_utc':'2026-12-05T16:05:00Z','phase':'close','status':'ODDS_RETRIEVED'}],now))
        self.assertIsNone(recovery_reason(BOARD,base,[],NOW+dt.timedelta(minutes=111)))

if __name__=='__main__':unittest.main()
