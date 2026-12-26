import ex_tickets_exercise
import pytest


@pytest.mark.xfail(raises=AssertionError, reason="NOT SOLVED YET: to see why, add --runxfail")
@pytest.mark.parametrize(("typed", "expected"), [("4", "32 coins"), (" 10 ", "80 coins")])
def test_exercise_1_tram_cost(typed: str, expected: str) -> None:
    try:
        assert ex_tickets_exercise.tram_cost(typed) == expected
    except AssertionError as error:
        # Courses explain a wrong answer in the learner's language: a console must be able to show it.
        error.add_note("Чому: спершу зробіть із тексту число.\nWhy: make a number of the text first.")
        raise
