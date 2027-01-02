"""A lesson: where we left off, one goal, practice, a sentence of their own, a small task. All of it works without a language model."""

import json
import random

import chess
import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.lessons import homework, plan, skills
from luft.scenes.lesson import Lesson, _agrees, _picks_own
from luft.scenes.lobby import Lobby
from luft.store.db import Store

pytestmark = pytest.mark.asyncio(loop_scope="module")
SENTENCE = "when he moves a piece i ask what it attacks now"


async def _lesson(analyst, number: int = 3, *, takeaway: str = SENTENCE, own: int = 1, goal: str = "fork", games: int = 1, cost: str = "") -> Desk:  # noqa: F811
    """A student who has had `number` - 1 lessons, and `games` games since the last one. `cost`: what those games were lost by."""
    d = Desk(analyst)
    s = d.room.store
    await d.room.push(Lobby(d.room))
    for n in range(1, number):
        s.add("lessons", number=n, started=s.stamp(days=-2 * (number - n)), ended=s.stamp(days=-2 * (number - n)), goal=goal, why="", takeaway=takeaway, own_words=own)
    for _ in range(games):
        g = s.add("games", started=s.stamp(hours=-5), ended=s.stamp(hours=-4), foe="tomasz", foe_rating=830, you="white", moves=["e2e4", "e7e5"], result="lost", reason="checkmate")
        if cost:
            s.add("mistakes", game=g, at=s.stamp(hours=-4), source="game", fen="", played="e2e4", idea=cost, kind="allowed", win_before=60, win_after=30)
    await d.room.go(Lesson(d.room))
    await d.quiet()
    return d


def _said(d: Desk) -> str:
    return " ".join(b["text"] for b in [m for m in d.got if m["t"] == "tutor"][-1]["beats"])


async def test_the_sentence_they_took_home_comes_back(analyst):  # noqa: F811
    d = await _lesson(analyst, 3)
    assert "hen he moves a piece I ask what it attacks now" in _said(d) and _said(d).endswith("?")
    await d.say("yes, twice")
    assert d.room.top.stage in ("ready", "choose") and "oday" in _said(d)


async def test_every_second_time_they_say_it_themselves(analyst):  # noqa: F811
    for text, kind in (("i look at what his piece attacks when he moves it", "recall_yes"), ("something with pieces", "recall_near"), ("no idea", "recall_no")):
        d = await _lesson(analyst, 4)
        assert d.room.top.stage == "recall" and "attacks" not in _said(d)  # she asks before she tells, here too
        await d.say(text)
        first = d.got[-1]["beats"][0]["text"] if d.got[-1]["t"] == "tutor" else [m for m in d.got if m["t"] == "tutor"][-1]["beats"][0]["text"]
        assert ("attacks now" in first) == (kind != "recall_yes"), first


async def test_a_sentence_she_had_lent_them_is_not_called_theirs(analyst):  # noqa: F811
    d = await _lesson(analyst, 3, takeaway=plan.GOALS["pin"][1], own=0)
    assert "lent" in _said(d) or "sentence of mine" in _said(d)


async def test_what_they_bring_up_is_today_s_subject(analyst):  # noqa: F811
    d = await _lesson(analyst, 3, cost="rushed_move")
    assert d.room.top.goal.skill == "patience"
    await d.say("i keep playing the first move i see")
    assert "few seconds before the hand moves" in _said(d) and not _said(d).startswith("Today is about")


async def test_a_complaint_changes_the_plan_and_a_success_does_not(analyst):  # noqa: F811
    d = await _lesson(analyst, 3, goal="pin")
    before = d.room.top.goal.skill
    await d.say("i dont see the back rank coming, three times now")
    goal = d.room.top.goal.skill
    assert goal == "backrank" != before and "back rank" in _said(d)
    assert d.room.store.value("select goal from lessons order by id desc limit 1") == "backrank"
    d = await _lesson(analyst, 3, goal="pin")
    before = d.room.top.goal.skill
    await d.say("i looked at what he attacks before my move and it helped")
    assert d.room.top.goal.skill == before


async def test_a_lesson_from_hello_to_homework(analyst):  # noqa: F811
    d = await _lesson(analyst, 3)
    await d.say("nothing much")
    lesson = d.room.top
    lesson.at, lesson.stage = 2, "practice"
    await lesson.resume({"done": [{"right": 1, "source": "theme"}, {"right": 0, "source": "own"}, {"right": 1, "source": "quiet"}]})
    assert "wo of" in _said(d) and "When" in _said(d)
    await d.say("When I like a move I look for his answer first.")
    row = d.room.store.row("select * from lessons order by id desc limit 1")
    assert row["takeaway"].startswith("When I like a move") and row["own_words"] == 1 and row["ended"] and lesson.stage == "over"
    assert json.loads(row["steps"]) and homework.open_task(d.room.store)
    kept = [m["act"] for m in d.got if m["t"] == "tutor"]
    assert kept[-2:] == ["kept", "homework"]


async def test_she_explains_before_she_asks_and_shows_their_own_move(analyst):  # noqa: F811
    from luft.lessons import plan
    from luft.tutor import compose

    d = await _lesson(analyst, 3)
    s, lesson = d.room.store, d.room.top
    fen = "rnbqkb1r/p2ppnpp/2p5/1p6/8/1P1P1Q2/P1P2PPP/RNB1K1NR b KQkq - 0 7"
    game = s.add("games", started=s.stamp(), foe="rosa", foe_rating=740, you="black", moves=[], start_fen=fen, result="lost")
    s.add("mistakes", game=game, ply=0, at=s.stamp(), source="game", fen=fen, played="f7g5", reply="c1g5", idea="loose", kind="allowed", win_before=50, win_after=10, pieces=[["knight", "g5"]])
    lesson.goal = plan.Goal("loose", *plan.GOALS["loose"], lesson.goal.why, False)
    lesson.at, lesson.stage = 1, "choose"
    await d.room.handle({"t": "act", "name": "choose", "args": {"own": False}})
    await d.quiet()
    said = [b["text"] for b in [m for m in d.got if m["t"] == "tutor"][-1]["beats"]]
    assert "Something of yours can take back" in said[0] and "against Rosa" in said[1] and "bishop takes your knight on g5" in said[2], said
    assert lesson.stage == "ready" and d.room.top is lesson and lesson.view().you == chess.BLACK
    await d.press("next")
    assert d.room.top.name == "cards"
    lesson.at, lesson.stage = 3, "words"
    d.room.stack.pop()
    await d.say("When in doubt, attack the queen.")
    assert lesson.stage == "words" and d.acts[-1] == "own_words"
    await d.say("When I move a piece I look what it was protecting.")
    assert lesson.stage == "over"
    assert set(plan.EXPLAIN) == set(plan.GOALS) and not any(compose._STOCK.search(t) for t in plan.EXPLAIN.values() if hasattr(compose, "_STOCK"))


async def test_the_first_lesson_puts_what_she_saw_next_to_what_they_said(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    lesson = Lesson(d.room)
    await d.room.go(lesson)
    await d.say("beat my brother")
    assert _said(d).endswith("what does it usually look like?")
    lesson.told = "backrank"
    s = d.room.store
    s.put("skills", {"backrank": {"rating": 500, "n": 6, "history": [500]}, "fork": {"rating": 620, "n": 6, "history": [620]}})
    lesson.results, lesson.at = [{"right": r, "source": "theme"} for r in (1, 0, 1, 0, 1, 0)], 4
    await lesson._what_i_saw()
    assert "What you told me yourself is where we begin: the back rank" in _said(d) and "In three of the six positions" in _said(d)
    lesson.told = "opening"
    await lesson._what_i_saw()
    assert "You told me about the first ten moves" in _said(d) and "I'd begin with the back rank" in _said(d)
    assert s.value("select text from notes where kind = 'goal'") == "beat my brother"


async def test_what_was_said_on_the_way_in_is_not_asked_again(analyst):  # noqa: F811
    for notes, asks, asked in (({}, "What do you want from your chess?", 0), ({"goal": "win once against my brother"}, "When you lose a game", 1), ({"goal": "win once", "about": "I always hang my pieces"}, "in a hurry", 1)):
        d = Desk(analyst)
        await d.room.push(Lobby(d.room))
        for kind, text in notes.items():
            d.room.store.add("notes", at=d.room.store.stamp(), kind=kind, text=text, source="said")
        await d.room.go(Lesson(d.room))
        await d.quiet()
        assert asks in _said(d) and d.room.top.asked == asked and d.room.top.told == ("loose" if "about" in notes else None)
        await d.say("mostly when the clock is short and i panic")
        assert d.room.store.value("select count(*) from notes where kind = 'goal'") == 1  # their first answer is a goal only when she has asked for one


@pytest.mark.parametrize(("moves", "kept", "says"), [
    ("e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 e1g1", 0, "In the short game you castled on move four, and there was nothing I would have stopped you for."),
    ("e2e4 e7e5 g1f3 b8c6", 2, "In the short game your king was still in the middle at the end. Two moments from it will come back to you as positions."),
    ("e2e4 e7e5 e1e2 b8c6 e2d3", 1, "One moment from the short game will come back to you as a position."),
])
async def test_she_has_watched_the_short_game(analyst, moves, kept, says):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    lesson, s = Lesson(d.room), d.room.store
    g = s.add("games", started=s.stamp(), foe="tomasz", foe_rating=830, you="white", moves=moves.split(), result="stopped", reason="after ten moves", lesson=lesson.id)
    for i in range(kept):
        m = s.add("mistakes", game=g, at=s.stamp(), source="game", fen=f"{i}", played="e2e4", idea="loose", kind="allowed")
        s.add("cards", mistake=m, fen=f"{i}", idea="loose", answer="", due=s.stamp(), created=s.stamp())
    assert lesson._in_the_game() == says


async def test_the_plan_says_why_it_moves_on():
    s = Store(":memory:")
    s.add("lessons", number=2, started=s.stamp(days=-2), ended=s.stamp(days=-2), goal="fork", why="", takeaway="")
    for right in (0, 1, 1, 1):
        s.add("attempts", at=s.stamp(), source="theme", skill="fork", right=right)
    assert plan.rests(s, "pin") == ""  # four are too few to say so
    s.add("attempts", at=s.stamp(), source="theme", skill="fork", right=1)
    assert "In positions you see it by now, four of the last five, so that can rest." in plan.rests(s, "pin") and plan.rests(s, "fork") == ""
    _lost_by(s, "fork")
    assert plan.rests(s, "pin") == ""  # in a game it still costs them something


def _lost_by(s: Store, idea: str, family: str = "missed_threat", **when) -> None:
    at = s.stamp(**(when or {"hours": -3}))
    g = s.add("games", started=at, ended=at, foe="rosa", foe_rating=800, you="white", moves=["e2e4"], result="lost", reason="checkmate")
    s.add("mistakes", game=g, at=at, source="game", fen="", played="e2e4", idea=idea, kind="allowed", family=family, win_before=60, win_after=30, pieces='[["bishop", "c4"], ["rook", "a1"]]', ms=2300)


async def test_a_reason_is_something_that_can_be_looked_up():
    s = Store(":memory:")
    _lost_by(s, "loose", hours=-30)
    _lost_by(s, "loose")
    assert plan.reason(s, "loose").text == "In two of your last two games it cost you something."
    assert "against Rosa: " in plan.last_time(s, "loose", random.Random(1)) and "bishop on c4" in plan.last_time(s, "loose", random.Random(1))
    for right in (1, 1, 0, 1, 1):
        s.add("attempts", at=s.stamp(), source="theme", skill="loose", right=right)
    assert plan.reason(s, "loose").text == "In positions you see it by now, four of the last five. In your games not yet: it cost you something in two of the last two."
    _lost_by(s, "loose", family="rushed_move")
    assert "the move took you two seconds, and " in plan.last_time(s, "patience", random.Random(1))
    assert plan.last_time(s, "endgame", random.Random(1)) == ""


async def test_what_happened_before_the_lesson_about_it_weighs_less():
    s = Store(":memory:")
    _lost_by(s, "loose", days=-3)
    before = plan.scores(s)["loose"]
    s.add("lessons", number=2, started=s.stamp(days=-2), ended=s.stamp(days=-2), goal="loose", why="", takeaway="")
    s.add("lessons", number=3, started=s.stamp(days=-1), ended=s.stamp(days=-1), goal="pin", why="", takeaway="")
    assert plan.scores(s)["loose"] < before
    _lost_by(s, "loose")
    assert plan.scores(s)["loose"] > before  # it has happened again since


async def test_what_they_say_about_themselves_counts_for_the_plan():
    s = Store(":memory:")
    calm = plan.scores(s)["endgame"]
    s.add("notes", at=s.stamp(), kind="about", text="I am terrible at endgames", source="said")
    assert plan.scores(s)["endgame"] > calm


async def test_homework_says_what_to_do_for_every_subject():
    for skill in plan.GOALS:
        s = Store(":memory:")
        one, two = homework.give(s, 1, skill, random.Random(1)), homework.give(s, 2, skill, random.Random(1))
        assert one["text"].startswith("Solve three positions") and one["text"].endswith(".") and two["text"].startswith("Play one game with ")
        assert skill in homework.IN_EACH or "positions about" in one["text"]


@pytest.mark.parametrize(("text", "skill"), [
    ("i keep playing the first move i see", "patience"), ("I play way too fast", "patience"), ("my knights keep getting taken for free", "loose"), ("usually i drop my queen and then its over", "loose"),
    ("I run out of ideas and then I just push pawns", "planning"), ("i never look at what he attacks", "threats"), ("i miscalculate when it gets long", "calculation"), ("i don't know any openings", "opening"),
    ("he always mates me on the back rank", "backrank"), ("dunno, it just falls apart somewhere", None), ("have fun I guess", None),
])
async def test_they_name_it_in_their_own_words(text, skill):
    assert skills.named(text) == skill


@pytest.mark.parametrize(("text", "agrees"), [("yes, once", True), ("yeah that sounds about right", True), ("not really", False), ("no, i forgot", False), ("no idea", None), ("against Rosa I lost a rook", None)])
async def test_yes_no_or_neither(text, agrees):
    assert _agrees(text) is agrees


@pytest.mark.parametrize(("text", "own"), [("my own", True), ("the first one", True), ("something new please", False), ("a new one", False), ("you choose", None), ("what is a pin?", None)])
async def test_what_first(text, own):
    assert _picks_own(text) is own


async def test_homework_that_was_not_done_is_said_plainly():
    s = Store(":memory:")
    task = homework.give(s, 1, "fork", random.Random(1))
    assert homework.check(s, task).text == "The homework was three positions. They are still waiting for you."
    s.add("attempts", at=s.stamp(), source="theme", skill="fork", right=1)
    assert homework.check(s, task).text == "The homework was three positions, and you solved one."


async def test_when_she_says_she_writes_it_down_she_does(analyst):  # noqa: F811
    from luft.scenes import talk
    from luft.tutor.listen import Heard

    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await talk.reply(d.room.top, Heard("my brother always beats me at christmas and i want to win once", intent="goal"))
    assert d.room.store.value("select text from notes where kind = 'goal'") == "my brother always beats me at christmas and i want to win once"


async def test_she_does_not_claim_to_take_notes_when_she_does_not():
    from luft.tutor.speak import Brief, Writer

    w = Writer(None, seed=1)
    for text, noted, fine in (("One win. I'll write that down.", True, True), ("One win. I'll write that down.", False, False), ("That goes into the notebook.", False, False), ("Winning once is a fair thing to want.", False, True)):
        said, trouble = w._check(Brief(act="goal", job="", noted=noted), [{"say": text, "uses": []}], [])
        assert bool(said) == fine, (text, trouble)


async def test_after_a_miss_she_says_what_there_was_to_find(analyst):  # noqa: F811
    """The first move was right, the second one lets the pawn through. What they want to know is where the rook was won."""
    from luft.scenes.cards import Cards, Task

    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.push(Cards(d.room, [Task("8/R3K2P/7r/8/4k3/8/8/8 b - - 10 73", "theme", "skewer")], inside=1, quick=True))
    await d.quiet()
    await d.move("e4d5")
    assert "Your rook takes White's pawn on h7, check" in _said(d) and "f8" not in _said(d)
    await d.room.push(Cards(d.room, [Task("6k1/2p2ppp/R1r2q2/1p6/3P4/1PP2N2/1P3PPP/6K1 w - - 0 23", "theme", "backrank")], inside=1, quick=True))
    await d.quiet()
    await d.move("f3h4")
    assert "Your rook to a8, check." in _said(d) and "Your rook takes Black's queen on d8, mate." in _said(d)  # a mate is shown to its end
