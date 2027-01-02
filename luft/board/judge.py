"""Was this move a mistake, how bad, and why.

The engine gives numbers and lines, `motifs` gives them a meaning, this module puts both into one Verdict.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace

import chess

from luft.board import plans
from luft.board.model import MATE_GAIN, VALUE, Idea, Line, Names, Verdict
from luft.board.motifs import HORIZON, LONGEST_MATE, exchange, explanations, find_idea

# Win chance given away, in points of 0-100. The same lines Lichess draws.
LABELS = ((15.0, "blunder"), (10.0, "mistake"), (5.0, "inaccuracy"))
AS_GOOD = 2.0  # this close to the engine's first choice there is nothing to teach
DECIDED = 90.0  # won or lost either way: giving away a bit of that is never a mistake
ENOUGH = 6  # half moves a line needs before we try to explain it
A_PIECE = 3
SHORT_MATE = 2  # moves; overlooking this is a bigger story than losing a piece
CLOSE = 5.0  # a plain capture may be this much weaker than the engine's own plan and still tell the story better


def label(before: float, after: float) -> str:
    drop = before - after
    if drop <= AS_GOOD:
        return "best"
    name = next((name for line, name in LABELS if drop >= line), "good")
    decided = after >= DECIDED or before <= 100 - DECIDED
    return "inaccuracy" if decided and name in ("mistake", "blunder") else name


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


async def plain(analyst, board: chess.Board, line: Line, nodes: int | None = None) -> Line:
    """The same line told the way a person would play it.

    Engines like to pile up pressure where simply taking would do. If a line wins something only late, or never gets round
    to it, look for the first moment where a capture is about as good, and go on from there.
    """
    found = explanations(board, line)
    if line.mate is not None or (found and found[0].payoff <= 2):
        return line
    b = board.copy(stack=False)
    for ply in range(0, min(len(line.moves), 5), 2):
        gains = {m: exchange(b, m.to_square, b.turn, first=m.from_square) for m in b.legal_moves if b.piece_type_at(m.to_square)}
        take = max(gains, key=gains.get, default=None)
        if take and gains[take] >= 2 and take != line.moves[ply]:
            other = (await analyst.lines(b, 1, nodes, only=(take,)))[0]
            if other.win >= line.win - (CLOSE if ply else AS_GOOD):
                other = await follow(analyst, b, other, nodes)
                shorter = Line((*line.moves[:ply], *other.moves), other.cp, other.mate)
                if explanations(board, shorter):
                    return shorter
        for move in line.moves[ply : ply + 2]:
            b.push(move)
    return line


async def saved(analyst, board: chess.Board, line: Line, nodes: int | None = None) -> Line:
    """The same line, but the side that is hit does what anybody would do: it brings the attacked piece to safety.

    Counting far ahead, an engine sometimes lets a piece go without a word. Told like that, the first question would be "why
    don't I just move it?" So the line shows it, when what comes then can be explained as well. Nothing that is said gets
    better for them by that: the engine's own choice was the lesser evil.
    """
    found = explanations(board, line)
    ply = found[0].idea.ply if found else 0
    if line.mate is not None or not ply or ply % 2 or found[0].idea.id != "loose" or len(line.moves) <= ply:
        return line
    here = board.copy(stack=False)
    for move in line.moves[: ply - 1]:
        here.push(move)
    square, lets_go, left = line.moves[ply].to_square, line.moves[ply - 1], here.copy(stack=False)
    left.push(lets_go)
    if here.is_capture(lets_go) or here.gives_check(lets_go):
        return line  # they take or give check first, as anybody would
    if here.is_check() or here.color_at(square) != here.turn or left.piece_at(square) != here.piece_at(square) or VALUE[here.piece_type_at(square)] < A_PIECE:
        return line
    ways = tuple(m for m in here.legal_moves if _safe_after(here, m, square))
    if not ways:
        return line  # it was lost in any case
    best = await follow(analyst, here, (await analyst.lines(here, 1, nodes, only=ways))[0], nodes)
    told = Line((*line.moves[: ply - 1], *best.moves), None if best.cp is None else -best.cp, None if best.mate is None else -best.mate)
    then = explanations(board, told)
    return told if then and then[0].idea.gain >= 2 else line


def _safe_after(board: chess.Board, move: chess.Move, square: chess.Square) -> bool:
    """Does this move see to it that the piece on `square` is not simply taken?"""
    after = board.copy(stack=False)
    after.push(move)
    return exchange(after, move.to_square if move.from_square == square else square, after.turn) < 2


async def _play(analyst, board: chess.Board, move: chess.Move, nodes: int | None) -> tuple[Line, Line]:
    """The best answer to `move`, and the line that starts with `move`, scored for the side that plays it."""
    after = board.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return Line((), mate=0), Line((move,), mate=1)
    if after.is_game_over():
        return Line((), 0), Line((move,), 0)
    reply = await analyst.best(after, nodes)
    cp, mate = reply.cp, reply.mate
    if mate is not None:
        mate = 1 - mate if mate <= 0 else -mate  # one more move for the side that is mating
    return reply, Line((move, *reply.moves), None if cp is None else -cp, mate)


async def judge(analyst, board: chess.Board, move: chess.Move, nodes: int | None = None) -> Verdict:
    """How good was `move` in `board`, and what is the idea behind the damage."""
    if move not in board.legal_moves:
        raise ValueError(f"{move} is not a legal move in {board.fen()}")
    lines, (reply, played) = await asyncio.gather(analyst.lines(board, 3, nodes), _play(analyst, board, move, nodes))
    best = list(lines)
    if best[0].moves[0] == move:
        # The engine's own choice. Looked at one move deeper it may be worth a little less, and that is not the student's fault.
        before, name = played.win, "best"
    else:
        before = max(best[0].win, played.win)
        name = label(before, played.win)
        if name not in ("best", "good"):
            # Before we call it a mistake, the better move gets the same close look as the one that was played.
            best[0] = (await _play(analyst, board, best[0].moves[0], nodes))[1]
            before = max(best[0].win, played.win)
            name = label(before, played.win)

    after = board.copy()
    after.push(move)
    kind, standing = "allowed", None
    if name in ("best", "good"):
        idea = find_idea(after, reply)
    else:
        reply = await saved(analyst, after, await plain(analyst, after, await follow(analyst, after, reply, nodes), nodes), nodes)
        best[0] = await follow(analyst, board, best[0], nodes)
        idea = find_idea(after, reply)
        mate = best[0].mate
        overlooked_mate = mate is not None and 0 < mate <= SHORT_MATE and idea.gain < MATE_GAIN
        far = idea.ply >= 2 and idea.gain < A_PIECE and played.win >= 50  # a pawn falls some moves later, and they stand better all the same: that is not what was wrong
        if reply.moves and (idea.gain < A_PIECE or overlooked_mate):
            # Nobody punishes this with much, or there was a mate to give. Then the point may be what the student could have had.
            here = board.copy(stack=False)
            own = await plain(analyst, here, best[0], nodes)
            chance = find_idea(here, own)
            # What the move did win is not something they walked past.
            if chance.ply < HORIZON and chance.gain - _took(board, move, reply) > (0 if far else idea.gain + (idea.ply == 0 and idea.gain >= 2)):  # what falls at once comes before a slightly bigger chance
                idea, kind, best[0] = chance, "missed", own
            elif far:
                idea = Idea("quiet", 0, idea.by)
        if kind == "allowed" and idea.gain >= 1:
            threat = await standing_threat(analyst, board, nodes)
            if threat and _same_blow(after, reply, idea, *threat):
                standing = threat[1]
    v = Verdict(board, move, before, played.win, name, tuple(best), reply, idea, kind, standing)
    if idea.id == "quiet" and name not in ("best", "good") and (why := plans.reason(v, Names(board.turn))):
        # Nothing falls. Then it is about what the opponent gets done, or about what the student could have done instead.
        v = replace(v, plain=why.id, kind="allowed" if why.here else "missed")
    return v


def _took(board: chess.Board, move: chess.Move, reply: Line) -> int:
    """What the move has won, when the answer is not to take back."""
    prey = VALUE.get(board.piece_type_at(move.to_square), 0)
    return max(0, prey - VALUE[board.piece_type_at(move.from_square)]) if prey and reply.moves[0].to_square == move.to_square else prey


def _same_blow(after: chess.Board, reply: Line, idea: Idea, threat: Line, before: Idea) -> bool:
    """Is what the opponent does now what they were already threatening?"""
    if threat.moves[0] == reply.moves[0]:
        return True
    hurt = {s for s in idea.targets if after.color_at(s) != after.turn and after.piece_type_at(s) != chess.KING}
    return before.id == idea.id and bool(hurt & set(before.targets))


async def standing_threat(analyst, board: chess.Board, nodes: int | None = None) -> tuple[Line, Idea] | None:
    """What the other side would do if the side to move passed. None when nothing is threatened, or in check."""
    if board.is_check():
        return None
    passed = board.copy(stack=False)
    passed.push(chess.Move.null())
    if passed.is_game_over():
        return None
    passed = chess.Board(passed.fen())  # without the pass in its history
    line = await follow(analyst, passed, await analyst.best(passed, nodes), nodes)
    idea = find_idea(passed, line)
    return (line, idea) if idea.gain >= 1 else None
