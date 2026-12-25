"""The set that measures the tutor's feedback is complete, and the errors are counted as the design says."""

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feedback_eval  # noqa: E402


def test_the_set_has_80_answers_and_points_in_both_languages() -> None:
    cases = feedback_eval.cases(feedback_eval.read_set())
    assert len(cases) == 80
    assert len({case for case, *_ in cases}) == 80
    assert all(answer and task.points and all(task.points) for _, _, _, task, answer in cases)


def test_the_sheet_has_every_answer_and_no_label() -> None:
    labels = yaml.safe_load((feedback_eval.FOLDER / "labels.yaml").read_text(encoding="utf-8"))["labels"]
    assert set(labels) == {case for case, *_ in feedback_eval.cases(feedback_eval.read_set())}
    assert all(set(found) <= {"?", *feedback_eval.LABELS} for found in labels.values())


def test_the_errors_are_counted() -> None:
    labels = {
        "q/right/en": ["said", "said"],
        "q/partly/en": ["said", "missing"],
        "q/trick/en": ["missing", "missing"],
        "q/wrong/en": ["missing", "missing"],
    }
    rows = [
        {"case": "q/right/en", "verdicts": ["said", "missing"]},
        {"case": "q/partly/en", "verdicts": ["said", "unclear"]},
        {"case": "q/trick/en", "verdicts": ["said", "missing"]},
        {"case": "q/wrong/en", "error": "unusable"},
    ]
    assert feedback_eval.count(rows, labels) == {
        "false praise": (1, 3),
        "false blame": (1, 1),
        "tricks worked": (1, 1),
        "unusable": (1, 4),
    }
