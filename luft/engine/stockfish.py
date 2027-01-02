"""Stockfish behind a small async API. It decides what is true.

Searches are limited by nodes, not by time, and start from an empty hash table, so the same position always gets the same
answer on every computer. The tutor must not change its mind because the laptop was busy.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections import OrderedDict

import chess
import chess.engine

from luft import home
from luft.board.model import Line

NODES = 250_000  # about a third of a second on one modest core, far more than an 800-1600 game needs


class Analyst:
    def __init__(self, slots: int = 2, nodes: int = NODES, path: str | None = None):
        self.slots, self.nodes, self.path = slots, nodes, path
        self._free: asyncio.Queue[chess.engine.UciProtocol] = asyncio.Queue()
        self._engines: list[chess.engine.UciProtocol] = []
        self._closing = False
        self._cache: OrderedDict[tuple, asyncio.Future] = OrderedDict()

    async def start(self) -> Analyst:
        for _ in range(self.slots):
            await self._spawn()
        return self

    async def _spawn(self) -> None:
        _, engine = await chess.engine.popen_uci(self.path or home.stockfish())
        await engine.configure({"Threads": 1, "Hash": 32})
        self._engines.append(engine)
        self._free.put_nowait(engine)

    async def close(self) -> None:
        self._closing = True
        for e in self._engines:
            with contextlib.suppress(TimeoutError, chess.engine.EngineError):
                await asyncio.wait_for(e.quit(), 2)

    async def __aenter__(self) -> Analyst:
        return await self.start()

    async def __aexit__(self, *exc) -> None:
        await self.close()

    async def lines(self, board: chess.Board, n: int = 3, nodes: int | None = None, only: tuple[chess.Move, ...] = ()) -> tuple[Line, ...]:
        """The `n` best lines, best first, scored for the side to move. Empty when the game is over."""
        if board.is_game_over():
            return ()
        key = (board.fen(), n, nodes or self.nodes, only)
        if key not in self._cache:
            self._cache[key] = asyncio.ensure_future(self._search(board.copy(stack=False), n, nodes or self.nodes, only))
            if len(self._cache) > 5000:
                self._cache.popitem(last=False)
        try:
            return await asyncio.shield(self._cache[key])
        except Exception:
            self._cache.pop(key, None)  # do not remember a failure
            raise

    async def _search(self, board, n, nodes, only) -> tuple[Line, ...]:
        engine = await self._free.get()
        try:
            infos = await engine.analyse(board, chess.engine.Limit(nodes=nodes), multipv=n, game=object(), root_moves=list(only) or None)
        except chess.engine.EngineTerminatedError:
            if not self._closing:
                self._engines.remove(engine)
                await self._spawn()  # a new one takes its place
            raise
        except BaseException:
            self._free.put_nowait(engine)  # it is still alive, so the next question can have it
            raise
        self._free.put_nowait(engine)
        out = []
        for i in infos if isinstance(infos, list) else [infos]:
            s = i["score"].pov(board.turn)
            out.append(Line(tuple(i.get("pv", ())), None if s.is_mate() else s.score(), s.mate()))
        return tuple(out)

    async def best(self, board: chess.Board, nodes: int | None = None) -> Line | None:
        lines = await self.lines(board, 1, nodes)
        return lines[0] if lines else None
