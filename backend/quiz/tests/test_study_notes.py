import contextlib
import io
import re
from difflib import SequenceMatcher

import pytest

from quiz.seed_data import ALL_QUESTIONS
from quiz.study_notes import STUDY_NOTES, public_topics
from quiz.syllabus import OBJECTIVE_LABELS


EXAMPLES = [
    pytest.param(example, id=f'{objective}-{position}')
    for objective, note in STUDY_NOTES.items()
    for position, example in enumerate(note['examples'], 1)
]


def run(code, stdin):
    """Return what the program prints, followed by the exception that ends it."""
    answers = iter(stdin.splitlines())
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        try:
            program = compile(code, '<example>', 'exec')
            exec(program, {'input': lambda *_prompt: next(answers)})
        except Exception as error:
            if output.getvalue() and not output.getvalue().endswith('\n'):
                print()
            print(type(error).__name__)
    return output.getvalue().rstrip()


@pytest.mark.parametrize('example', EXAMPLES)
def test_every_worked_answer_is_the_real_output(example):
    assert example['question'] and example['explanation']
    if example['code']:
        assert run(example['code'], example['stdin']) == example['answer']
    else:
        assert example['answer']


def test_every_objective_has_complete_notes():
    assert tuple(STUDY_NOTES) == tuple(OBJECTIVE_LABELS)
    assert len({note['slug'] for note in STUDY_NOTES.values()}) == len(STUDY_NOTES)
    for note in STUDY_NOTES.values():
        assert note['title'] and note['intro']
        assert len(note['points']) >= 4
        assert len(note['examples']) >= 4


def test_worked_examples_do_not_reveal_bank_answers():
    def normalized(value):
        return re.sub(r'\s+', '', value).replace('"', "'").lower()

    def near_copy(first, second):
        matcher = SequenceMatcher(None, first, second, autojunk=False)
        return matcher.quick_ratio() >= 0.9 and matcher.ratio() >= 0.9

    bank_code = {normalized(q['code_snippet']) for q in ALL_QUESTIONS if q.get('code_snippet')}
    bank_text = {normalized(q['text']) for q in ALL_QUESTIONS if not q.get('code_snippet')}
    for note in STUDY_NOTES.values():
        for example in note['examples']:
            code = normalized(example['code'])
            content, bank = (
                (code, bank_code) if code else (normalized(example['question']), bank_text)
            )
            assert not [entry for entry in bank if near_copy(content, entry)]


def test_public_topics_follow_the_syllabus_order():
    topics = public_topics()
    assert [topic['objective'] for topic in topics] == list(OBJECTIVE_LABELS)
    assert all(topic['module'] == f"module{topic['objective'][0]}" for topic in topics)
