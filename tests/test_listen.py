"""What may go into the notebook: the student's own words, and only what is still true next week."""

import pytest

from luft.tutor.listen import _by_keywords, lasting


@pytest.mark.parametrize(("quote", "text", "kept"), [
    ("i always lose my queen when i am winning", "haha i always lose my queen when i am winning", True),
    ("i never know what to do when nothing happens", "i never know what to do when nothing happens", True),
    ("my daughter beats me at this", "my daughter beats me at this, she is nine", True),
    ("i only have ten minutes", "i only have ten minutes today", True),
    ("i'm afraid of losing my queen", "honestly i'm afraid of losing my queen", False),  # said about a position more often than not
    ("no", "no i only looked at his queen", False),
    ("the student", "hmm", False),
    ("wants to take on d5 with the knight because it hits the queen", "i want to take on d5 with the knight because it hits the queen", False),
    ("i like this square for my knight", "i like this square for my knight", False),
    ("likes long walks and chess", "i like long walks and chess", False),  # not a quote
])
def test_what_is_worth_a_page(quote, text, kept):
    assert lasting(quote, text) is kept


def test_there_is_no_ugh_in_though():
    from luft.tutor.listen import _by_keywords

    assert _by_keywords("the knight hits the queen though").mood == "calm"
    assert _by_keywords("ugh, not again").mood == "frustrated"


@pytest.mark.parametrize("text", ["if he takes i take back with the pawn", "I can take back", "then i just recapture", "my knight takes back", "he takes, i take his queen back with my rook", "when she takes it I'd take back"])
def test_a_recapture_is_no_wish_to_undo_the_move(text):
    assert _by_keywords(text).intent != "takeback"


@pytest.mark.parametrize("text", ["can i take back?", "can i take it back", "i want to take back my move", "let me take that back", "i can take back my move right?", "undo"])
def test_a_wish_to_undo_the_move(text):
    assert _by_keywords(text).intent == "takeback"
