"""When does Maren stop the game? Rarely, and only when the moment can teach something.

Three questions decide it. How much did the move cost? Could this student have seen it (Maia: do players a few hundred points
stronger avoid the move clearly more often)? Is it what we are working on? Everything else goes into the notebook, for the
talk after the game.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import chess

from luft.board.model import MATE_GAIN, Verdict
from luft.engine.maia import People
from luft.lessons import skills

PER_GAME = {"none": 0, "few": 1, "some": 3, "many": 6}
APART = {"none": 0, "few": 16, "some": 8, "many": 4}  # half moves between two interruptions
BAR = {"none": 99.0, "few": 1.5, "some": 1.0, "many": 0.7}

BIG = 5  # a whole rook or more, gone on the next move. She says so, however short ago she spoke last


@dataclass(frozen=True)
class Common:
    """What people do in this position, out of a hundred. From Maia, so these are honest numbers."""

    here: float  # play this move at the student's level
    above: float  # play it 400 points higher
    best: float  # play the best move at the student's level

    @property
    def teachable(self) -> float:
        """1 when stronger players avoid the move and the student's level does not; 0 when everybody plays it."""
        return max(0.0, min(1.0, 1.0 - self.above / max(self.here, 1.0)))


async def common(people: People, v: Verdict, rating: int) -> Common:
    moves, p = await asyncio.to_thread(people.by_rating, v.board, [rating, rating + 400], rating)
    played, best = moves.index(v.move), moves.index(v.best[0].moves[0])
    return Common(100 * float(p[0, played]), 100 * float(p[1, played]), 100 * float(p[0, best]))


@dataclass(frozen=True)
class Choice:
    stop: bool
    note: bool
    value: float
    why: str


def decided(v: Verdict) -> bool:
    """The move did not change who is winning, or the game was lost already: nothing to gain from stopping."""
    return v.win_before < 12 or v.win_after > 80


def simple_enough(v: Verdict) -> float:
    """Can the point be explained in a move or two? Long quiet lines are for later."""
    if v.idea.id == "quiet":
        return 0.6 if v.plain else 0.4
    if v.idea.ply <= 1:
        return 1.0
    return 0.7 if v.idea.ply <= 3 else 0.4


def choose(v: Verdict, c: Common | None, *, setting: str = "some", stops: list[int] = (), mood: str = "calm", working_on: set[str] = frozenset(), weak: set[str] = frozenset()) -> Choice:
    """`stops` are the half moves at which she has stopped this game already, `weak` the skills the student has most trouble with."""
    if not v.is_mistake:
        return Choice(False, False, 0.0, "no mistake")
    if v.idea.id == "quiet" and not v.plain:
        return Choice(False, False, 0.0, "nothing she could show them on the board")
    ply = v.board.ply()
    value = min(v.drop, 45.0) / 20.0 * simple_enough(v)
    if v.idea.gain >= MATE_GAIN:
        value *= 1.2
    if c is not None:
        value *= 0.55 + 0.75 * c.teachable
    if {v.idea.id, v.plain} & working_on:
        value *= 1.5
    elif skills.of(v.plain or v.idea.id) in weak:
        value *= 1.2
    if decided(v):
        return Choice(False, True, value, "the game was decided anyway")
    setting = setting if setting in PER_GAME else "some"
    limit, apart = PER_GAME[setting], APART[setting]
    if limit and ply > 50:
        limit += 1
    if mood in ("frustrated", "tired"):
        limit, apart = max(1, limit - 2), 2 * apart
    if setting != "none" and v.kind == "allowed" and v.idea.gain >= BIG and v.idea.ply <= 1 and len(stops) < limit + 2:
        return Choice(True, True, value, "a queen, a rook or the king: nobody watches that in silence")
    if len(stops) >= limit:
        return Choice(False, True, value, "enough interruptions for one game")
    if 3 <= v.idea.gain < MATE_GAIN and v.idea.ply <= 1 and v.kind == "allowed" and mood not in ("frustrated", "tired"):
        apart //= 2  # a whole piece for nothing: there is hardly anything they can learn more from
    if stops and ply - stops[-1] < apart:
        return Choice(False, True, value, "too soon after the last one")
    bar = BAR[setting] + 0.35 * len(stops)
    return Choice(value >= bar, True, value, "worth stopping for" if value >= bar else "worth a note")


def hurried(times: list[int], forced: list[bool]) -> bool:
    """Three quick moves among the last four, in positions where there was something to think about."""
    last = [ms for ms, f in list(zip(times, forced, strict=True))[-4:] if not f]
    return len(last) >= 3 and sum(0 < ms < 2500 for ms in last) >= 3


def forced(board: chess.Board, move: chess.Move) -> bool:
    """A recapture or the only move: nobody needs time for that."""
    if board.legal_moves.count() <= 2:
        return True
    return bool(board.move_stack) and board.is_capture(move) and board.peek().to_square == move.to_square
