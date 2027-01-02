"""Which idea makes a line work: a fork, a pin, a piece nobody protects, ...

A line starts with the side that profits from it, here called the attacker; the other side is the defender. First we find
out what the line wins and with which move. Then every kind of idea gets the chance to explain that, and the explanations
are put in the order a coach would give them: the one behind most of the damage first, and rather early than late.
Pure functions over python-chess, no engine.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

import chess

from luft.board.model import MATE_GAIN, VALUE, Idea, Line

CHEAPEST_FIRST = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)
HORIZON = 7  # half moves; what an engine line does later has little to do with why its first move was strong
LONGEST_MATE = 5  # moves; a longer mate is explained by what it wins on the way

# ---------------------------------------------------------------- counting


def material(board: chess.Board, colour: chess.Color) -> int:
    """How many pawns' worth `colour` is ahead."""
    def count(side: chess.Color) -> int:
        return sum(VALUE[kind] * chess.popcount(board.pieces_mask(kind, side)) for kind in CHEAPEST_FIRST[:-1])

    return count(colour) - count(not colour)


def takers(board: chess.Board, square: chess.Square, side: chess.Color, occupied: chess.Bitboard | None = None) -> Iterator[chess.Square]:
    """The pieces of `side` that may take on `square`, cheapest first: pinned ones only along their pin, the king only
    when nobody would take it back."""
    occupied = board.occupied if occupied is None else occupied
    attackers = board.attackers_mask(side, square, occupied) & occupied
    for kind in CHEAPEST_FIRST:
        for frm in chess.scan_forward(attackers & board.pieces_mask(kind, side)):
            if kind == chess.KING:
                behind = occupied & ~chess.BB_SQUARES[frm]
                if board.attackers_mask(not side, square, behind) & behind & ~chess.BB_SQUARES[square]:
                    continue
            elif not board.pin_mask(side, frm) & chess.BB_SQUARES[square]:
                continue
            yield frm


def lined_up(board: chess.Board, square: chess.Square, side: chess.Color) -> bool:
    """Does another piece of theirs stand behind one that attacks this square, on the same line?"""
    now = board.attackers_mask(side, square)
    return any(board.attackers_mask(side, square, board.occupied & ~chess.BB_SQUARES[a]) & ~now for a in chess.scan_forward(now))


def exchange(board: chess.Board, square: chess.Square, by: chess.Color, first: chess.Square | None = None) -> int:
    """What `by` wins by starting to take on `square` when both sides may stop at any time (static exchange evaluation).

    With `first` the piece on that square has to start, even if it is pinned, and the answer can be negative.
    Checks elsewhere on the board are ignored, so it can be asked for either side in any position.
    """
    victim = board.piece_type_at(square)
    if victim is None:
        return 0
    occupied, side, last_rank = board.occupied, by, chess.BB_BACKRANKS & chess.BB_SQUARES[square]
    standing, wins, taker = VALUE[victim], [], first
    while taker is not None or (taker := next(takers(board, square, side, occupied), None)) is not None:
        kind = board.piece_type_at(taker)
        crowned = kind == chess.PAWN and last_rank
        wins.append(standing + (VALUE[chess.QUEEN] - 1 if crowned else 0))
        standing = VALUE[chess.QUEEN if crowned else kind]
        occupied &= ~chess.BB_SQUARES[taker]
        side, taker = not side, None
    total = 0
    for i in range(len(wins) - 1, -1, -1):
        total = wins[i] - total
        if i or first is None:
            total = max(0, total)
    return total


def best_capture(board: chess.Board, side: chess.Color) -> int:
    """The most `side` can win with one exchange."""
    return max((exchange(board, s, side) for s in chess.scan_forward(board.occupied_co[not side] & ~board.kings)), default=0)


@dataclass(frozen=True)
class Pin:
    pinned: chess.Square
    by: chess.Square
    king: chess.Square


def pins(board: chess.Board, side: chess.Color) -> list[Pin]:
    """The pieces of `side` that may not leave a line because their king stands behind them."""
    king, out = board.king(side), []
    if king is None:
        return out
    for square in chess.scan_forward(board.occupied_co[side] & ~board.kings):
        line = board.pin_mask(side, square)
        if line == chess.BB_ALL:
            continue
        for by in chess.scan_forward(line & board.occupied_co[not side]):
            if chess.between(by, king) & board.occupied == chess.BB_SQUARES[square]:
                out.append(Pin(square, by, king))
    return out


# ---------------------------------------------------------------- a line, played out


class Walk:
    """Every position of a line, and what the attacker has won after each move.

    If the line starts by taking back on the square of the last move, what was taken there before counts too: getting a
    piece back is not winning one.
    """

    def __init__(self, board: chess.Board, line: Line):
        self.me, self.moves = board.turn, line.moves
        self.boards = [board.copy(stack=False)]
        for move in line.moves:
            after = self.boards[-1].copy(stack=False)
            after.push(move)
            self.boards.append(after)
        start = board
        if board.move_stack and line.moves and board.move_stack[-1].to_square == line.moves[0].to_square:
            start = board.copy(stack=1)
            start.pop()
        level = material(start, self.me)
        self.won = [material(b, self.me) - level for b in self.boards]

    @cached_property
    def mated(self) -> bool:
        return self.boards[-1].is_checkmate() and self.boards[-1].turn != self.me

    def kept(self, ply: int) -> int:
        """What the attacker is ahead after their move `ply`, once the next few answers have been given."""
        last = len(self.moves)
        after = [self.won[k] for k in (ply + 1, ply + 3, ply + 5) if k <= last]
        if last == ply + 1:
            after.append(self.won[last] - best_capture(self.boards[last], not self.me))
        elif last == ply + 2:
            after.append(self.won[last] + best_capture(self.boards[last], self.me))
        return min(after)

    def cashed(self, ply: int) -> int:
        """What the attacker is ahead when the exchange on the square of their move `ply` is over."""
        move, answer = self.moves[ply], self.moves[ply + 1] if ply + 1 < len(self.moves) else None
        if answer and answer.to_square == move.to_square:
            return self.won[ply] + exchange(self.boards[ply], move.to_square, self.me, first=move.from_square)
        return self.won[ply + 1]

    @cached_property
    def profit(self) -> dict[int, int]:
        """The attacker's moves after which they are safely further ahead than before, and by how much in total."""
        out: dict[int, int] = {}
        most = 0
        for ply in range(0, min(len(self.moves), HORIZON), 2):
            safe = min(self.kept(ply), self.cashed(ply))
            if safe > most:
                out[ply] = most = safe
        return out

    def ahead(self, ply: int) -> int:
        """What was safely won before move `ply`."""
        return max((won for p, won in self.profit.items() if p < ply), default=0)

    def soon(self, ply: int) -> int | None:
        """The move that brings the most right now: this one, or the attacker's next."""
        return max((p for p in self.profit if ply <= p <= ply + 2), key=self.profit.get, default=None)

    def falls(self, square: chess.Square, ply: int) -> int | None:
        """The move that takes the defender's piece standing on `square` after move `ply`, if that brings a profit."""
        for i in range(ply + 1, min(len(self.moves), HORIZON)):
            move = self.moves[i]
            if move.from_square == square:
                square = move.to_square
            elif move.to_square == square:
                return i if i in self.profit else None
        return None


# ---------------------------------------------------------------- the ideas


@dataclass(frozen=True)
class Found:
    """An idea, the move that cashes it in, what it is responsible for, and how much a coach would like the explanation."""

    idea: Idea
    payoff: int
    credit: int
    weight: float


def _found(w: Walk, weight: float, payoff: int, id_: str, ply: int, by: chess.Square, targets: tuple[chess.Square, ...], later: bool = False) -> Found:
    """`later`: the idea wins what falls after its move, not what the move itself takes."""
    gain = w.profit[payoff]
    return Found(Idea(id_, ply, by, targets, gain), payoff, gain - w.ahead(ply + 1 if later else ply), weight)


def fork_targets(board: chess.Board, square: chess.Square) -> tuple[chess.Square, ...]:
    """What the piece on `square` attacks that hurts, biggest first: the king, a bigger piece, or a piece without enough
    protection. Pawns do not count."""
    side, kind = board.color_at(square), board.piece_type_at(square)
    hits = board.attacks_mask(square) & board.occupied_co[not side] & board.pin_mask(side, square) & ~board.pawns
    out = [t for t in chess.scan_forward(hits)
           if VALUE[board.piece_type_at(t)] > VALUE[kind] or exchange(board, t, side, first=square) > 0]
    return tuple(sorted(out, key=lambda t: -VALUE[board.piece_type_at(t)]))


def _forks(w: Walk) -> Iterator[Found]:
    for ply in range(0, min(len(w.moves), HORIZON), 2):
        square, after = w.moves[ply].to_square, w.boards[ply + 1]
        if after.piece_type_at(square) == chess.KING or exchange(after, square, not w.me) > 0:
            continue
        targets = fork_targets(after, square)
        if len(targets) < 2:
            continue
        cashed = [i for t in targets if (i := w.falls(t, ply)) is not None]
        if ply + 2 in w.profit and (w.moves[ply + 2].from_square == square or w.moves[ply + 1].to_square == w.moves[ply + 2].to_square == square):
            cashed.append(ply + 2)  # nothing better than to give up something else
        if cashed:
            yield _found(w, 1.0, min(cashed), "fork", ply, square, targets, later=True)


def _skewers(w: Walk) -> Iterator[Found]:
    for ply in range(0, min(len(w.moves) - 2, HORIZON - 2), 2):
        after, step = w.boards[ply + 1], w.moves[ply + 1]
        front = step.from_square
        for by in after.attackers(w.me, front):
            if after.piece_type_at(by) not in SLIDERS:
                continue
            # What the slider sees on the same line as soon as the piece in front has left it.
            through = w.boards[ply + 2].attacks_mask(by) & ~after.attacks_mask(by) & after.occupied_co[not w.me] & chess.ray(by, front)
            for back in chess.scan_forward(through):
                if VALUE[after.piece_type_at(front)] > VALUE[after.piece_type_at(back)] and w.falls(back, ply + 1) == ply + 2:
                    yield _found(w, 1.2, ply + 2, "skewer", ply, by, (front, back), later=True)


def _held_back(board: chess.Board, square: chess.Square, side: chess.Color) -> list[Pin]:
    """Pinned pieces of `side` that would gladly take on `square`, but may not."""
    if exchange(board, square, side) > 0:
        return []
    return [p for p in pins(board, side) if p.by != square and board.attacks_mask(p.pinned) & chess.BB_SQUARES[square]
            and exchange(board, square, side, first=p.pinned) > 0]


def _pins(w: Walk) -> Iterator[Found]:
    foe = not w.me
    for ply in range(0, min(len(w.moves), HORIZON), 2):
        after = w.boards[ply + 1]
        payoff = w.soon(ply)
        held = _held_back(after, w.moves[ply].to_square, foe) if payoff is not None else []
        for pin in held:
            yield _found(w, 1.3, payoff, "pin", ply, pin.by, (pin.pinned, pin.king))
        old = pins(w.boards[ply], foe)
        for pin in pins(after, foe):
            if pin in old and not after.attacks_mask(w.moves[ply].to_square) & chess.BB_SQUARES[pin.pinned]:
                continue  # it was there before and this move does nothing about it
            # The pinned piece itself falls, or gives itself up for the piece that pins it. If it takes that one and only falls
            # later, the pin was not what hurt.
            if pin not in held and exchange(after, pin.pinned, w.me) > 0 and (falls := w.falls(pin.pinned, ply)) is not None and not _frees_itself(w, pin, ply, falls):
                yield _found(w, 1.1, falls, "pin", ply, pin.by, (pin.pinned, pin.king), later=True)


def _frees_itself(w: Walk, pin: Pin, ply: int, falls: int) -> bool:
    answer = w.moves[ply + 1]
    return answer.from_square == pin.pinned and answer.to_square == pin.by and falls > ply + 2


def _loose(w: Walk) -> Iterator[Found]:
    start, move = w.boards[0], w.moves[0]
    victim = start.piece_type_at(move.to_square)
    if victim is None or 0 not in w.profit or exchange(start, move.to_square, w.me, first=move.from_square) <= 0:
        return
    alone = not start.attackers_mask(not w.me, move.to_square)
    weight = 0.5 if victim == chess.PAWN else 1.2 if alone else 0.9
    yield _found(w, weight, 0, "loose", 0, move.to_square, (move.to_square,))


def _discovered(w: Walk) -> Iterator[Found]:
    for ply in range(0, min(len(w.moves), HORIZON), 2):
        move, before, after = w.moves[ply], w.boards[ply], w.boards[ply + 1]
        for by in chess.scan_forward(after.occupied_co[w.me] & (after.bishops | after.rooks | after.queens) & ~chess.BB_SQUARES[move.to_square]):
            fresh = after.attacks_mask(by) & ~before.attacks_mask(by) & after.occupied_co[not w.me] & ~after.pawns
            for t in chess.scan_forward(fresh):
                if not chess.between(by, t) & chess.BB_SQUARES[move.from_square]:
                    continue
                if after.piece_type_at(t) == chess.KING:
                    payoff = next((p for p in w.profit if p >= ply), None)
                elif exchange(after, t, w.me, first=by) > 0:
                    payoff = w.falls(t, ply)
                else:
                    continue
                if payoff is not None:
                    yield _found(w, 0.9, payoff, "discovered", ply, by, (t,), later=True)


def _is_trapped(board: chess.Board, square: chess.Square) -> bool:
    """Would the side to move lose this piece wherever it goes? It has to be attacked where it stands."""
    side = board.turn
    if exchange(board, square, not side) <= 0:
        return False
    worth = VALUE[board.piece_type_at(square)]
    for move in board.generate_legal_moves(chess.BB_SQUARES[square]):
        taken = VALUE[board.piece_type_at(move.to_square)] if board.piece_type_at(move.to_square) else 0
        after = board.copy(stack=False)
        after.push(move)
        if exchange(after, move.to_square, not side) - taken < min(worth, 2):
            return False
    return True


def _trapped(w: Walk) -> Iterator[Found]:
    for ply in range(0, min(len(w.moves), HORIZON), 2):
        after = w.boards[ply + 1]
        if after.is_check():
            continue  # then it is the check that keeps the piece from running
        for t in chess.scan_forward(after.occupied_co[not w.me] & ~after.pawns & ~after.kings):
            payoff = w.falls(t, ply)
            if payoff is not None and not after.is_pinned(not w.me, t) and _is_trapped(after, t):
                yield _found(w, 0.8, payoff, "trapped", ply, next(takers(after, t, w.me)), (t,), later=True)


def _defender(w: Walk) -> Iterator[Found]:
    foe = not w.me
    for payoff in w.profit:
        square = w.moves[payoff].to_square
        if payoff < 2 or not w.boards[payoff].piece_type_at(square):
            continue
        ply = payoff - 2
        before, after = w.boards[ply], w.boards[payoff]
        if before.color_at(square) != foe or exchange(before, square, w.me) > 0 or exchange(after, square, w.me) <= 0:
            continue
        for guard in before.attackers(foe, square):
            taken = w.moves[ply].to_square == guard
            pulled = w.moves[ply + 1].from_square == guard and w.moves[ply + 1].to_square != square
            if taken or pulled:
                yield _found(w, 0.8, payoff, "defender", ply, w.moves[ply].to_square, (guard, square), later=True)


def _promotion(w: Walk) -> Iterator[Found]:
    for ply in w.profit:
        if w.moves[ply].promotion:
            yield _found(w, 1.0, ply, "promotion", ply, w.moves[ply].to_square, (w.moves[ply].to_square,))


def _queening(w: Walk) -> Iterator[Found]:
    """A pawn that gets through in the end, however long it takes. For lines that seem to win nothing."""
    for ply in range(0, len(w.moves), 2):
        gain = w.kept(ply)
        if w.moves[ply].promotion and gain >= 3:
            square = w.moves[ply].to_square
            yield Found(Idea("promotion", ply, square, (square,), gain), ply, gain, 1.0)
            return


def _falling(w: Walk) -> Iterator[Found]:
    """Nothing special: in the course of the line a piece turns out to have too little protection. Or it is taken at once,
    and taking back would only make things worse."""
    for ply in w.profit:
        move = w.moves[ply]
        if w.boards[ply].piece_type_at(move.to_square) and (ply or exchange(w.boards[0], move.to_square, w.me, first=move.from_square) <= 0):
            yield _found(w, 0.3, ply, "loose", ply, move.to_square, (move.to_square,))


def _mates(w: Walk) -> Iterator[Found]:
    last = len(w.moves) - 1
    end, foe = w.boards[-1], not w.me
    king, by = end.king(foe), w.moves[last].to_square
    start, first = w.boards[0], w.moves[0]

    def found(weight: float, id_: str, ply: int, by: chess.Square, targets: tuple[chess.Square, ...]) -> Found:
        return Found(Idea(id_, ply, by, targets, MATE_GAIN), last, MATE_GAIN, weight)

    victim = start.piece_type_at(first.to_square)
    if victim and victim != chess.PAWN and not start.attackers_mask(foe, first.to_square):
        yield found(8, "loose", 0, first.to_square, (first.to_square,))
    edge, inward = (0, 1) if foe == chess.WHITE else (7, 6)
    checkers = [s for s in end.checkers() if chess.square_rank(s) == edge]
    ahead = chess.BB_KING_ATTACKS[king] & chess.BB_RANKS[inward]
    if chess.square_rank(king) == edge and checkers and not ahead & ~end.occupied_co[foe]:
        shut_in = not any(end.attackers_mask(w.me, s) for s in chess.scan_forward(ahead))
        yield found(9 if shut_in else 6, "backrank", last, checkers[0], (king,))
    for pin in pins(end, foe):
        if _would_help(end, pin):
            yield found(7, "pin", last, pin.by, (pin.pinned, pin.king))
    for ply in range(0, last, 2):
        for pin in _held_back(w.boards[ply + 1], w.moves[ply].to_square, foe):
            yield found(7, "pin", ply, pin.by, (pin.pinned, pin.king))
    yield found(5, "mate", last, by, (king,))


def _would_help(end: chess.Board, pin: Pin) -> bool:
    """Could the pinned piece end this mate if it were allowed to move?"""
    for move in end.generate_pseudo_legal_moves(chess.BB_SQUARES[pin.pinned]):
        after = end.copy(stack=False)
        after.push(move)
        if after.attackers_mask(after.turn, pin.king) == chess.BB_SQUARES[pin.by] and move.to_square != pin.by:
            return True
    return False


def explanations(board: chess.Board, line: Line) -> list[Found]:
    """Everything that explains why the line works, the best explanation first. Empty when it wins nothing."""
    if not line.moves:
        return []
    w = Walk(board, line)
    if w.mated and (len(w.moves) + 1) // 2 <= LONGEST_MATE:
        return sorted(_mates(w), key=lambda f: -f.weight)
    finders = (_loose, _skewers, _pins, _forks, _discovered, _trapped, _defender, _promotion, _falling)
    everything = [f for find in finders for f in find(w)]
    # A pawn that falls three moves later explains little, but it is better than nothing.
    found = [f for f in everything if f.idea.gain >= 2 or f.payoff <= 2] or list(_queening(w)) or [f for f in everything if f.payoff <= 4]
    return sorted(found, key=lambda f: -f.weight * min(f.credit, VALUE[chess.QUEEN]) * 0.75 ** (f.idea.ply // 2))


def payoff(board: chess.Board, line: Line, idea: Idea) -> int:
    """Index of the move that brings home what the idea wins."""
    return next((f.payoff for f in explanations(board, line) if f.idea == idea), min(idea.ply, len(line.moves) - 1))


def ranked_ideas(board: chess.Board, line: Line) -> list[Idea]:
    """The ideas behind a line, most explanatory first. A line that wins nothing is "quiet"."""
    seen: dict[str, Idea] = {}
    for f in explanations(board, line):
        seen.setdefault(f.idea.id, f.idea)
    return list(seen.values()) or [Idea("quiet", 0, line.moves[0].to_square if line.moves else None)]


def find_idea(board: chess.Board, line: Line) -> Idea:
    """What makes this line work for the side to move."""
    return ranked_ideas(board, line)[0]
