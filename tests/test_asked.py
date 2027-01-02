"""What everybody asks: was that okay, who is better, what does he want, how am I doing?"""

import chess
import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.board.model import Names
from luft.scenes.asked import named, points, swapped
from luft.scenes.lobby import Lobby
from luft.scenes.review import Review
from luft.tutor import compose, glossary

pytestmark = pytest.mark.asyncio(loop_scope="module")
GAME = ("e2e4 e7e5 d1h5 d8e7 h5e2 b8c6 b1c3 c6d4 e2d1 d7d6 g1f3 c8g4 h2h3 g4f3 g2f3 e8c8 c3b5 c8b8 b5d4 e5d4 f1c4 g8f6 d1e2 d6d5 c4d5 f6d5 e4d5 d8d5 c2c4 d5e5 e1g1 e5e2 "
        "b2b3 e7g5 g1h2 f8d6 h2h1 g5f4 c1b2 f4h2").split()  # Tomasz wins with mate on move 20


@pytest.mark.parametrize("text,ply", [
    ("was the trade on d5 ok", 24), ("i thought the exchange on d5 was fine, was it?", 24), ("what about move 12?", 22), ("was his move 12 good?", 23), ("the 20th move", 38),
    ("was knight f3 ok", 10), ("where i lost my queen", 28), ("was the trade on a1 ok", None), ("i dont know", None),
    ("it ended when he got a rook on the second rank", 31), ("when his queen came to h2", 39), ("when he mated me", 39), ("when my bishop went to d5", 24), ("his knight on f6 was strong", 21),
])
async def test_which_move_do_they_mean(text, ply):
    moves = [chess.Move.from_uci(u) for u in GAME]
    curve = {28: 45, 29: 8}  # c4 is what cost the queen
    assert named(text, chess.Board(), moves, Names(chess.WHITE, "Tomasz"), curve) == ply


async def test_what_came_off():
    b, moves = chess.Board(), [chess.Move.from_uci(u) for u in GAME]
    for m in moves[:24]:
        b.push(m)
    assert swapped(b, moves[24:]) == "a knight for a bishop"  # and a pawn each


async def test_that_names_nothing():
    assert not points("was that ok?") and not points("did i mess up?") and points("was the queen move ok?")


async def test_was_that_okay(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.game(GAME[:10])
    await d.move("g1f3")
    await d.say("was that ok?")
    assert d.acts[-1] == "was_it_ok"
    await d.say("was the trade on c6 ok?")  # there was none: she asks instead of answering for another move
    assert d.acts[-1] == "was_it_ok" and "which" in d.last.lower()


async def test_a_mistake_is_a_talk_and_not_a_mark(analyst):  # noqa: F811
    d = Desk(analyst)
    game = await d.game([*GAME[:8], "e2e3", "d4c2"])  # queen to e3, and the knight has forked everything
    await d.say("was queen e3 a mistake?")
    assert d.acts[-1] == "was_it_ok" and "after the game" in d.last.lower() or "game is over" in d.last.lower()
    assert len(game.notes) == 1
    await d.say("was queen e3 bad?")
    assert len(game.notes) == 1  # not twice


async def test_who_is_better(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.game([], "4k3/8/8/8/8/8/4P3/3QK3 w - - 0 1")
    await d.say("am i winning?")
    assert d.acts[-1] == "standing" and "queen and a pawn" in d.last


async def test_the_threat_comes_in_steps(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.game([], "r1b1kbnr/ppppqppp/8/4p3/3nP3/2N1Q3/PPPP1PPP/R1B1KBNR w KQkq - 0 1")  # the knight threatens c2
    for level in (1, 2, 3):
        await d.say("what does he want?")
        assert d.acts[-1] == "threat" and "c2" not in d.last, level
    await d.say("what does he want?")
    assert "c2" in d.last


async def test_how_did_i_play(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    curve = [50, 52, 51, 45, 44, 44, 43, 43, 45, 45, 42, 42, 42, 40, 40, 41, 41, 38, 38, 38, 38, 38, 38, 30, 30, 28, 28, 28, 28, 8, 8, 2, 2, 1, 1, 1, 1, 1, 1, 0, 0]
    id = d.room.store.add("games", started=d.room.store.stamp(), ended=d.room.store.stamp(), foe="tomasz", foe_rating=830, you="white", moves=GAME, result="lost", reason="checkmate", curve=curve)
    await d.room.push(Review(d.room, id))
    await d.say("how did i play?")
    assert d.acts[-1] == "review_answer" and "sixteen" in d.last.lower() and "twenty" in d.last.lower()
    await d.say("what about the trade on d5?")
    assert d.room.top.name == "moment" and d.room.top.v.move.uci() == "c4d5"  # that one was a mistake: it gets a talk of its own


async def test_she_says_what_she_is(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    for text in ("are you a real person?", "am i talking to a human", "who are you?", "are you an ai", "how long have you been teaching?", "do you have kids?"):
        assert glossary.about_her(text)
        await d.say(text)
        assert "program" in d.last or "software" in d.last
    assert not glossary.about_her("are you sure?") and not glossary.about_her("is that a real threat")


def _another(s, game: int) -> None:
    """A second open moment of the same game. With a single one she goes straight to it and asks nothing."""
    b = chess.Board()
    for u in GAME[:24]:
        b.push_uci(u)
    s.add("mistakes", game=game, ply=24, at=s.stamp(), source="game", fen=b.fen(), played="c4d5", reply="d5e5", better="c4b3", idea="loose", kind="allowed", win_before=50, win_after=38, ms=1500, hints=0, solved=0, told=0, pieces="[]")


async def test_where_it_turned_is_looked_up(analyst):  # noqa: F811
    """They name the place where they felt it. She knows from the curve that it was decided before that."""
    d = Desk(analyst)
    s = d.room.store
    curve = [50] * 29 + [8] * 12
    id = s.add("games", started=s.stamp(), ended=s.stamp(), foe="tomasz", foe_rating=830, you="white", moves=GAME, result="lost", reason="checkmate", curve=curve)
    before = chess.Board()
    for u in GAME[:28]:
        before.push_uci(u)
    s.add("mistakes", game=id, ply=28, at=s.stamp(), source="game", fen=before.fen(), played="c2c4", reply="d5e5", better="e2e7", idea="pin", kind="allowed", win_before=50, win_after=8, ms=1500, hints=0, solved=0, told=0, pieces="[]")
    _another(s, id)
    await d.room.push(Lobby(d.room))
    await d.room.go(Review(d.room, id))
    await d.quiet()
    await d.say("in the opening i was fine. it ended when he got a rook on the second rank")
    said = next(m for m in d.got if m["t"] == "tutor" and m["act"] == "review_answer")["beats"]
    text = " ".join(b["text"] for b in said)
    assert "one move" in text.lower() and ("opening" in text or "move" in text)
    assert d.room.top.name == "moment" and d.room.top.v.move.uci() == "c2c4"


async def test_when_they_leave_the_choice_to_her(analyst):  # noqa: F811
    """"I don't know, you pick" names no moment, so hers is not "another one"."""
    d = Desk(analyst)
    s = d.room.store
    id = s.add("games", started=s.stamp(), ended=s.stamp(), foe="tomasz", foe_rating=830, you="white", moves=GAME, result="lost", reason="checkmate", curve=[50] * 29 + [8] * 12)
    before = chess.Board()
    for u in GAME[:28]:
        before.push_uci(u)
    s.add("mistakes", game=id, ply=28, at=s.stamp(), source="game", fen=before.fen(), played="c2c4", reply="d5e5", better="e2e7", idea="pin", kind="allowed", win_before=50, win_after=8, ms=1500, hints=0, solved=0, told=0, pieces="[]")
    _another(s, id)
    await d.room.push(Lobby(d.room))
    await d.room.go(Review(d.room, id))
    await d.quiet()
    await d.say("i dont know, you pick")
    said = next(m for m in d.got if m["t"] == "tutor" and m["act"] == "review_answer")["beats"][0]["text"]
    assert said in compose.LINES["mine_then"] and d.room.top.name == "moment"


async def test_a_moment_that_is_behind_them_is_not_new(analyst):  # noqa: F811
    """They name a mistake that was solved during the game. She says so and offers one that is still open; whoever insists gets it again."""
    d = Desk(analyst)
    s = d.room.store
    id = s.add("games", started=s.stamp(), ended=s.stamp(), foe="tomasz", foe_rating=830, you="white", moves=GAME, result="lost", reason="checkmate", curve=[50] * 29 + [8] * 12)
    for ply, played, better, idea, solved in ((28, "c2c4", "e2e7", "pin", 1), (24, "c4d5", "c4b3", "loose", 0), (22, GAME[22], "h2h3", "loose", 0)):
        b = chess.Board()
        for u in GAME[:ply]:
            b.push_uci(u)
        s.add("mistakes", game=id, ply=ply, at=s.stamp(), source="game", fen=b.fen(), played=played, reply="d5e5", better=better, idea=idea, kind="allowed", win_before=50, win_after=8, ms=1500, hints=0,
              solved=solved, told=solved, words="i wanted to hit his rook" if solved else None, pieces="[]")
    await d.room.push(Lobby(d.room))
    await d.room.go(Review(d.room, id))
    await d.quiet()
    await d.say("when i lost my queen")
    assert d.acts[-1] == "been_through" and "I wanted to hit his rook" in d.last
    await d.say("no, that one again please")
    assert d.room.top.name == "moment" and d.room.top.v.move == chess.Move.from_uci("c2c4")


@pytest.mark.parametrize("text, uci", [("when he took my knight", "h2h3"), ("i lost my queen", "c2c4"), ("he got my bishop", "c4d5")])
async def test_what_they_lost_names_the_move(text, uci):
    moves = [chess.Move.from_uci(u) for u in GAME]
    curve = {i: 50 if i <= 28 else 8 for i in range(len(moves) + 1)} | {13: 41, 25: 23}
    i = named(text, chess.Board(), moves, Names(chess.WHITE, "Tomasz", "he", "him", "his"), curve)
    assert i is not None and moves[i].uci() == uci


async def test_it_is_clear_which_move_she_speaks_of():
    assert all("{That" in t or "{He}" in t or "{he}" in t or t.startswith("~") for k in ("harmless", "weaker") for t in compose.LINES[k])


@pytest.mark.parametrize("text, id", [
    ("how do i stop blundering?", "blunder"), ("is it good to trade pieces when i'm ahead?", "trade_or_not"), ("what does it mean to trade?", "trade"), ("how do i count who wins when everybody takes on one square?", "how_to_count"), ("what should i do when i'm behind?", "behind"), ("should i resign?", "resigning"), ("what is the fried liver?", "fried_liver"),
    ("how do i attack the king?", "attacking"), ("what is the kingside?", "wings"),
])
async def test_everyday_questions_have_an_answer(text, id):
    assert glossary.find(text, 1)[0].id == id
