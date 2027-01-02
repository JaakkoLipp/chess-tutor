"""The lines she says by hand: plain ones come back, dry ones hardly ever do, and no picture is used twice in a row."""

import random
import re

import chess
import pytest

from luft.board.model import Names
from luft.tutor import compose, person, style
from luft.tutor.speak import Brief, Writer


def _evening(kind: str, n: int, seed: int = 1) -> list[str]:
    """The same pool asked again and again; newest first."""
    rng, said = random.Random(seed), []
    for _ in range(n):
        said.insert(0, compose.pick(compose.LINES[kind], said, rng))
    return said


@pytest.mark.parametrize("kind", ["again", "why", "goodbye", "resume", "lost", "shall_we"])
def test_a_dry_line_is_rare_and_never_comes_twice(kind):
    said = _evening(kind, 400)
    dry = [i for i, t in enumerate(said) if "~" + t in compose.LINES[kind]]
    assert dry and len({said[i] for i in dry}) == len(dry)
    assert all(b - a > compose.APART for a, b in zip(dry, dry[1:], strict=False))
    assert not any(t.startswith("~") for t in said)


def test_two_plain_lines_in_a_row_are_not_the_same():
    said = _evening("again", 60)
    assert all(a != b for a, b in zip(said, said[1:], strict=False))


def test_a_picture_is_not_used_twice_in_a_short_while():
    assert style.worn("That one goes into the notebook.", ["I wrote that down.", "Your move."]) == "notebook"
    assert not style.worn("Your move.", ["I wrote that down."]) and not style.worn("That goes into the notebook.", ["Your move."] * 100)
    assert any("picture" in p for p in style.check("There is a hole in that plan.", ["A door is open there."]))


def test_every_pool_has_plain_lines_for_every_day():
    for kind, pool in compose.LINES.items():
        plain = [t for t in pool if t[0] != "~"]
        assert len(plain) >= 2, kind
        assert not [t for t in plain if re.search(r"\b(?:notebook|pencil|drawer|kettle|coffee|coat|furniture)\b", t)], kind


def test_the_first_question_is_a_question():
    """She asks before she tells: whatever the first line is, there is something in it to answer."""
    pools = [k for k in compose.LINES if k == "ask" or k.startswith("ask_")]
    assert len(pools) > 12
    assert not [t for k in pools if k != "ask_precisely" for t in compose.LINES[k] if "?" not in t]


def test_a_line_written_by_code_carries_no_mark():
    w = Writer(None, seed=3)
    for kind, pool in compose.LINES.items():
        for _ in range(6):
            assert not any("~" in s.text for s in w._compose(Brief(act="x", job="", by_hand=True, fallback=pool), [], "by hand")), kind


def test_who_wants_an_answer_gets_no_question():
    from luft.board.model import Fact

    fact = Fact("better", "better", "Rook takes d8 was the better move.", 4, data={"ask": ["Which of your moves would have dealt with that?"]})
    b = Brief(act="better", job="", facts=(fact,), ask=False, names=Names(chess.WHITE))
    assert Writer(None, seed=1)._compose(b, [], "composed")[0].text == fact.text


@pytest.mark.parametrize("text, kind", [
    ("sorry, i didnt see the bishop", "sorry"), ("Sorry, what?", None), ("ugh, not again", "fed_up"), ("im so stupid", "down"), ("i am really tired today", "tired"),
    ("thanks, i see it now", "thanks"), ("haha yes", "joy"), ("i was tired of waiting", None), ("i thought he had to take back", None), ("it was a stupid move", None), ("I suck at this", "down"),
])
def test_a_word_about_the_person_is_heard(text, kind):
    assert person.mood(text) == kind


def test_the_number_of_moments_is_said_in_another_way_the_next_time():
    rng, said = random.Random(4), []
    for _ in range(60):
        said.insert(0, compose.moments([7, 19], "two", said, rng))
    assert all(a != b for a, b in zip(said, said[1:], strict=False)) and all(t[0].isupper() for t in said)
    assert len(set(said[:5])) == 5
