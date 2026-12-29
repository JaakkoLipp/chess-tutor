"""What may go into the notebook: the student's own words, and only what is still true next week."""

import pytest

from luft.tutor import listen
from luft.tutor.listen import Heard, _by_keywords, lasting, second_look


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


@pytest.mark.parametrize("text", ["I figured that's what Tomasz would do, and I already had my reply ready for it.", "i knew what he would play", "i already had my answer planned"])
def test_an_answer_they_were_sure_of_is_an_expectation(text):
    from luft.tutor.listen import Heard, second_look

    assert next(iter(second_look(Heard(text, "explains", {"carried_on": text})).reasons)) == "expected"


@pytest.mark.parametrize(("text", "said", "first"), [
    ("I was thinking you'd play rook to c8, and I already knew what to do after that.", {"expected": "I was thinking you'd play rook to c8", "line": "I already knew what to do after that"}, "expected"),
    ("I had a line worked out, but honestly I lost track of where everything was.", {"line": "I had a line worked out", "lost_track": "I lost track of where everything was"}, "lost_track"),
    ("I had this whole line going, then I couldn't actually remember where everything was.", {"line": "I had this whole line going"}, "lost_track"),
    ("I saw them answering with the knight to f6, and it looked good for me so I just stopped there.", {"expected": "I saw them answering with the knight to f6", "line": "I just stopped there"}, "line"),
])
def test_what_they_own_up_to_comes_before_what_they_describe(text, said, first):
    from luft.tutor.listen import Heard, second_look

    assert next(iter(second_look(Heard(text, "explains", said)).reasons)) == first


def test_eyes_on_one_part_of_the_board():
    from luft.tutor.listen import Heard, second_look

    assert "near" in second_look(Heard("I was just looking at the pieces near the action, I guess.", "explains", {})).reasons


def test_a_habit_is_no_goal():
    from luft.tutor.listen import _WISH

    assert not _WISH.search("i look at what is attacked now before i move")
    assert all(_WISH.search(t) for t in ("I want to stop hanging pieces", "1000 on lichess", "get better at endgames", "id like to beat my brother"))


@pytest.mark.parametrize(("text", "wish"), [
    ("skip", "play_on"), ("ok skip this one please", "play_on"), ("let's move on, this one is boring me and i want to play", "play_on"), ("what's next?", "play_on"),
    ("I have looked at every single piece on this board, help", "hint"), ("Honestly I have been staring at this for ages and I would like a hint", "hint"),
    ("apparently there's a bishop sitting way back on c1 that my eyes just skipped right over", "explains"),
    ("I was sure Rosa play queen to h5, so I already know what I do next. I not look at her other moves.", "explains"),
    ("I didn't really think about which other pieces could come help, just the queen and vibes", "explains"),
])
def test_a_wish_is_short_or_comes_first(text, wish):
    """Without the language model a few words decide. In the middle of a long sentence they mean something else."""
    assert _by_keywords(text).intent == wish


def test_where_the_looking_ended_beats_what_was_there_to_take():
    """"It was just sitting there … I did not go past that point." The pawn was the bait; that they stopped looking is the reason."""
    h = second_look(Heard("I saw it was just sitting there. Then their rook comes to e8 with check, that looked fine for me, so I grabbed it. Didn't really go past that point, honestly.",
                          "explains", {"free": "I saw it was just sitting there", "line": "their rook comes to e8 with check, that looked fine for me"}))
    assert next(iter(h.reasons)) == "line"


def test_whose_recapture_it_was():
    h = second_look(Heard("I just assumed the recapture was automatic. Turns out he had other plans.", "explains", {"took_back": "just assumed the recapture was automatic"}))
    assert "in_between" in h.reasons and "took_back" not in h.reasons
    for text in ("They took on f4 so I took back, it was automatic.", "I figured I'd just take back."):
        assert "took_back" in second_look(Heard(text, "explains", {"took_back": text.rstrip(".")})).reasons


def test_i_already_knew_what_i_would_do_is_an_expectation():
    """"I already knew what I was gonna do after that" is no line that stopped early: the answer was settled before the opponent had moved."""
    for text in ("I already knew what I was gonna do after that.", "I already knew what I would play.", "I'd already know what to do."):
        assert listen._SURE.search(text), text
    assert not listen._SURE.search("I already knew what the queen was doing.")


@pytest.mark.parametrize("text", ["I not look at her other moves", "I didn't look at the queen", "never even saw it", "I hadn't noticed that", "I was only looking at my own attack"])
def test_owning_up(text):
    """Then nobody has to ask whether they had seen it."""
    assert listen.owned_up(text)


@pytest.mark.parametrize("text", ["I looked at her queen first", "she had a check there", "it looked natural"])
def test_and_this_is_not(text):
    assert not listen.owned_up(text)


def test_nobody_came_along():
    """"I wasn't thinking about what else I could bring in" is about a piece that goes alone, whatever the model calls it."""
    text = "I wasn't thinking about what else I could bring in."
    assert "alone" in second_look(Heard(text, reasons={"own_side": text})).reasons
    text = "That's all I was thinking about."
    assert "alone" not in second_look(Heard(text, reasons={"alone": text})).reasons
