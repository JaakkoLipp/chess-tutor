"""How her sentences sound: the short forms people use, and nothing that nobody says."""

import re

import pytest

from luft.board import hints
from luft.tutor import compose, diagnosis, style
from luft.tutor.spoken import spoken


@pytest.mark.parametrize(("written", "said"), [
    ("That is it.", "That's it."),
    ("You cannot take back there.", "You can't take back there."),
    ("It does not hurt you, and it is not free.", "It doesn't hurt you, and it's not free."),
    ("I am curious what you would play.", "I'm curious what you'd play."),
    ("You have found it.", "You've found it."),
    ("Let us see what is left.", "Let's see what's left."),
    ("It is your move. Now let us see it.", "It's your move. Now let's see it."),
    ("Then we will see who is ahead.", "Then we'll see who's ahead."),
])
def test_the_short_forms(written, said):
    assert spoken(written) == said


@pytest.mark.parametrize("text", [
    "Yes, it is.",
    "The bishop it is.",
    "Here it is again, in other clothes.",
    "Every square in front of it is taken.",
    "One moment in it is worth a second look.",
    "What could you have done about it?",
    "Look where it is now.",
    "One of your pieces is attacked more often than it is protected.",
    "What is it that gets worse?",
    "You have two rooks.",
    "Rosa is waiting.",
    'You said: "it is free, I will take it".',
])
def test_nothing_is_shortened_that_nobody_shortens(text):
    assert spoken(text) == text


def _lines():
    for pool in (*compose.LINES.values(), compose._ALL, *hints.IDEA_ASK.values()):
        yield from pool
    for e in diagnosis.ERRORS.values():
        yield from (*e["about_you"], *e["habit"])


def test_no_line_turns_into_a_stock_phrase():
    """"That is fine." is only stiff. "That's fine." is what everybody says."""
    for line in (x.lstrip("~") for x in _lines()):
        assert style.STOCK.search(line) or not style.STOCK.search(spoken(line)), spoken(line)


def test_short_forms_stand_where_people_say_them():
    for line in _lines():
        said = spoken(line)
        assert not re.search(r"\w+'(?:s|re|ll|m|ve|d)[.,!?;:]", re.sub(r"\b\w*[A-Z}]\w*'s|\{\w+\}'s|\b(?:side|opponent|friend|king|knight|queen|rook|bishop|pawn|piece)'s", "", said)), said
        assert not re.search(r"\b(?:here|there) (?:it|he|she|we|they|you|i)'(?:s|re|m)\b|\b(?:could|would|should) (?:you|we|i|they)'ve\b|\bof (?:it|that)'s\b", said, re.I), said


def test_it_can_be_what_was_done():
    for line in ("The queen that did it is off the board now.", "The one that took it is a bishop.", "The pawn that had protected it is gone."):
        assert spoken(line) == line
    assert spoken("I think it is a bishop.") == "I think it's a bishop."
