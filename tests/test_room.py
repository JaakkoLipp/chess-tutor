"""The whole room without a browser and without a language model: real rules, real engine, every line written by code."""

import asyncio
import json
import re

import numpy as np
import pytest
import pytest_asyncio

from luft.engine.stockfish import Analyst
from luft.room import Room
from luft.scenes.game import Game
from luft.scenes.lobby import Lobby
from luft.store.db import Store
from luft.tutor.llm import LLM

pytestmark = pytest.mark.asyncio(loop_scope="module")


class People:
    """Players who have no preferences."""

    def policy(self, board, *_):
        moves = list(board.legal_moves)
        return {m: 1 / len(moves) for m in moves}

    def by_rating(self, board, ratings, foe=None):
        moves = list(board.legal_moves)
        return moves, np.full((len(ratings), len(moves)), 1 / len(moves))


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def analyst():
    async with Analyst(slots=1) as a:
        yield a


class Desk:
    """What a browser would see and do."""

    def __init__(self, analyst):
        self.room = Room(Store(":memory:"), analyst, People(), LLM(), None, seed=1)
        self.room.tempo = 0
        self.got: list[dict] = []
        self.room.listeners.add(self._take)

    async def _take(self, msg):
        self.got.append(msg)

    async def quiet(self):
        while tasks := [t for t in self.room.tasks if not t.done()]:
            await asyncio.wait(tasks, timeout=20)

    async def game(self, moves: list[str], fen: str | None = None, you: str = "white") -> Game:
        await self.room.push(Lobby(self.room))
        id = self.room.store.add("games", started=self.room.store.stamp(), foe="tomasz", foe_rating=830, you=you, moves=moves, start_fen=fen)
        game = Game.again(self.room, id)
        await self.room.push(game)
        await self.quiet()
        return game

    async def move(self, uci: str):
        await self.room.handle({"t": "move", "uci": uci, "ms": 9000})
        await self.quiet()

    async def say(self, text: str):
        await self.room.handle({"t": "say", "text": text})
        await self.quiet()

    async def press(self, name: str):
        await self.room.handle({"t": "act", "name": name})
        await self.quiet()

    @property
    def acts(self) -> list[str]:
        return [m["act"] for m in self.got if m["t"] == "tutor"]

    @property
    def last(self) -> str:
        return " ".join(b["text"] for b in [m for m in self.got if m["t"] == "tutor"][-1]["beats"])


async def test_mating_move_ends_the_game_and_she_says_so(analyst):
    d = Desk(analyst)
    game = await d.game(["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6"])
    await d.move("h5f7")
    assert (game.result, game.reason) == ("won", "checkmate")
    assert d.acts[-1] == "game_over" and re.search("you won|yours|goes to you", d.last, re.I)
    assert not d.room.busy
    curve = json.loads(d.room.store.value("select curve from games"))
    assert len(curve) == 8 and None not in curve and curve[-1] == 100  # no holes, and mate is a hundred for whoever gives it


async def test_being_mated_ends_the_game_too(analyst):
    d = Desk(analyst)
    game = await d.game([], "6k1/8/8/8/8/6q1/8/r5K1 w - - 0 1")  # it is mate already
    assert game.result == "lost" and d.acts[-1] == "game_over"


async def test_a_mistake_is_talked_about_until_it_is_understood(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    await d.move("c3d5")
    assert d.room.top.name == "moment" and d.acts == ["ask"] and "?" in d.last
    await d.say("i win a pawn and hit the queen")
    assert "e5" not in d.last  # nothing is given away yet
    while d.room.top.stage in ("ask", "probe"):
        await d.say("i win a pawn and hit the queen")
    await d.say("the bishop")
    assert d.acts[-1] == "half" and d.last.endswith("?")
    await d.say("his queen takes the bishop")
    assert "found" in d.acts
    if d.room.top.stage == "split":
        await d.say("no, i did not see it")
    await d.move("e1c1")
    assert d.acts[-1] == "then"  # he can still take, and there is one good answer
    await d.move("f3f4")
    assert d.acts[-1] == "then_hint"
    await d.move("d1d5")
    assert {"then_found", "close"} <= set(d.acts)
    assert d.room.top.name == "game"
    assert d.room.store.value("select solved from mistakes") == 1


async def test_a_forbidden_move_is_explained_once(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    for _ in range(2):
        await d.room.handle({"t": "refused", "from": "e5", "to": "g7"})
    assert d.acts == ["refused"] and "between your king and Tomasz's queen" in d.last


async def test_after_the_game_she_asks_before_she_shows(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    await d.move("c3d5")
    await d.press("play_on")
    await d.press("resign")
    assert d.acts[-1] == "game_over" and "one moment" in d.last.lower() and d.last.endswith("?")
    await d.press("start_review")
    assert d.room.top.name == "review" and d.acts[-1] == "review" and d.last.endswith("?")
    await d.say("when i took on d5 with the knight")
    assert d.room.top.name == "moment" and "review_answer" in d.acts
    await d.press("play_on")
    assert d.room.top.name == "review" and d.acts[-1] == "review_end"
