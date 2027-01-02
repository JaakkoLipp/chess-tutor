"""Positions to solve: what she says about them has to fit the position, also when the engine is short with its answer."""

import chess
import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.board import words
from luft.lessons import positions
from luft.scenes.cards import Cards, Task
from luft.scenes.lobby import Lobby
from luft.store.db import Store
from luft.tutor import compose

pytestmark = pytest.mark.asyncio(loop_scope="module")
FORK = Task("8/pppb2kr/2n1p3/3p2p1/3P2N1/2P1P3/PP1K1PP1/7R w - - 0 20", "theme", "fork", answer=("h1h7", "g7h7", "g4f6", "h7g6", "f6d7"))
NOTHING = ("quiet", "trick", "nothing to win")


async def _dealt(analyst, *tasks: Task) -> Desk:  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.go(Cards(d.room, list(tasks)))
    await d.quiet()
    return d


async def test_a_trick_is_not_called_quiet(analyst):  # noqa: F811
    d = await _dealt(analyst, FORK)
    await d.press("hint")
    assert d.acts[-1] == "hint1" and not any(w in d.last.lower() for w in NOTHING)
    await d.move("h1h7")
    assert d.acts[-1] == "goes_on" and not any(w in d.last.lower() for w in NOTHING)
    d = await _dealt(analyst, FORK)
    await d.press("show")
    assert "knight" in d.last.lower()  # the fork itself, not only the first move


async def test_who_names_a_piece_is_asked_for_the_move(analyst):  # noqa: F811
    d = await _dealt(analyst, FORK)
    await d.say("the rook on h7?")
    assert d.acts[-1] == "play_it" and not d.room.top.done


async def test_a_quiet_position_has_something_to_stay_away_from(analyst):  # noqa: F811
    p = positions.quiet(Store(":memory:"), 800, 3)[1]
    board, trap = chess.Board(p["fen"]), chess.Move.from_uci(p["avoid"])
    assert trap in board.legal_moves
    best = (await analyst.lines(board, 1))[0].moves[0]
    d = await _dealt(analyst, Task(p["fen"], "quiet", "quiet", avoid=p["avoid"]))
    await d.move(best.uci())
    assert d.acts[-1] == "solved" and words.say(board, trap).lower() in d.last.lower()
    assert all("{that}" in t.lower() for t in compose.AVOIDED)


async def _best(d: Desk, analyst) -> str:  # noqa: F811
    move = (await analyst.lines(d.room.top.board, 1))[0].moves[0].uci()
    await d.move(move)
    return move


async def test_a_combination_is_played_to_the_end(analyst):  # noqa: F811
    """The first move of a skewer is a check and nothing more. What it was for comes two moves later."""
    d = await _dealt(analyst, Task("r7/pb3Q2/1p6/3P4/1PP4k/8/P7/2K3Nq w - - 17 53", "theme", "skewer"))
    await d.move("f7h7")
    top = d.room.top
    assert d.acts[-1] == "goes_on" and not top.done and top.board.turn == chess.WHITE and "king" in d.last
    here = top.board.fen()
    await d.move("a2a3")  # and now not that
    assert d.acts[-1] == "not_yet" and top.board.fen() == here and top.wrong == 1
    await d.move("h7h1")
    said = " ".join(b["text"] for b in [m for m in d.got if m["t"] == "tutor"][-1]["beats"])
    assert d.acts[-1] == "solved" and top.done and "takes Black's queen on h1" in said and "skewer" in said
    assert [x["right"] for x in top.log] == [False] and d.room.store.value("select count(*) from attempts") == 1


async def test_what_is_over_after_one_move_is_over(analyst):  # noqa: F811
    d = await _dealt(analyst, Task("8/6kp/6p1/8/5r1P/6PK/5P2/8 w - - 3 49", "theme", "loose"))
    await d.move("g3f4")
    assert d.acts[-1] == "solved" and d.room.top.log[-1]["right"]


async def test_a_mate_in_two_is_played_until_it_is_mate(analyst):  # noqa: F811
    d = await _dealt(analyst, Task("rn2q2k/5rpp/pp2Q3/8/8/8/1P4PP/5R1K w - - 0 31", "theme", "backrank"))
    await d.move("e6e8")
    assert d.acts[-1] == "goes_on" and "ends the game" not in d.last
    await _best(d, analyst)
    assert d.acts[-1] == "solved" and ", mate." in d.last


async def test_a_pawn_that_gets_through_need_not_be_walked_there(analyst):  # noqa: F811
    d = await _dealt(analyst, Task("8/8/2p5/3p2K1/7P/3kP3/8/8 w - - 1 50", "theme", "endgame"))
    await d.move("h4h5")
    assert d.acts[-1] == "solved" and "goes to h5" not in d.last and d.room.top.board.fen().split()[1] == "b", d.last


async def test_a_moment_of_their_own_with_something_to_avoid_ends_with_the_move(analyst):  # noqa: F811
    """They had walked into something. Not to do it again is all there is to find."""
    card = {"id": 1, "mistake": 1, "kind": "allowed", "reply": "", "played": "a2a3", "step": 0}
    top = Cards(Desk(analyst).room, [Task(FORK.fen, "own", "fork", card=card)])
    assert top.calm and not Cards(top.room, [FORK]).calm
