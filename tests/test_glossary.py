"""What counts as a question about chess in general."""

import pytest

from luft.tutor import glossary


@pytest.mark.parametrize(("text", "ids"), [
    ("What would Tomasz play... honestly I'd probably just grab the pawn, that's my level of strategy haha.", []),
    ("whats a fork", ["fork"]),
    ("You said fork. What is that?", ["fork"]),
    ("i never know when to castle", ["castling"]),
])
def test_the_glossary_answers_what_is_asked(text, ids):
    assert [e.id for e in glossary.find(text)] == ids


def test_what_comes_after_the_question_is_not_asked_about():
    """Her own question said back, and then: "that's my level of strategy"."""
    assert not glossary.find("what happens to it if tomasz takes something... honestly i'd just grab the pawn, that's my level of strategy haha.")
    assert [e.id for e in glossary.find("You said fork. What is that?")] == ["fork"]
