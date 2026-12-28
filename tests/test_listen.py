"""What may go into the notebook: the student's own words, and only what is still true next week."""

import pytest

from luft.tutor.listen import lasting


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
