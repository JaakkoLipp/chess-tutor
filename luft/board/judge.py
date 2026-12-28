"""Was this move a mistake, how bad, and why.

The engine gives numbers and lines, `motifs` gives them a meaning, this module puts both into one Verdict.
"""

from __future__ import annotations

import asyncio

import chess

from luft.board.model import MATE_GAIN, Idea, Line, Verdict
from luft.board.motifs import LONGEST_MATE, find_idea

# Win chance given away, in points of 0-100. The same lines Lichess draws.
LABELS = ((15.0, "blunder"), (10.0, "mistake"), (5.0, "inaccuracy"))
AS_GOOD = 2.0  # this close to the engine's first choice there is nothing to teach
ENOUGH = 6  # half moves a line needs before we try to explain it


def label(drop: float) -> str:
    if drop <= AS_GOOD:
        return "best"
    return next((name for line, name in LABELS if drop >= line), "good")


async def follow(analyst, board: chess.Board, line: Line, nodes: int | None = None) -> Line:
    """The same line, long enough to explain.

    A search that is stopped in the middle of a thought can hand over a single move. Then we ask again from where it ends.
    """
    moves, end = list(line.moves), board.copy(stack=False)
    for move in moves:
        end.push(move)
    short_mate = line.mate is not None and abs(line.mate) <= LONGEST_MATE
    while not end.is_game_over() and (len(moves) < ENOUGH or (short_mate and len(moves) < 2 * abs(line.mate))):
        more = await analyst.best(end, nodes)
        if more is None or not more.moves:
            break
        for move in more.moves:
            moves.append(move)
            end.push(move)
    return Line(tuple(moves), line.cp, line.mate)


def _turned(line: Line) -> tuple[int | None, int | None]:
    """The same score from the other side."""
    return (None if line.cp is None else -line.cp), (None if line.mate is None else -line.mate)


async def _after(analyst, board: chess.Board, move: chess.Move, nodes: int | None) -> tuple[Line, Line]:
    """The best answer to `move`, and the line that starts with `move`, scored for the side that plays it."""
    after = board.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return Line((), None, 0), Line((move,), None, 1)
    if after.is_game_over():
        return Line((), 0), Line((move,), 0)
    reply = await analyst.best(after, nodes)
    cp, mate = _turned(reply)
    if mate is not None and mate > 0:
        mate += 1
    return reply, Line((move, *reply.moves), cp, mate)


async def judge(analyst, board: chess.Board, move: chess.Move, nodes: int | None = None) -> Verdict:
    """How good was `move` in `board`, and what is the idea behind the damage."""
    lines, (reply, played) = await asyncio.gather(analyst.lines(board, 3, nodes), _after(analyst, board, move, nodes))
    after = board.copy()
    after.push(move)
    others = [line for line in lines if line.moves[0] != move]
    best = list(lines)
    if lines[0].moves[0] == move:
        before = max([played.win] + [line.win for line in others])
        verdict = "best"
    else:
        before = max(lines[0].win, played.win)
        if label(before - played.win) not in ("best", "good"):
            # Before we call it a mistake, look at the better move just as closely as at the one that was played.
            _, better = await _after(analyst, board, lines[0].moves[0], nodes)
            best[0] = better
            before = max(better.win, played.win)
        verdict = label(before - played.win)
    idea, kind = find_idea(after, reply) if reply.moves else Idea("quiet"), "allowed"
    standing = None
    if verdict not in ("best", "good"):
        reply = await follow(analyst, after, reply, nodes)
        best[0] = await follow(analyst, board, best[0], nodes)
        idea = find_idea(after, reply) if reply.moves else Idea("quiet")
        walked_past = find_idea(board, best[0])
        if idea.gain < 1 <= walked_past.gain:
            idea, kind = walked_past, "missed"
    return Verdict(board, move, before, played.win, verdict, tuple(best), reply, idea, kind, standing)


async def standing_threat(analyst, board: chess.Board, nodes: int | None = None) -> tuple[Line, Idea] | None:
    """What the other side would do if the side to move passed. None when nothing is threatened, or in check."""
    if board.is_check():
        return None
    passed = board.copy(stack=False)
    passed.push(chess.Move.null())
    if passed.is_game_over():
        return None
    line = await analyst.best(passed, nodes)
    line = await follow(analyst, passed, line, nodes)
    idea = find_idea(passed, line)
    return (line, idea) if idea.gain >= 1 or idea.gain == MATE_GAIN else None
