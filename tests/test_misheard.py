"""Sentences that Maren once got wrong, played through the whole room again. The students in the tutor test have said them."""

import re

import chess
import pytest
import pytest_asyncio
from test_room import Desk

from luft.board.judge import judge
from luft.board.model import Names
from luft.engine.stockfish import Analyst
from luft.scenes.lobby import Lobby
from luft.scenes.moment import Moment

pytestmark = pytest.mark.asyncio(loop_scope="module")
HE, SHE = ("he", "him", "his"), ("she", "her", "her")


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def analyst():
    async with Analyst(slots=1) as a:
        yield a


async def _asked(analyst, fen: str, move: str, foe: str, thinking: str) -> Desk:
    """The talk about this move, up to the first hint."""
    d, board = Desk(analyst), chess.Board(fen)
    d.room.rng.random = lambda: 0.5
    await d.room.push(Lobby(d.room))
    v = await judge(analyst, board, chess.Move.from_uci(move))
    await d.room.push(Moment(d.room, v, Names(board.turn, foe, *(SHE if foe == "Rosa" else HE)), ms=9000, source="review"))
    await d.quiet()
    while d.room.top.stage in ("ask", "probe"):
        await d.say(thinking)
    return d


GREEDY = ("r1bqk2r/1pp1nppp/1p1p1n2/1P2N3/4P3/2PP4/P4PPP/RN1QKB1R w KQkq - 0 10", "e5g4", "Pekka", "i was worried about the knight on f6 so i attacked it")
PIN = ("rnbqkb1r/ppp2ppp/3p1n2/3Pp1B1/4P3/8/PPP2PPP/RN1QKBNR b KQkq - 2 4", "c8g4", "Rosa", "i thought the bishop on e7 was still there in my head")
CENTRE = ("r1bqkb1r/pp3ppp/2n2n2/3Pp3/2B5/5N2/PP3PPP/RNBQK2R b KQkq - 0 8", "f6d5", "Tomasz", "i counted two attackers and two defenders")
CORNER = ("8/1pr4p/4k1p1/p3p1P1/B2b4/1K5R/N7/8 w - - 2 36", "h3h7", "Rosa", "it was free so i took it")
WON = ("1R6/4kppp/8/8/3p2P1/3Q1B2/q2r1P1P/6K1 w - - 2 30", "d3e3", "Rosa", "i was already winning, just wanted to give check and finish it")
KING = ("4r1k1/p5pp/8/1pp1P3/4R1P1/8/P6P/2K5 b - - 0 23", "c5c4", "Tomasz", "didnt know what to do, just pushed a pawn")
TRADE = ("r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9", "e3c5", "Tomasz", "it was an even trade, i thought it makes things simpler")


@pytest.mark.parametrize(("talk", "said", "stage", "answers"), [
    # The right move, and a recapture they count on: it is played out for them.
    (GREEDY, "Pekka's bishop can just take my knight on g4, and my queen takes back... so I'm losing a knight for a bishop?", "retry", "Your queen can take back, and then Pekka's knight takes your queen on g4."),
    (PIN, "Her bishop takes on f6, and I take back with the pawn", "retry", "Your pawn can take back, and then Rosa's queen takes your bishop on g4."),
    # The right piece on the wrong square: right, and where it really stands.
    (PIN, "Oh, the bishop on g4 could take on f6, right? It's on the diagonal from there.", "retry", "The bishop on g4 is yours. Rosa's is on g5."),
    (CENTRE, "His bishop takes d5. I only counted the pawns and knights around that square \u2014 the bishop on g2 was on a diagonal I didn't include.", "retry", "On g2 stands Tomasz's pawn, not a bishop."),
    # Pieces that are not there, or not theirs.
    (WON, "Right, she's the one with the knight. So my pawn on d4 takes on e3, then it's her knight on f5 that gets taken for free.", "hint", "There is no knight on the board any more."),
    (WON, "The pawn on e3? No wait, it's her pawn on d4... no, I mean my pawn on d4 takes back on e3, and that's it, right?", "retry", "The pawn on d4 is Rosa's."),
    (KING, "No clue, honestly. Maybe my knight? It's been sitting there a while.", "hint", "You have no knight any more."),
    # A half of the answer is a half of the answer.
    (CORNER, "Oh. The rook. It's my own rook. I moved it up there and it's just sitting on h7.", "hint", "h7"),
    # "My queen on h5" when she is still on f3: that is the move they mean.
    (TRADE, "Oh \u2014 my queen on f3, I could just put her on h5 and that's check on his king.", "why", ""),
])
async def test_she_answers_what_they_said(analyst, talk, said, stage, answers):
    d = await _asked(analyst, *talk)
    await d.say(said)
    assert answers in d.last, d.last
    assert d.room.top.stage == stage


async def test_a_recapture_that_is_not_there(analyst):
    d = await _asked(analyst, *CORNER)
    await d.say("his rook takes my rook on h7")
    assert d.room.top.stage == "retry"
    await d.say("I mean, I'd have to take back with something, right? Probably just my other piece up there")
    assert "Nothing of yours can take back on h7." in d.last and d.room.top.stage == "retry"


async def test_still_talking_about_the_first_move(analyst):
    """The position is theirs again. A remark about the first move gets no lecture and no small talk."""
    from luft.tutor import compose

    d = await _asked(analyst, *GREEDY)
    await d.say("his bishop takes my knight")
    if d.room.top.stage == "split":
        await d.say("no, i did not see it")
    await d.say("oh. so the knight on g4 was in his way all along")
    assert d.last in compose.lines("instead"), d.last


async def test_only_the_beginning(analyst):
    """The bishop takes on f6, and that is only the first half of it. The second half is played out on the board."""
    d = await _asked(analyst, "r1b2rk1/p4pbp/5np1/2QNq1B1/8/8/PPP1BPPP/3R1RK1 b - - 1 16", "e5e2", "Pekka", "it looked strong there and i wanted to grab that bishop")
    await d.say("Oh... his bishop could take my knight on f6, couldn't it?")
    beats = [m for m in d.got if m["t"] == "tutor"][-1]["beats"]
    assert re.search(r"Then Pekka's knight to e7, check\.", d.last), d.last
    assert [c["uci"] for c in beats[0]["cues"] if c["do"] == "play"][:1] == ["g5f6"] and len([c for c in beats[0]["cues"] if c["do"] == "play"]) == 3
