"""How an opponent chooses a move: like a person of their rating, with their own taste, and never absurdly.

1. Maia-3 says which moves people of this rating play here, and how often.
2. The person's style nudges the odds between those moves. It never brings in a move that nobody plays.
3. Stockfish throws out the senseless ones: a blunder stays possible only if many people of this rating really make it.
   So a weak opponent falls for things a weak player falls for, and does not drop the queen for no reason.
"""

from __future__ import annotations

import asyncio
import math
import random
from dataclasses import dataclass

import chess

from luft.board.model import VALUE, Idea
from luft.board.motifs import find_idea
from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.opponents.roster import Person

RARE = 0.03  # moves fewer people than this play are left out, unless hardly any are left
NODES = 60_000
CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)


# What each visitor is after: the ideas that count as their speciality.
TACTICS = {"loose", "fork", "pin", "skewer", "backrank", "mate", "discovered", "trapped", "defender"}
SPECIALITY = {"backrank": {"backrank"}, "loose": {"loose", "trapped"}, "fork": {"fork"}, "pin": {"pin"}, "skewer": {"skewer"}, "threats": TACTICS, "calculation": {"defender", "discovered", "loose"}, "patience": TACTICS, "endgame": {"promotion"}}


@dataclass(frozen=True)
class Choice:
    move: chess.Move
    ms: int  # how long the person seems to think
    share: float  # how many people of this rating play it, 0-1
    trap: Idea | None = None  # visitors: what they are now hoping for


async def hope(board: chess.Board, person: Person, analyst: Analyst) -> Idea | None:
    """What would this visitor do next if the student did nothing about it? Only their speciality counts."""
    if not person.visitor or board.is_check() or board.is_game_over():
        return None
    b = board.copy(stack=False)
    b.push(chess.Move.null())
    idea = find_idea(b, (await analyst.lines(b, 1, 15_000))[0])
    return idea if idea.id in SPECIALITY[person.attacks] and idea.gain >= 1 else None


def _attacked_value(board: chess.Board, square: chess.Square, by: chess.Color) -> float:
    """What the piece on `square` attacks, in pawns, counting only things worth more than it or without protection."""
    me = VALUE[board.piece_type_at(square)]
    total = 0.0
    for target in board.attacks(square) & board.occupied_co[not by]:
        kind = board.piece_type_at(target)
        if kind == chess.KING or VALUE[kind] > me or not board.is_attacked_by(not by, target):
            total += 4 if kind == chess.KING else VALUE[kind]
    return min(total, 9) / 3


def features(board: chess.Board, move: chess.Move) -> dict[str, float]:
    """What kind of move is this? Each feature is around 0 to 1, now and then more."""
    me, piece = board.turn, board.piece_type_at(move.from_square)
    captured = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
    after = board.copy(stack=False)
    after.push(move)
    foe_king = after.king(not me)
    f: dict[str, float] = {}
    ply = board.ply()
    if captured:
        f["capture"] = 1.0
        f["greed"] = VALUE[captured] / 5 + (0.4 if captured == chess.PAWN and piece == chess.QUEEN else 0)
        if piece != chess.PAWN and VALUE[captured] == VALUE[piece]:
            f["trade"] = 1.0
        if captured in (chess.KNIGHT, chess.BISHOP) and piece in (chess.KNIGHT, chess.BISHOP):
            f["trade_minor"] = 1.0
    if after.is_check():
        f["check"] = 1.0
    if piece == chess.QUEEN and ply < 16:
        f["queen_early"] = 1.0 if move.from_square in (chess.D1, chess.D8) else 0.5
    if board.is_castling(move):
        f["castle"] = 1.0
    if piece == chess.KING and not board.is_castling(move) and chess.popcount(board.occupied) < 14:
        f["king_walk"] = 1.0 if chess.square_distance(move.to_square, chess.E4) < chess.square_distance(move.from_square, chess.E4) else -0.3
    if piece not in (chess.PAWN, chess.KING) and foe_king is not None:
        f["king_hunt"] = (chess.square_distance(move.from_square, foe_king) - chess.square_distance(move.to_square, foe_king)) / 3
    if not captured and not after.is_check():
        threat = _attacked_value(after, move.to_square, me) if piece != chess.KING else 0
        f["threat"] = min(1.5, threat)
        f["quiet"] = 1.0 if threat == 0 else 0.0
        if threat:
            f["attack_loose"] = 1.0
    if piece == chess.KNIGHT:
        f["knight"] = 0.6
        rank = chess.square_rank(move.to_square) if me else 7 - chess.square_rank(move.to_square)
        if rank >= 3 and after.attackers(me, move.to_square) & after.pieces(chess.PAWN, me):
            f["outpost"] = 1.0
    if piece == chess.BISHOP:
        f["bishop"] = 0.6
    if piece in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        f["line_piece"] = 0.4
    if piece == chess.PAWN:
        rank = chess.square_rank(move.to_square) if me else 7 - chess.square_rank(move.to_square)
        f["space"] = 0.3 * max(0, rank - 2)
        if not any(after.pieces(chess.PAWN, not me) & chess.BB_FILES[file] for file in range(max(0, chess.square_file(move.to_square) - 1), min(7, chess.square_file(move.to_square) + 1) + 1)):
            f["passed_pawn"] = 1.0
        if move.to_square in CENTRE and ply < 12 and after.is_attacked_by(not me, move.to_square):
            f["gambit"] = 1.0
    if piece in (chess.ROOK, chess.QUEEN) and not after.pieces(chess.PAWN, me) & chess.BB_FILES[chess.square_file(move.to_square)]:
        f["heavy_file"] = 1.0
    if not after.is_check():
        mine = after.copy(stack=False)
        f["restrict"] = max(0.0, (30 - mine.legal_moves.count()) / 30)
    return f


def _book(person: Person, board: chess.Board) -> set[chess.Move]:
    """The next move of the openings this person likes, if the game still follows one of them."""
    out = set()
    played = board.move_stack
    for line in person.openings:
        b = chess.Board()
        for i, san in enumerate(line.split()):
            try:
                move = b.parse_san(san)
            except ValueError:
                break
            if i == len(played):
                out.add(move)
                break
            if played[i] != move:
                break
            b.push(move)
    return {m for m in out if m in board.legal_moves}


async def choose(person: Person, rating: int, board: chess.Board, people: People, analyst: Analyst, rng: random.Random, student: int = 800, slower: float = 1.0) -> Choice:
    odds = await asyncio.to_thread(people.policy, board, rating, student)
    likely = {m: p for m, p in odds.items() if p >= RARE}
    if len(likely) < 2:
        likely = dict(sorted(odds.items(), key=lambda x: -x[1])[:3])
    if len(odds) == 1:
        return Choice(next(iter(odds)), int(700 * person.pace * slower), 1.0)

    weights = {}
    for m, p in likely.items():
        taste = sum(person.style.get(k, 0.0) * v for k, v in features(board, m).items()) if person.style else 0.0
        weights[m] = p * math.exp(max(-1.6, min(1.6, taste)))
    for m in _book(person, board):
        weights[m] = max(weights.get(m, 0), 0.02) * 12

    # Is any of this absurd? Compare with the best of them, from the engine's point of view.
    lines = await analyst.lines(board, len(weights), NODES, only=tuple(weights))
    win = {line.moves[0]: line.win for line in lines}
    best = max(win.values())
    for m in list(weights):
        lost, share = best - win.get(m, best), odds[m]
        if lost > 12 and share < 0.10 or lost > 25 and share < 0.18 or lost > 45 and share < 0.30:
            del weights[m]
        elif lost > 12:
            weights[m] *= 0.75  # a good day more often than a bad one
    if not weights:
        weights = {max(win, key=win.get): 1.0}
    traps: dict[chess.Move, Idea | None] = {}
    if person.visitor:
        traps = await _speciality(person, board, weights, lines, analyst)
    moves = list(weights)
    move = rng.choices(moves, [weights[m] for m in moves])[0]
    return Choice(move, _ms(person, board, move, odds, rng, slower), odds[move], traps.get(move))


async def _speciality(person: Person, board: chess.Board, weights: dict[chess.Move, float], lines: list, analyst: Analyst) -> dict[chess.Move, Idea | None]:
    """Visitors play like people of the student's level, except in the one thing they are very good at: they see it when it is
    there, and they steer towards it when it is not."""
    best = lines[0]
    now = find_idea(board, best)
    if now.id in SPECIALITY[person.attacks] and now.gain >= 1 and best.moves[0] in weights:
        weights[best.moves[0]] *= 12
    traps = {}
    for m in weights:
        after = board.copy(stack=False)
        after.push(m)
        traps[m] = await hope(after, person, analyst)
        if traps[m]:
            weights[m] *= math.exp(min(1.8, 0.8 * person.style.get("motif", 1.5)))
    return traps


def _ms(person: Person, board: chess.Board, move: chess.Move, odds: dict[chess.Move, float], rng: random.Random, slower: float) -> int:
    """People answer a capture quickly and think when several moves look good."""
    doubt = -sum(p * math.log(p) for p in odds.values() if p > 0)  # 0 = obvious, about 3 = anything goes
    base = 500 + 900 * doubt
    if board.ply() < 8:
        base *= 0.5
    if board.move_stack and board.is_capture(move) and board.peek().to_square == move.to_square:
        base *= 0.45
    return int(min(7000, max(500, base * rng.lognormvariate(0, 0.35) * person.pace)) * slower)
