import re

import pytest

from luft.board import hints
from luft.tutor import style
from luft.tutor.speak import beyond_the_board


@pytest.mark.parametrize("line", [
    "Great job!", "Let's take a closer look at the board.", "Remember, pieces need protection.", "That's a good question.",
    "Well done, you saw it.", "Don't worry, it happens to everyone.", "I hear you: that hurt.", "Okay, what now?",
    "It isn't about speed, it's about looking.", "Knight takes. 🙂",
])
def test_stock_phrases_are_caught(line):
    assert style.check(line, [])


@pytest.mark.parametrize("line", [
    "Knight to g5. What did you want from it?", "Your queen has company on that diagonal.", "Nine seconds for that one. Tell me about them.",
    "Which of your pieces is standing alone?", "Rosa is waiting. Let her wait.", "You might as well castle first.",
])
def test_plain_talk_passes(line):
    assert style.check(line, []) == []


def test_praise_needs_a_reason():
    assert style.check("That was clever.", [])
    assert not style.check("That was clever.", [], praise=True)


def test_the_same_template_counts_as_repetition():
    assert style.repeats("What does her bishop see from b4?", ["What does her knight see from c7?"])
    assert style.repeats("What were you hoping for with the rook?", ["What were you after?", "What were you hoping for with the queen?"])
    assert not style.repeats("Who guards the rook?", ["What does her knight see from c7?"])


@pytest.mark.parametrize("text", [
    "No. Not that bad.", "The queens can wait. What could you have taken?", "It is fine.", "Your king is safe.", "That was a good move.", "Nothing terrible, and no harm done.",
    "Forget the knight.", "Your position is better now.", "Not the knight. What else?",
])
def test_no_verdicts_of_her_own(text):
    assert any("verdict" in p or "does not matter" in p or "praise" in p for p in style.check(text, []))


@pytest.mark.parametrize(("text", "facts"), [
    ("Is your king safe there?", ()), ("Which of your pieces is loose?", ()), ("Your king is not safe on g8.", ("Your king is not safe on g8.",)), ("The knight takes on e5. What then?", ()),
])
def test_questions_and_facts_may_judge(text, facts):
    assert not [p for p in style.check(text, [], facts=facts) if "verdict" in p or "does not matter" in p]


FACTS = ["Tomasz's queen takes your bishop on e5, check. You cannot recapture.", "After that you have a bishop less."]


@pytest.mark.parametrize("text", ["After that your queen is lost.", "If you give check on d8, he can put a pawn in between.", "After rook to d8 his king runs to f8.", "Then his king is on the way to c7.", "Your bishop will escape."])
def test_looking_ahead_needs_a_fact(text):
    assert beyond_the_board(text, FACTS)


@pytest.mark.parametrize("text", ["If the queen takes on e5, it is check.", "After that you have a bishop less.", "What would his queen do then?", "Then it is your turn to look.", "His queen takes on e5."])
def test_facts_and_questions_may_look_ahead(text):
    assert not beyond_the_board(text, FACTS)


@pytest.mark.parametrize("text, kept", [
    ("So before, I saw him go king to b6 and I just sort of stopped there, like okay, that's fine for me. This time I actually kept going past that, what does he do after.", "This time I actually kept going past that, what does he do after."),
    ("Um, I checked who could take it first", "I checked who could take it first"),
    ("Honestly? No idea. I looked at what his bishop could do before I moved.", "I looked at what his bishop could do before I moved."),
    ("hm not sure", ""),
    ("what do you mean by that?", ""),
])
def test_the_sentence_worth_keeping(text, kept):
    from luft.scenes.moment import LOOKED
    from luft.tutor.compose import essence

    assert essence(text, LOOKED) == kept
    assert not kept or kept.lower() in " ".join(text.split()).lower()  # word for word


def test_every_thinking_error_can_be_said_in_more_than_one_way():
    from luft.tutor.diagnosis import ERRORS

    for e in ERRORS.values():
        always, mostly = (set(hints.usable(tuple(e["about_you"]), flags)) for flags in (set(), {"took", "hit", "victim", "pawn"}))
        assert len(always) >= 3 and len(mostly) >= 5 and len(set(e["habit"])) >= 6, e["id"]
        for flags in ({"real", "queen"}, {"real", "standing", "knight"}, {"pawn", "took"}):  # and whatever is so on the board, there is a choice
            assert len(hints.usable(tuple(e["about_you"]), flags)) >= 3 and len(hints.usable(tuple(e["habit"]), flags)) >= 3, (e["id"], flags)
        assert all(re.match(r"(?:[\w !]+\|)?(?:[A-Z]|\{[A-Z])", t) and t.endswith((".", "?")) for t in (*e["about_you"], *e["habit"]))


@pytest.mark.parametrize("text, sounds", [
    ("Take Leila's rook on f6. Which squares can it reach in one move from where it sits?", True),
    ("Stuck, as you say. So take the rook on a5 first: which squares can Kwame's rook reach?", True),
    ("Look at Leila's rook on f6. Which squares can it reach?", False),
    ("What could take your rook on f6?", False),
])
def test_take_is_a_capture_and_nothing_else(text, sounds):
    from luft.tutor import style

    assert any("sounds like a capture" in p for p in style.check(text, [])) == sounds


@pytest.mark.parametrize(("sentence", "keep"), [
    ("I looked at her pieces this time, and whether anything was attacking my queen", True), ("I checked if he can give me check first", True), ("I looked at what he actually has to respond to", True),
    ("The pawn on e4 just takes it", False), ("The king is covered now so there is no discovered check", False), ("I'm getting the pawn and the knight at the same time", False), ("I saw that my knight on f6 is protected", False)])
def test_only_sentences_that_last_go_into_the_notebook(sentence, keep):
    from luft.scenes.moment import LOOKED
    from luft.tutor.compose import lasting

    assert lasting(sentence, LOOKED) == keep
