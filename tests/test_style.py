import pytest

from luft.tutor import style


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
