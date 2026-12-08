"""Read-only daily operational audit. Never calls a sportsbook or changes archives."""
import argparse
import datetime as dt
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
EASTERN = ZoneInfo('America/New_York')
WORKFLOWS = {
    'espn': 'acc-espn-collector.yml',
    'grading': 'acc-daily-grading.yml',
    'projections': 'acc-daily-projections.yml',
    'odds': 'acc-daily-odds.yml',
    'pages': 'deploy-pages.yml',
}


def read_json(root, relative):
    path = root / relative
    if not path.is_file():
        return None
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('expected JSON object')
    return value


def timestamp(value):
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return parsed if parsed.tzinfo else None
    except (ValueError, TypeError, AttributeError):
        return None


def run_history(repo, token):
    """Read the latest real Actions conclusions; never dispatch a workflow."""
    if not token or not repo:
        return {}
    results = {}
    for key, filename in WORKFLOWS.items():
        url = f'https://api.github.com/repos/{repo}/actions/workflows/{filename}/runs?per_page=10&branch=main'
        request = urllib.request.Request(url, headers={
            'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
            'User-Agent': 'acc-pipeline-health',
        })
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                runs = json.load(response).get('workflow_runs', [])
            # A current workflow may be queued; report that without hiding its last completed run.
            completed = next((r for r in runs if r.get('status') == 'completed'), None)
            results[key] = {
                'conclusion': completed.get('conclusion') if completed else None,
                'completed_at': completed.get('updated_at') if completed else None,
                'url': completed.get('html_url') if completed else None,
                'latest_status': runs[0].get('status') if runs else 'missing',
            }
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            results[key] = {'error': str(exc)}
    return results


def audit(root=ROOT, now=None, workflow_runs=None, check_git=False):
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(EASTERN).date()
    yesterday = today - dt.timedelta(days=1)
    checks = []

    def add(code, level, detail, **extra):
        checks.append({'code': code, 'level': level, 'detail': detail, **extra})

    def load(relative, severity='fail'):
        try:
            return read_json(root, relative)
        except (OSError, ValueError) as exc:
            add('invalid_json', severity, f'{relative}: {exc}', path=relative)
            return None

    espn = load('data/espn/collector_status.json')
    age = (now - timestamp(espn.get('checked_at_utc'))).total_seconds() / 3600 if espn and timestamp(espn.get('checked_at_utc')) else None
    if not espn or age is None or age > 36 or espn.get('status') != 'OK':
        add('espn', 'fail', f'ESPN status missing, unhealthy, or older than 36h (age={age}).')
    else:
        add('espn', 'pass', f"ESPN collector OK {age:.1f}h ago; {espn.get('total_player_rows', 0)} player rows.")

    # Supplemental Team Stats tab is not the ESPN grading source, but stale data must be visible.
    team_summary = load('data/cbbd/acc_team_collection_summary_2027.json', 'warn')
    cbbd_status = load('data/cbbd/acc_collector_status.json', 'warn') or {}
    team_ts = timestamp((team_summary or {}).get('last_successful_run_utc'))
    team_age = (now - team_ts).total_seconds() / 86400 if team_ts else None
    if team_age is None or team_age > 7 or cbbd_status.get('status') == 'CBBD_MONTHLY_QUOTA_EXHAUSTED':
        add('supplemental_team_stats', 'warn', f'Team Stats tab data age={round(team_age, 1) if team_age is not None else "unknown"} days; CBBD quota status={cbbd_status.get("status", "unknown")}. Existing saved data retained.')
    else:
        add('supplemental_team_stats', 'pass', f'Team Stats tab refreshed {team_age:.1f} days ago.')

    archives = sorted((root / 'data/archives/daily').glob('*.json'))
    invalid = []
    revisions = []
    archived_dates = []
    for archive in archives:
        try:
            data = read_json(root, archive.relative_to(root))
            date = dt.date.fromisoformat(archive.stem)
            archived_dates.append(date.isoformat())
            snapshot = timestamp(data.get('generated_at_utc'))
            if data.get('date_eastern') != archive.stem or snapshot is None:
                invalid.append(archive.name + ': invalid date or timestamp')
            for game in data.get('games', []):
                tip = timestamp(game.get('tipoff_utc'))
                if tip is None or snapshot is None or snapshot >= tip:
                    invalid.append(archive.name + ': archive not before tipoff')
            if check_git:
                result = subprocess.run(['git', 'log', '--format=%H', '--', str(archive.relative_to(root))],
                                        cwd=root, capture_output=True, text=True, check=True)
                if len(result.stdout.splitlines()) > 1:
                    revisions.append(archive.name)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
            invalid.append(archive.name + ': ' + str(exc))
    if invalid or revisions:
        add('archives', 'fail', f'Archive integrity failures: {invalid}; modified historical paths: {revisions}.')
    elif not archives:
        add('archives', 'fail', 'No immutable pregame archives found.')
    else:
        add('archives', 'pass', f'{len(archives)} pregame archive dates checked; no post-tipoff timestamps or revisions detected.')

    grading = load('data/daily_grading.json')
    grade_dates = {x.get('date') for x in (grading or {}).get('days', [])}
    if not grading or str(grading.get('status', '')).upper() not in ('OK', 'PARTIAL'):
        add('grading', 'fail', 'Daily grading report missing or not OK.')
    elif yesterday.isoformat() in archived_dates and yesterday.isoformat() not in grade_dates:
        add('grading', 'fail', f'Archived {yesterday} has not appeared in grading coverage.')
    else:
        issues = len(grading.get('issues', []))
        add('grading', 'warn' if issues else 'pass',
            f"{grading.get('players_graded', 0)} players graded; {issues} unresolved identity/coverage issues; "
            f"{len(grading.get('participation_exclusions', []))} participation exclusions (not imputed as zero).")

    board = load('data/daily_board.json')
    if not board or board.get('date_eastern') != today.isoformat():
        add('projections', 'fail', f"Today's board missing/stale; found {(board or {}).get('date_eastern')} instead of {today}.")
    else:
        missing = [t.get('team') for g in board.get('games', []) for t in g.get('teams', []) if not t.get('players')]
        if missing:
            add('projections', 'warn', f"{len(missing)} listed ACC teams lack player projections: {', '.join(missing)}.")
        else:
            add('projections', 'pass', f"{board.get('game_count', 0)} scheduled games; {board.get('projection_player_rows', 0)} player projections.")
        missing_consensus=[p.get('Player') for g in board.get('games',[]) for t in g.get('teams',[]) for p in t.get('players',[]) if not all(v in (p.get('ExperimentalModels') or {}) for v in ('v11-combined','v12-active-minutes'))]
        if missing_consensus:
            add('consensus_models','fail',f'{len(missing_consensus)} players lack V11 or V12 projections; consensus is unavailable for them. Check private CBBD team and substitution freshness.')
        else:
            add('consensus_models','pass','All published player projections include V11 and V12 (or no projected players).')
        if board.get('games') and today.isoformat() not in archived_dates:
            add('today_archive', 'fail', 'Today has projected games but no saved immutable pregame archive.')
        elif today.isoformat() in archived_dates:
            archived_today = load(f'data/archives/daily/{today}.json')
            archived_players = sum(len(t.get('players') or []) for g in (archived_today or {}).get('games', []) for t in g.get('teams', []))
            if archived_players < board.get('projection_player_rows', 0):
                add('today_archive_coverage', 'warn', f'Immutable first snapshot has {archived_players} players vs live board {board.get("projection_player_rows", 0)}; later additions cannot be graded retrospectively.')

    odds = load('data/daily_odds_evaluation.json')
    odds_dates = {x.get('date') for x in (odds or {}).get('days', [])}
    if not odds:
        add('roi', 'fail', 'Historical odds evaluation missing.')
    else:
        add('roi', 'pass' if odds.get('settled', 0) else 'warn',
            f"{odds.get('quotes_offered', 0)} actual saved quotes, {odds.get('settled', 0)} settled selections; ROI={odds.get('roi_percent')} (no inferred odds).")
        if yesterday.isoformat() in archived_dates and yesterday.isoformat() not in odds_dates:
            add('odds_coverage', 'warn', f'No odds evaluation coverage row for {yesterday}.')

    from acc_intraday_odds import initial_collection_due
    snapshot_paths = sorted((root / 'data/odds_snapshots').glob('*.json'))
    if board and board.get('date_eastern') == today.isoformat() and board.get('games'):
        if not (root / f'data/odds_snapshots/{today}.json').exists():
            due = initial_collection_due(board, now - dt.timedelta(minutes=30))
            add('today_odds_snapshot', 'fail' if due else 'warn', 'No immutable sportsbook snapshot for today; collection overdue by at least 30 minutes.' if due else 'No immutable sportsbook snapshot yet; initial collection may not be due.')
        else:
            snapshot = load(f'data/odds_snapshots/{today}.json')
            if snapshot is not None:
                events = snapshot.get('events') or []
                valid = [e for e in events if e.get('status') in ('ODDS_RETRIEVED', 'NO_REQUESTED_BOOK_PROPS_RETURNED')]
                add('today_odds_snapshot', 'pass' if valid else 'warn',
                    f'{len(valid)} successful event observations; {sum(len(e.get("props") or []) for e in valid)} saved prop quotes. Zero props after a successful provider response is distinct from no collection.')
    quota_violations = []
    for path in snapshot_paths:
        try:
            snapshot = read_json(root, path.relative_to(root))
            quota = snapshot.get('quota') or {}
            if snapshot.get('daily_credit_cap') not in (24, None) or snapshot.get('monthly_reserve_credits') != 50:
                quota_violations.append(path.name + ': declared cap mismatch')
            spent = quota.get('credits_spent_reported')
            remaining = quota.get('remaining')
            if isinstance(spent, (int, float)) and snapshot.get('daily_credit_cap') is not None and spent > snapshot['daily_credit_cap']:
                quota_violations.append(path.name + ': spent above daily cap')
            if isinstance(remaining, (int, float)) and remaining < 50:
                quota_violations.append(path.name + ': reserve below 50')
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            quota_violations.append(path.name + ': ' + str(exc))
    if quota_violations:
        add('api_credits', 'fail', '; '.join(quota_violations))
    else:
        add('api_credits', 'pass' if snapshot_paths else 'warn',
            f'{len(snapshot_paths)} stored snapshots checked for declared historical caps and 50-credit reserve; no paid calls made by health check.')

    runs = workflow_runs if workflow_runs is not None else {}
    for name in ('espn', 'grading', 'projections', 'odds', 'pages'):
        item = runs.get(name)
        if item is None:
            add('workflow_' + name, 'warn', 'GitHub workflow status not available (offline audit).')
        elif item.get('error'):
            add('workflow_' + name, 'fail', 'Unable to inspect GitHub Actions: ' + item['error'])
        elif item.get('conclusion') != 'success':
            add('workflow_' + name, 'fail', f"Last completed {name} run: {item.get('conclusion') or 'none'}.", url=item.get('url'))
        elif name == 'pages' and board and board.get('date_eastern') == today.isoformat() and timestamp(item.get('completed_at')) and timestamp(board.get('generated_at_utc')) and timestamp(item['completed_at']) < timestamp(board['generated_at_utc']):
            add('workflow_pages', 'fail', 'Latest successful Pages run predates the current projection board; publication is not verified.', url=item.get('url'))
        else:
            add('workflow_' + name, 'pass', 'Last completed run succeeded.', url=item.get('url'))

    failures = sum(c['level'] == 'fail' for c in checks)
    warnings = sum(c['level'] == 'warn' for c in checks)
    return {
        'generated_at_utc': now.isoformat(), 'date_eastern': today.isoformat(),
        'status': 'fail' if failures else 'warn' if warnings else 'pass',
        'failures': failures, 'warnings': warnings, 'checks': checks,
        'note': 'Read-only diagnostic; workflow success alone does not prove ongoing unattended reliability.',
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='data/pipeline_health.json')
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    if not args.offline and (not os.getenv('GITHUB_REPOSITORY') or not os.getenv('GITHUB_TOKEN')):
        raise SystemExit('GITHUB_REPOSITORY and GITHUB_TOKEN required for scheduled workflow audit')
    runs = {} if args.offline else run_history(os.getenv('GITHUB_REPOSITORY'), os.getenv('GITHUB_TOKEN'))
    try:
        report = audit(workflow_runs=runs, check_git=not args.offline)
    except Exception as exc:
        # Unexpected schema/runtime errors must never be mistaken for a clean audit.
        now = dt.datetime.now(dt.timezone.utc)
        report = {'generated_at_utc': now.isoformat(), 'date_eastern': now.astimezone(EASTERN).date().isoformat(),
                  'status': 'fail', 'failures': 1, 'warnings': 0,
                  'checks': [{'code': 'audit_exception', 'level': 'fail', 'detail': f'{type(exc).__name__}: {exc}'}],
                  'note': 'Audit incomplete; remaining checks could not be verified.'}
    destination = ROOT / args.output
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'failures': report['failures'], 'warnings': report['warnings']}))
    for check in report['checks']:
        print(check['level'].upper(), check['code'], check['detail'])
    if report['failures']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
