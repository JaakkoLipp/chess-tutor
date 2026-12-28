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
    assert d.acts[-1] == "solved" and not any(w in d.last.lower() for w in NOTHING)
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
