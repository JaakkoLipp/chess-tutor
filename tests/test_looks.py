"""What did they look at this time, and was it just that which the first move had lacked?"""

import chess
import pytest

from luft.board.model import Idea, Line, Verdict
from luft.tutor import compose, looks
from luft.tutor.diagnosis import ERRORS


def _verdict(fen: str = chess.STARTING_FEN, move: str = "e2e4", reply: str = "e7e5") -> Verdict:
    best, answer = (Line((chess.Move.from_uci(m),), None, None) for m in (move, reply))
    return Verdict(chess.Board(fen), best.moves[0], 60, 30, "mistake", (best,), answer, Idea("loose", (), None, 3))


@pytest.mark.parametrize(("error", "text"), [
    ("saw_only_own_attack", "i checked what he could take before i moved"),
    ("saw_only_own_attack", "I looked at whether the knight was safe there"),
    ("ignored_last_move", "I asked what his last move changed"),
    ("moved_the_guard", "looked at what I leave behind this time"),
    ("missed_far_piece", "I went over the whole board, corners too"),
    ("stopped_early", "I looked one move further"),
    ("assumed_reply", "I asked what else she could play"),
    ("miscounted_exchange", "I counted who takes first and how many on each side"),
    ("missed_in_between", "I checked if he could give a check instead of taking back"),
    ("grabbed_material", "asked myself why he had left it there"),
    ("weakened_own_king", "i looked at my own king first"),
    ("first_idea_only", "I compared it with another move"),
])
def test_the_look_that_was_missing(error, text):
    assert looks.missing_before(error, text, _verdict())


@pytest.mark.parametrize(("error", "text"), [
    ("miscounted_exchange", "it just looked nicer"),
    ("saw_only_own_attack", "I wanted to attack again"),
    ("missed_far_piece", "the first time I didn't look at the whole board"),
    ("stopped_early", "before that I hadn't looked one move further"),
])
def test_and_something_else(error, text):
    assert not looks.missing_before(error, text, _verdict())


def test_the_first_time_is_not_this_time():
    assert looks.now("I checked his replies. The first time I just grabbed it.") == "I checked his replies."
    assert looks.owns_up("the first time i just assumed he'd take back") and not looks.owns_up("i looked at his bishop")


@pytest.mark.parametrize("text, luck", [
    ("It looked ok. I saw the knight to f6 and then I stopped there because it seemed fine for me. I didn't really go further than that.", True),
    ("I just did knight takes d6, check. Didn't look at much before, was still thinking about what I lost.", True),
    ("just a feeling", True), ("not much, honestly", True), ("gut", True),
    ("This time I actually looked at what he could do, before I didn't look at anything.", False),
    ("I checked whether anything was attacking that square first. I just kind of blanked on the queen before.", False),
    ("I looked at the whole board, it seemed fine", False), ("I asked what his last move did", False),
])
def test_a_move_that_holds_by_luck(text, luck):
    assert looks.unchecked(text) == luck


def test_there_is_something_to_say_about_every_error():
    for error in ERRORS:
        lines = compose.LINES[f"look_{error}"]
        assert len(lines) >= 2 and error in looks.LOOKS, error
        assert not any(line.endswith("?") for line in lines)  # the talk is over; nothing is asked any more
