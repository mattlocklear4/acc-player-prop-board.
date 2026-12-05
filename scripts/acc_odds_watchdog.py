#!/usr/bin/env python3
"""Read-only odds publication watchdog. Never calls the odds provider."""
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo
from acc_intraday_odds import initial_collection_due, utc

EASTERN = ZoneInfo('America/New_York')
ROOT = Path(__file__).resolve().parents[1]

def recovery_reason(board, base, observations, now):
    today = now.astimezone(EASTERN).date().isoformat()
    if board.get('date_eastern') != today:
        return None
    if not initial_collection_due(board, now - dt.timedelta(minutes=15)):
        return None
    if not base:
        return 'Initial odds snapshot overdue'
    base_stamp = utc(base.get('generated_at_utc'))
    base_events = {str(e.get('schedule_game_id')): e for e in base.get('events') or []}
    for game in board.get('games') or []:
        if not any(t.get('players') for t in game.get('teams') or []):
            continue
        tip = utc(game.get('tipoff_utc'))
        if not tip or tip.astimezone(EASTERN).date().isoformat() != today:
            continue
        mins = (tip-now).total_seconds()/60
        if mins < 15:
            continue
        gid = str(game.get('game_id'))
        history = [o for o in observations if str(o.get('schedule_game_id')) == gid]
        stamps = [utc(o.get('generated_at_utc')) for o in history]
        if gid in base_events and base_stamp:
            stamps.append(base_stamp)
        stamps = [s for s in stamps if s is not None and s <= now]
        latest = max(stamps, default=None)
        age = (now-latest).total_seconds()/60 if latest else float('inf')
        if age >= 45 and mins > 55:
            return 'Stale or missing per-game observation: ' + gid
        e = base_events.get(gid, {})
        if 15 <= mins <= 45 and age >= 30:
            if not any(o.get('phase') == 'close' and o.get('status') == 'ODDS_RETRIEVED' for o in history):
                return 'Final pregame observation due: ' + gid
    return None

def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default

def main():
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(EASTERN).date().isoformat()
    board = load(ROOT/'data/daily_board.json', {})
    base = load(ROOT/'data/odds_snapshots'/f'{today}.json', {})
    intraday = load(ROOT/'data/odds_snapshots/intraday'/f'{today}.json', {})
    reason = recovery_reason(board, base, intraday.get('observations') or [], now)
    print(reason or 'No recovery due')

if __name__ == '__main__':
    main()
