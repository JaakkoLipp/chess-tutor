"""The one sentence about a finished game. It must be true of the curve."""

import pytest

from luft.tutor.tale import SAID, lines, tale


def curve(*parts: tuple[int, int]) -> dict[int, int]:
    """(how many half moves, win chance)..."""
    values = [win for n, win in parts for _ in range(n)]
    return dict(enumerate(values))


@pytest.mark.parametrize("line, result, kind, n", [
    (curve((20, 50), (10, 12), (20, 90)), "won", "comeback", 11),
    (curve((20, 50), (10, 12), (20, 50)), "drawn", "saved", 11),
    (curve((20, 50), (20, 88), (20, 10)), "lost", "slipped", 20),
    (curve((30, 50), (20, 12)), "lost", "one_move", 15),
    (curve((20, 52), (30, 75)), "won", "smooth", 0),
    (curve((60, 50), (6, 20)), "lost", "one_move", 30),
    (curve((56, 50), (3, 70), (3, 45), (6, 20)), "drawn", "level", 0),
    (curve((20, 50), (10, 30), (20, 90)), "won", None, 0),
    (curve((14, 50),), "lost", None, 0),  # too short to say anything
])
def test_what_kind_of_game(line, result, kind, n):
    assert tale(line, result) == ((kind, n) if kind else None)


def test_a_curve_with_holes_does_not_say_never():
    line = {i: 60 for i in range(0, 60, 2)}
    assert tale(line, "won") is None


def test_the_number_is_in_the_text():
    assert all("11" in t for t in lines(curve((20, 50), (10, 12), (20, 90)), "won"))
    assert all(len(v) >= 3 for v in SAID.values())
