"""Questions about their own time here. Every number has to be the one in the database."""
# ruff: noqa: F811

from datetime import UTC, datetime, timedelta

import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.lessons import homework
from luft.scenes import recall
from luft.scenes.lobby import Lobby

pytestmark = pytest.mark.asyncio(loop_scope="module")
NOW = datetime(2026, 3, 12, 18, 0, tzinfo=UTC)  # a Thursday
MOVES = "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3 f8c5 b1c3 d7d6 c1g5 h7h6 g5h4 g7g5 h4g3 c8g4 h2h3 g4f3 d1f3 c6d4 f3d1 c7c6 h3h4 d8b6".split()


async def _known(analyst=None) -> Desk:
    """Three weeks of games: Rosa beaten once, Tomasz twice lost and once drawn, and the short game of the first lesson."""
    d = Desk(analyst)
    s = d.room.store
    s.now = lambda: NOW

    def day(n: int) -> str:
        return (NOW - timedelta(days=n)).isoformat(timespec="seconds")

    for foe, result, ago, fell in (("pekka", "stopped", 20, 0), ("tomasz", "lost", 20, 6), ("rosa", "won", 9, 0), ("tomasz", "drawn", 3, 2), ("tomasz", "lost", 1, 4)):
        curve = [50]
        for i in range(24):
            curve.append(curve[-1] - (7 if i % 2 == 0 and i // 2 < fell else 0))
        s.add("games", started=day(ago), ended=day(ago), foe=foe, foe_rating=800, you="white", moves=MOVES, result=result, reason="", curve=curve, lesson=1 if result == "stopped" else None)
    for n, ago in ((3, 9), (5, 1)):
        for i in range(n):
            s.add("attempts", at=day(ago), source="own", skill="fork", right=int(i > 0))
    s.add("lessons", number=1, started=day(20), ended=day(20), takeaway="look at his move first.", goal=None)
    s.add("lessons", number=2, started=day(9), ended=day(9), takeaway="count before I take", goal="fork")
    await d.room.push(Lobby(d.room))
    d.got.clear()
    return d


@pytest.mark.parametrize("question,right", [
    ("how many games have i played?", "Five games: one won, two lost, one drawn and one stopped early."),
    ("how many games did i win?", "One of five. The others: two lost, one drawn and one stopped early."),
    ("how many games have i won this week?", "None of two this week. The others: one lost and one drawn."),
    ("how many games did i play last week?", "One game last week. You won it."),
    ("how many games did i lose yesterday?", "One game yesterday. You lost it."),
    ("how often did i beat tomasz?", "Three games against Tomasz: two lost and one drawn. The last one was yesterday."),
    ("have i ever beaten rosa?", "Yes, last week."),
    ("have i ever beaten tomasz?", "Not yet. Against Tomasz it is two lost and one drawn."),
    ("did i play tomasz yesterday?", "One game against Tomasz yesterday. You lost it."),
    ("how did i do against rosa?", "One game against Rosa, last week. You won it."),
    ("have i ever played ines?", "You have not played Ines yet. Shall I set up a game?"),
    ("what is my record?", "Five games: one won, two lost, one drawn and one stopped early."),
    ("who did i lose to last?", "You lost to Tomasz yesterday."),
    ("when did i last win?", "You won against Rosa last week."),
    ("did i win my last game?", "You lost to Tomasz yesterday."),
    ("what was my worst game?", "The one against Tomasz three weeks ago."),
    ("which game was my best?", "The one against Rosa last week."),
    ("what was my homework?", "There is none at the moment. You get one at the end of a lesson."),
    ("how many puzzles did i solve?", "Eight positions, and you solved six."),
    ("how many positions did i solve yesterday?", "Five positions yesterday, and you solved four."),
    ("did i do any puzzles on monday?", "None on Monday. The last ones were yesterday."),
    ("how many positions are waiting?", "None is waiting at the moment."),
    ("how many lessons have we had?", "Two lessons. Your last lesson was last week, and it was about"),
    ("what did we do last time?", "What you took home from it: \"count before I take\"."),
    ("how long have we been doing this?", "We started three weeks ago. Since then: five games, two lessons and eight positions."),
    ("what did i do this week?", "This week: two games and five positions."),
    ("did i play today?", "Nothing here yet today. The last time was yesterday."),
    ("what do you know about me?", "Five games so far: one won, two lost, one drawn and one stopped early."),
])
async def test_she_counts_and_does_not_guess(question, right):
    d = await _known()
    assert await recall.answer(d.room.top, question), question
    text = "\n".join(r["text"] for r in reversed(d.room.store.rows("select text from said where who = 'maren' order by id desc limit 3")))
    assert right in text, text


@pytest.mark.parametrize("text", [
    "how many games should i play a week?", "how many games does it take to get better?", "how many moves did i play?", "let's do the homework", "i won against my brother", "how do i win a rook ending?", "what did he do?", "is he winning?",
    "what do you think about my last move?", "how often should i check for threats?", "what does the bishop do?", "how many pieces has he lost?", "did i miss something?", "have i lost a pawn?",
])
async def test_what_is_no_question_about_the_past(text):
    d = await _known()
    assert not await recall.answer(d.room.top, text), d.last


async def test_homework_is_told_as_it_stands():
    d = await _known()
    s = d.room.store
    homework.give(s, 2, "fork", d.room.rng)
    await d.say("what is my homework?")
    assert "three positions about" in d.last and "None of them is solved yet." in d.last and d.room.offer == ("start_cards", {})
    s.add("attempts", at=s.stamp(hours=1), source="theme", skill="fork", right=1)
    await d.say("did i do my homework?")
    assert "One of them is solved." in d.last
    for _ in range(2):
        s.add("attempts", at=s.stamp(hours=1), source="theme", skill="fork", right=1)
    await d.say("did i do my homework?")
    assert "all of them" in d.last and "next lesson" in d.last and not d.room.offer


async def test_an_offer_is_made_only_when_nothing_is_going_on(analyst):
    d = await _known(analyst)
    await d.game(["e2e4", "e7e5"])
    d.room.top.result = None
    await d.say("have i ever played ines?")
    assert d.last == "You haven't played Ines yet." and not d.room.offer


@pytest.mark.parametrize("text,act", [
    ("i don't want to do homework", "start_game"), ("i don't feel like puzzles today", "start_game"), ("i don't want to play tomasz again", "start_game"), ("i'm sick of puzzles", "start_game"), ("no more lessons please", "start_game"), ("i don't want to play", "start_cards"),
])
async def test_what_they_refuse_does_not_start(text, act):
    d = await _known()
    await d.say(text)
    assert d.room.top.name == "lobby" and d.room.offer and d.room.offer[0] == act, d.last
    assert "tomasz" not in str(d.room.offer) or "tomasz" not in text


async def test_somebody_who_is_not_in_the_club():
    d = await _known()
    await d.say("can i play magnus?")
    assert d.acts[-1] == "offer" and "name" in d.last
    await d.say("i lost to ines")
    assert "no game in which Ines beat you" in d.last
    await d.say("i lost to tomasz yesterday")
    assert "Shall we" in d.last and d.room.offer[0] == "start_review"


async def test_days_of_their_own_calendar():
    for text, name in (("yesterday", "yesterday"), ("today", "today"), ("this week", "this week"), ("last month", "last month"), ("on monday", "on Monday"), ("on thursday", "on Thursday"), ("ever", "")):
        assert recall.span(text, NOW).name == name
    monday, week = recall.span("on monday", NOW), recall.span("last week", NOW)
    assert monday.start < (NOW - timedelta(days=3)).isoformat() < monday.end and week.start < (NOW - timedelta(days=9)).isoformat() < week.end
