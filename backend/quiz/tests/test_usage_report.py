import gzip
import importlib.util
import json
from pathlib import Path


path = Path(__file__).resolve().parents[3] / 'scripts' / 'usage_report.py'
spec = importlib.util.spec_from_file_location('usage_report', path)
usage_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usage_report)


def line(address, source='none', method='GET', status=200, day='2026-12-28'):
    entry = {
        'time': f'{day}T10:00:00+02:00',
        'method': method,
        'path': address,
        'status': status,
    }
    if source is not None:
        entry['source'] = source
    return json.dumps(entry) + '\n'


def update(tmp_path):
    history = tmp_path / 'daily.json'
    arguments = ['update', '--history', str(history), '--log-directory', str(tmp_path)]
    assert usage_report.main(arguments) == 0
    return json.loads(history.read_text(encoding='utf-8'))


def test_update_counts_visits_and_study_from_every_rotated_log(tmp_path):
    (tmp_path / 'pcep_access.log').write_text(
        line('/practice/lists/', 'search')
        + line('/', 'search')
        + line('/practice/lists/', 'search', status=404)
        + line('/wp-login.php', 'search')
        + line('/', 'none')
        + line('/api/stats/', 'study')
        + line('/api/quiz-set/', 'study')
        + line('/api/quiz-set/', 'site')
        + line('/api/questions/7/answer/', 'site', method='POST')
        + line('/api/grade/', 'site', method='POST')
        + '{"time":"2026-12-28T10:0',
        encoding='utf-8',
    )
    with gzip.open(tmp_path / 'pcep_access.log.2.gz', 'wt', encoding='utf-8') as output:
        output.write(line('/api/stats/', None, day='2026-12-20'))
    (tmp_path / 'other_access.log').write_text(line('/', 'search'), encoding='utf-8')

    history = update(tmp_path)

    assert history['2026-12-28'] == {
        'search_visits': 2,
        'search:/': 1,
        'search:/practice/lists/': 1,
        'study_visits': 1,
        'app_opens': 1,
        'app_opens_from_study': 1,
        'quizzes': 2,
        'quizzes_from_study': 1,
        'answers': 1,
        'exams': 1,
    }
    assert history['2026-12-20'] == {'app_opens': 1}


def test_update_keeps_days_after_their_log_is_rotated_away(tmp_path):
    log = tmp_path / 'pcep_access.log'
    log.write_text(line('/api/quiz-set/') * 3, encoding='utf-8')
    update(tmp_path)
    log.write_text(
        line('/api/quiz-set/') + line('/api/quiz-set/', day='2026-12-29'), encoding='utf-8'
    )

    history = update(tmp_path)

    assert history['2026-12-28']['quizzes'] == 3
    assert history['2026-12-29']['quizzes'] == 1


def test_update_refuses_missing_logs_and_damaged_history(tmp_path, capsys):
    history = tmp_path / 'daily.json'
    arguments = ['update', '--history', str(history), '--log-directory', str(tmp_path)]
    assert usage_report.main(arguments) == 1
    assert not history.exists()

    (tmp_path / 'pcep_access.log').write_text(line('/'), encoding='utf-8')
    history.write_text('[]', encoding='utf-8')
    assert usage_report.main(arguments) == 1
    assert history.read_text(encoding='utf-8') == '[]'
    assert 'Usage report failed' in capsys.readouterr().err


def test_show_groups_by_week_and_marks_unmeasured_sources():
    report = usage_report.render(
        {
            '2026-12-20': {'quizzes': 4},
            '2026-12-28': {'quizzes': 1, 'search_visits': 2, 'search:/practice/lists/': 2},
            '2027-01-03': {'quizzes': 2, 'search_visits': 1, 'search:/': 1},
        },
        weeks=12,
    )
    rows = {row[:10]: row.split()[1:] for row in report.splitlines() if row.startswith('202')}

    assert rows['2026-12-14'][0] == '-'
    assert rows['2026-12-14'][4] == '4'
    assert rows['2026-12-14'][7] == '0'
    assert rows['2026-12-28'][0] == '3'
    assert rows['2026-12-28'][4] == '3'
    assert '     2  /practice/lists/' in report
