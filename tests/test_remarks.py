"""Small talk: what people say between the moves, and what Maren has to say to it at once."""
# ruff: noqa: F811

import json

import chess
import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.board import claims
from luft.board.model import Fact, Names
from luft.scenes import asked, remarks
from luft.scenes.lobby import Lobby
from luft.scenes.review import Review
from luft.tutor import compose
from luft.tutor.spoken import agree

pytestmark = pytest.mark.asyncio(loop_scope="module")
ITALIAN = "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3 f8c5".split()
LONG = "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3 f8c5 b1c3 d7d6 c1g5 h7h6 g5h4 g7g5 h4g3 c8g4 h2h3 g4f3 d1f3 c6d4 f3d1 c7c6 h3h4 d8b6".split()


async def _at(analyst, where: str) -> Desk:
    d = Desk(analyst)
    if where == "lobby":
        await d.room.push(Lobby(d.room))
    elif where == "playing":
        await d.game(ITALIAN)
    else:
        await d.game(LONG)
        await d.press("resign")
        await d.press("resign")
    return d


async def test_every_answer_has_its_lines():
    pools = {what for _, _, what in remarks.REMARKS if isinstance(what, str)} | {what for what in remarks.FOLLOW.values() if isinstance(what, str)} | set(remarks.FOLLOW)
    assert not {p for p in pools if p not in compose.LINES}


@pytest.mark.parametrize("where,text,act", [
    ("lobby", "hi", "offer"), ("lobby", "i only have ten minutes", "offer"), ("lobby", "my brother beat me again", "lost_to"), ("lobby", "i lost five games in a row yesterday", "in_a_row"),
    ("lobby", "i feel like i'm not improving", "stuck_where"), ("lobby", "how long until i am 1500?", "how_long"), ("lobby", "what a long day", "bad_day"), ("lobby", "you are so quiet", "you_are_quiet"),
    ("lobby", "tell me a joke", "joke"), ("lobby", "are you there?", "i_am_here"), ("lobby", "i don't believe you", "doubt"), ("lobby", "do you play?", "offer"), ("lobby", "who is rosa?", "offer"),
    ("lobby", "i hate puzzles", "offer"), ("lobby", "ok", "whenever"), ("lobby", "thanks, that was helpful", "aside_thanks"),
    ("playing", "my plan is to attack the king", "with_whom"), ("playing", "i'm going to push my pawns", "and_meanwhile"), ("playing", "i'm scared of his bishop", "scared_one"), ("playing", "i hate his knight", "scared_one"),
    ("playing", "this is so boring", "boring_position"), ("playing", "brb", "be_right_back"), ("playing", "he always plays so fast", "fast_foe"), ("playing", "he takes forever", "slow_foe"), ("playing", "is he good?", "foe_level"),
    ("playing", "that was a stupid move", "was_it_ok"), ("playing", "i like my bishop there", "like_it_there"), ("playing", "my knight is stuck", "where_would_you_like_it"), ("playing", "is this opening any good?", "looked"),
    ("playing", "let me think", "thinking"), ("playing", "ok", "your_move"), ("playing", "i'm so tired", "offer"), ("playing", "are you sure?", "quite_sure"),
    ("after", "gg", "good_game"), ("after", "i played so badly", "tally"), ("after", "he was just lucky", "lucky"), ("after", "i got nervous at the end", "nervous"), ("after", "that was fun", "offer"),
    ("after", "i should have taken the queen", "review_answer"), ("after", "i should have castled", "explore"), ("after", "what did i learn today?", "learned"), ("after", "what was my worst move?", "no_worst"),
])
async def test_she_has_an_answer(analyst, where, text, act):
    d = await _at(analyst, where)
    await d.say(text)
    assert d.acts[-1] == act, d.last


@pytest.mark.parametrize("where,text", [
    ("lobby", "can i get a good position from the italian game if black plays the two knights defence and i castle early"), ("lobby", "how do i get that"), ("lobby", "thanks, now tell me about pins and why they matter"),
    ("playing", "i walked into it"), ("playing", "i looked at it and saw nothing"), ("playing", "i checked him twice"), ("playing", "i want to play bishop to g5"), ("playing", "why did he do that?"), ("playing", "i'm going to lose"),
    ("playing", "my knight is pinned"), ("playing", "he said it was a good move"), ("after", "i got a rook for it"), ("after", "thanks, but why was the bishop move bad"),
])
async def test_what_is_no_remark(analyst, where, text):
    d = await _at(analyst, where)
    assert not await remarks.answer(d.room.top, text), d.last


def _had_a_lesson(d):
    """Before the first lesson she offers that, whatever they name."""
    s = d.room.store
    s.add("lessons", number=1, started=s.stamp(days=-1), ended=s.stamp(days=-1))


@pytest.mark.parametrize("where,talk", [
    ("playing", [("my plan is to attack the king", "with_whom"), ("with the queen and the bishop", "and_meanwhile"), ("he castles i guess", "then_decide")]),
    ("playing", [("do you think he saw it?", "assume_so"), ("he blocks it", "if_it_is_stopped")]),
    ("playing", [("i'm scared of his bishop", "scared_one"), ("my king protects it", "then_yours"), ("an attack on the kingside", "and_meanwhile")]),
    ("playing", [("this is so annoying", "annoying_foe"), ("his bishop", "scared_one")]),
    ("playing", [("that was a bad move", "was_it_ok"), ("why?", "why_fine")]),
    ("lobby", [("how are you?", "how_are_you"), ("good, thanks", "offer"), ("yes", "lesson_hello")]),
    ("lobby", [("what a day, i'm tired", "bad_day"), ("nothing", "bye")]),
    ("lobby", [("i lost again on lichess", "lost_elsewhere"), ("i hung my rook", "weakness")]),
    ("after", [("i think i get it now", "understood"), ("always look at what he wants first", "noted")]),
])
async def test_she_remembers_what_she_has_asked(analyst, where, talk):
    d = await _at(analyst, where)
    if ("i hung my rook", "weakness") in talk:
        _had_a_lesson(d)
    for text, act in talk:
        await d.say(text)
        assert d.acts[-1] == act, (text, d.last)


@pytest.mark.parametrize("text,told", [("my king protects it", False), ("well enough i think", True)])
async def test_who_protects_it_is_said_only_when_they_have_not(monkeypatch, text, told):
    room, said = Desk(None).room, []
    room.store.add("said", at=room.store.stamp(), who="maren", act="scared_one", text="Tomasz's bishop on c5 attacks your pawn on f2. How well is that protected?")

    async def say(scene, act, text, *rest, **more):
        said.append(text)

    monkeypatch.setattr(asked, "say", say)
    view = type("View", (), {"board": _board()})
    await remarks._taken_care_of(type("Scene", (), {"view": lambda self: view, "room": room, "names": Names(True, "Tomasz", "he", "him", "his")})(), None, text)
    assert ("your king protects it" in said[0]) is told


def _board(moves=ITALIAN) -> chess.Board:
    b = chess.Board()
    for u in moves:
        b.push_uci(u)
    return b


async def test_a_rating_they_name_is_where_she_begins(analyst):
    d = await _at(analyst, "lobby")
    await d.say("i'm about 800 on lichess")
    assert d.room.rating == 800 and d.acts[-1] == "rated_start"
    await d.say("is that good?")
    assert "people you play" in d.last
    d = await _at(analyst, "lobby")
    await d.say("my rating on chess.com is 700")
    assert d.room.rating == 900 and "900" in d.last  # the numbers over there run lower
    d = await _at(analyst, "lobby")
    assert not await remarks.answer(d.room.top, "i'm 1000 percent sure")


async def test_a_game_lost_here_is_looked_at(analyst):
    d = await _at(analyst, "after")
    await d.press("leave")
    await d.say("i lost again")
    assert d.acts[-1] == "offer" and "Tomasz" in d.last
    await d.say("yes")
    assert d.room.top.name in ("review", "moment")


async def _with_a_mistake(analyst):
    """A finished game in which the student once put the queen where it could be taken."""
    d = await _at(analyst, "after")
    s, id, b = d.room.store, d.room.top.id, _board(LONG[:20])
    s.add("mistakes", game=id, at=s.stamp(), source="game", ply=20, fen=b.fen(), played="f3d1", better="f3f6", kind="mistake", win_before=60, win_after=40)
    return d, id


async def test_numbers_of_a_finished_game(analyst):
    d, id = await _with_a_mistake(analyst)
    await d.say("what was my worst move?")
    assert "ove 11, queen to d1" in d.last
    await d.say("did i play better than last time?")
    assert d.acts[-1] == "nothing_to_compare"
    s = d.room.store
    s.set("games", id, curve=[50] * 25)
    other = s.add("games", started=s.stamp(), ended=s.stamp(), foe="rosa", foe_rating=800, you="white", moves=LONG, result="lost", reason="resignation", curve=[50, 30] * 12 + [50])
    d.room.top.id = other
    await d.say("did i play better than last time?")
    assert d.acts[-1] == "tally" and "twelve of twelve" in d.last and "none of twelve" in d.last, d.last


async def test_never_had_the_chance(analyst):
    d = await _at(analyst, "after")
    await d.say("i should have taken the queen")
    assert "never" in d.last and "queen" in d.last
    await d.say("i should have taken the pawn on e5")
    assert d.room.top.name == "explore"


async def test_before_the_first_moment_a_review_listens_for_itself(analyst):
    d, id = await _with_a_mistake(analyst)
    await d.room.push(Review(d.room, id))
    await d.quiet()
    review = next(x for x in d.room.stack if x.name == "review")
    if not review.over and review.at < 0:
        for text in ("ok", "i played badly", "i looked at it"):
            assert not await remarks.answer(review, text)
        assert await remarks.answer(review, "tell me a joke")


@pytest.mark.parametrize("told,right,wrong", [
    ("You resigned. You lost. Tomasz won.", ["You resigned.", "You lost.", "He won.", "Why did you resign?"], ["He resigned.", "When he resigned, what did you feel?", "You won."]),
    ("Tomasz resigned. Tomasz lost. You won.", ["He resigned. What was the last thing he played?", "You won."], ["You resigned.", "You lost.", "Why did you resign?"]),
    ("", ["Nobody ever won a game by resigning."], ["He resigned.", "You won.", "Tomasz lost.", "Tomasz won, and that is that."]),
])
async def test_who_resigned_is_a_claim(told, right, wrong):
    context = claims.Context(names=Names(True, "Tomasz", "he", "him", "his"), cited=(Fact("ending", "result", told, 1),) if told else ())
    assert not [x for x in right if claims.check(x, context)]
    assert not [x for x in wrong if not claims.check(x, context)]


@pytest.mark.parametrize("text,right", [
    ("They wants your pawn on e4.", "They want your pawn on e4."), ("How does they answer?", "How do they answer?"), ("What has they got?", "What have they got?"),
    ("They is up to something.", "They are up to something."), ("The pawn they protects is on d5.", "The pawn they protect is on d5."), ("Then their knight wins it.", "Then their knight wins it."),
])
async def test_they_take_the_plural(text, right):
    assert agree(text) == right


async def test_the_tally_counts_only_their_own_moves():
    room = Desk(None).room
    s = room.store
    level, fell = [50] * 25, [50] * 6 + [20] * 19  # after move six of the game, which was Black's
    for you, curve, good in (("white", level, 12), ("black", level, 12), ("black", fell, 11), ("white", fell, 12)):
        id = s.add("games", started=s.stamp(), foe="tomasz", foe_rating=830, you=you, moves=LONG, result="lost", reason="resignation", curve=curve)
        scene = type("Scene", (), {"room": room, "names": Names(you == "white", "Tomasz", "he", "him", "his")})()
        fact = asked.tally(scene, id)
        assert (fact.data["good"], fact.data["all"]) == (good, 12), (you, fact.text)


async def test_no_small_talk_about_a_game_that_belongs_to_a_lesson(analyst):
    d = await _at(analyst, "playing")
    d.room.top.lesson, d.room.top.result = True, "won"
    assert not remarks._place(d.room.top) and not await remarks.answer(d.room.top, "gg")


@pytest.mark.parametrize("text", ["can you give me a hint, please?", "hint", "i need a hint"])
async def test_a_hint_with_nothing_on_the_board(analyst, text):
    d = await _at(analyst, "lobby")
    await d.say(text)
    assert d.acts[-1] == "offer" and d.last.endswith("?")
    await d.say("yes")
    assert d.room.top.name in ("cards", "lobby")  # without games there may be nothing to set up


async def test_a_tip_comes_from_their_own_games_when_there_are_any(analyst):
    d = await _at(analyst, "lobby")
    await d.say("any tips?")
    assert d.acts[-1] == "tip"
    habit = "Before a rook leaves the back rank, ask who guards it."
    d.room.store.add("notes", at=d.room.store.stamp(), kind="habit", text=habit, source="mistake 1")
    await d.say("give me some advice")
    assert d.acts[-1] == "tip_of_yours" and habit in d.last


async def test_what_they_confess_leads_to_the_game_it_was_in(analyst):
    """"I was only looking at my own attack": no question, and yet it wants more than a nod."""
    d = await _at(analyst, "lobby")
    await d.say("i was only looking at my own attack, and i did not see the bishop")
    assert d.acts[-1] == "in_which_game"  # no game is known yet
    s = d.room.store
    id = s.add("games", started=s.stamp(days=-1), ended=s.stamp(days=-1), foe="rosa", foe_rating=740, you="white", moves=json.dumps(LONG), curve="[]", result="lost")
    s.add("mistakes", game=id, at=s.stamp(days=-1), source="game", ply=20, fen=_board(LONG[:20]).fen(), played="f3d1", better="f3f6", kind="mistake", win_before=60, win_after=40, told=0)
    await d.say("i didn't see his knight")
    assert d.acts[-1] == "offer" and "Rosa" in d.last and "yesterday" in d.last
    await d.say("yes")
    assert d.room.top.name in ("review", "moment")


async def test_a_habit_they_name_is_worked_on(analyst):
    d = await _at(analyst, "lobby")
    _had_a_lesson(d)
    await d.say("i always forget to look at his move")
    assert d.acts[-1] == "weakness" and "what the other side wants" in d.last
