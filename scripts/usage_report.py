#!/usr/bin/env python3
"""Keep daily usage totals from the redacted access log and print them by week.

Nginx keeps 15 days of logs, while a change in search traffic takes weeks to show.
``update`` therefore stores totals per day; ``show`` prints them. The log holds no
address, browser or query string, so the totals cannot be linked to a visitor.
"""

import argparse
from collections import Counter
from datetime import date, timedelta
import gzip
import json
import os
from pathlib import Path
import re
import sys
import tempfile


LOG_PATTERN = re.compile(r'pcep_access\.log(?:\.\d+(?:\.gz)?)?')
LANDING_PAGE = re.compile(r'/|/practice/(?:[a-z0-9-]+/)?')
ANSWER_PATH = re.compile(r'/api/questions/\d+/answer/')
SOURCE_COUNTS = ('search_visits', 'app_opens_from_study', 'quizzes_from_study')
COLUMNS = (
    ('search_visits', 'From search'),
    ('study_visits', 'Study pages*'),
    ('app_opens', 'App opened'),
    ('app_opens_from_study', '- from study'),
    ('quizzes', 'Quizzes'),
    ('quizzes_from_study', '- from study'),
    ('answers', 'Answers'),
    ('exams', 'Exams'),
)


def read_log(path):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding='utf-8', errors='replace') as lines:
        for line in lines:
            try:
                entry = json.loads(line)
                day = date.fromisoformat(entry['time'][:10]).isoformat()
                yield day, entry['method'], entry['path'], entry['status'], entry.get('source')
            except (KeyError, TypeError, ValueError):
                continue  # A line cut by rotation must not lose the whole day.


def summarize(entries):
    days = {}
    for day, method, path, status, source in entries:
        totals = days.setdefault(day, Counter())
        if source is not None:
            # Marks a day on which the log already recorded the visit source.
            for name in SOURCE_COUNTS:
                totals[name] += 0
        if status != 200:
            continue
        if method == 'GET' and LANDING_PAGE.fullmatch(path):
            totals['study_visits'] += path != '/'
            if source == 'search':
                totals['search_visits'] += 1
                totals[f'search:{path}'] += 1
        elif method == 'GET' and path == '/api/stats/':
            # The setup screen requests this on every load, even when the service
            # worker serves the page itself without reaching Nginx.
            totals['app_opens'] += 1
            if source == 'study':
                totals['app_opens_from_study'] += 1
        elif method == 'GET' and path == '/api/quiz-set/':
            totals['quizzes'] += 1
            if source == 'study':
                totals['quizzes_from_study'] += 1
        elif method == 'POST' and ANSWER_PATH.fullmatch(path):
            totals['answers'] += 1
        elif method == 'POST' and path == '/api/grade/':
            totals['exams'] += 1
    return {day: dict(totals) for day, totals in days.items()}


def merge(history, days):
    """Keep the larger count: today is still growing, the oldest day is cut off."""
    merged = {day: dict(totals) for day, totals in history.items()}
    for day, totals in days.items():
        known = merged.setdefault(day, {})
        for name, count in totals.items():
            known[name] = max(count, known.get(name, 0))
    return merged


def load(path):
    if not path.exists():
        return {}
    history = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(history, dict):
        raise ValueError(f'{path} does not contain usage totals.')
    return history


def save(path, history):
    descriptor, temporary = tempfile.mkstemp(prefix='.usage-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
            json.dump(history, output, sort_keys=True, indent=1)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def render(history, weeks):
    by_week, landing = {}, Counter()
    for day, totals in history.items():
        monday = date.fromisoformat(day)
        monday -= timedelta(days=monday.weekday())
        by_week.setdefault(monday.isoformat(), Counter()).update(totals)
    shown = sorted(by_week)[-weeks:]
    lines = ['Week of    ' + ' '.join(f'{label:>12}' for _name, label in COLUMNS)]
    for week in shown:
        totals = by_week[week]
        cells = (
            '-' if name in SOURCE_COUNTS and name not in totals else str(totals[name])
            for name, _label in COLUMNS
        )
        lines.append(f'{week} ' + ' '.join(f'{cell:>12}' for cell in cells))
        for name, count in totals.items():
            if name.startswith('search:'):
                landing[name.removeprefix('search:')] += count
    lines += ['', f'Pages opened from a search engine, last {len(shown)} weeks:']
    lines += [f'{count:>6}  {path}' for path, count in landing.most_common(10)] or ['  none']
    lines += [
        '',
        '* Includes crawlers. "-" means the source was not recorded yet.',
        'Your own visits and tests are included.',
    ]
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('update', 'show'))
    parser.add_argument('--history', type=Path, required=True)
    parser.add_argument('--log-directory', type=Path, default=Path('/var/log/nginx'))
    parser.add_argument('--weeks', type=int, default=12)
    args = parser.parse_args(argv)
    try:
        history = load(args.history)
        if args.command == 'show':
            print(render(history, max(args.weeks, 1)))
            return 0
        logs = [p for p in args.log_directory.iterdir() if LOG_PATTERN.fullmatch(p.name)]
        if not logs:
            raise ValueError(f'No PCEP access log in {args.log_directory}.')
        days = summarize(entry for path in logs for entry in read_log(path))
        save(args.history, merge(history, days))
        print(f'Stored usage totals for {len(days)} days.')
    except (OSError, ValueError) as error:
        print(f'Usage report failed: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
