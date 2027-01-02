"""Maia-3: what people of a given rating play. Never used to decide what is good.

The network sees the board from the side to move, as 64 squares x 8 past positions x 12 piece kinds, plus both ratings.
Paper: "Chessformer: A Unified Architecture for Chess Modeling" (ICLR 2026), weights by the CSSLab, Toronto.
"""

from __future__ import annotations

from pathlib import Path

import chess
import numpy as np
import onnxruntime as ort

HISTORY = 8
PROMOTION = {chess.QUEEN: 0, chess.ROOK: 1, chess.BISHOP: 2, chess.KNIGHT: 3}


def _tokens(board: chess.Board) -> np.ndarray:
    b = board if board.turn == chess.WHITE else board.mirror()
    t = np.zeros((64, 12), np.float32)
    for square, piece in b.piece_map().items():
        t[square, piece.piece_type - 1 + (0 if piece.color else 6)] = 1
    return t


def _history(board: chess.Board) -> np.ndarray:
    """The last eight positions, oldest first. A short game repeats its first position at the front."""
    b, slots = board.copy(), [_tokens(board)]
    while b.move_stack and len(slots) < HISTORY:
        b.pop()
        slots.append(_tokens(b))
    slots += [slots[-1]] * (HISTORY - len(slots))
    return np.concatenate(slots[::-1], axis=1)


def _index(board: chess.Board, move: chess.Move) -> int:
    a, b = move.from_square, move.to_square
    if board.turn == chess.BLACK:
        a, b = chess.square_mirror(a), chess.square_mirror(b)
    if move.promotion:
        return 4096 + 32 * chess.square_file(a) + 4 * chess.square_file(b) + PROMOTION[move.promotion]
    return 64 * a + b


def _softmax(z: np.ndarray) -> np.ndarray:
    e = np.exp(z - z.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)


class People:
    def __init__(self, model: Path | str, threads: int = 2):
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self.net = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])

    def by_rating(self, board: chess.Board, ratings: list[int], foe: int | None = None) -> tuple[list[chess.Move], np.ndarray]:
        """All legal moves, and for each rating (row) the share of players who choose each move (column)."""
        moves = list(board.legal_moves)
        own = np.array(ratings, np.int64)
        other = own if foe is None else np.full(len(ratings), foe, np.int64)
        tokens = np.repeat(_history(board)[None], len(ratings), 0)
        logits, _ = self.net.run(None, {"tokens": tokens, "self_elo": own, "oppo_elo": other})
        return moves, _softmax(logits[:, [_index(board, m) for m in moves]])

    def policy(self, board: chess.Board, rating: int, foe: int | None = None) -> dict[chess.Move, float]:
        """How likely a player of this rating is to choose each legal move. Sums to 1."""
        moves, p = self.by_rating(board, [rating], foe)
        return dict(zip(moves, p[0].tolist(), strict=True))
