"""Fewer pieces, same idea. Everything is checked with python-chess and a real engine."""

import re
import time

import chess
import pytest
import replay

from luft.board.judge import follow
from luft.board.model import IDEAS, MATE_GAIN, Line, Verdict
from luft.board.motifs import find_idea
from luft.board.simplify import CLEARLY, MOST, library, simplify
from luft.engine.stockfish import Analyst

TACTICS = [idea for idea in IDEAS if idea != "quiet"]


def is_clear(lines: tuple[Line, ...], move: chess.Move, mates: bool) -> bool:
    """The engine's own opinion: this move, and nothing else comes close."""
    if lines[0].moves[0] != move:
        return False
    if len(lines) == 1:
        return True
    if mates:
        return (lines[0].mate or 0) > 0 and not (lines[1].mate or 0) > 0
    return lines[0].win - lines[1].win >= CLEARLY


@pytest.fixture(scope="module")
def mistakes() -> list[Verdict]:
    return [v for v in replay.verdicts() if v.kind == "allowed" and v.idea.id != "quiet"]


async def reduced(analyst: Analyst, v: Verdict) -> bool:
    """Simplify the position after a mistake and check everything about the result. False when it could not be reduced."""
    board = v.board.copy()
    board.push(v.move)
    simple = await simplify(analyst, board, v.reply, v.idea)
    if simple is None:
        return False
    small = chess.Board(simple.fen)
    assert small.is_valid() and small.turn == board.turn == simple.turn
    assert chess.popcount(small.occupied) <= MOST
    # Pieces were only taken away. Nothing moved and nothing was added.
    assert all(small.piece_at(s) == board.piece_at(s) for s in chess.SquareSet(small.occupied))
    assert set(simple.removed) == set(chess.SquareSet(board.occupied & ~small.occupied))
    assert simple.line.moves[0] == v.reply.moves[0]
    assert (simple.idea.id, set(simple.idea.targets)) == (v.idea.id, set(v.idea.targets))
    assert is_clear(await analyst.lines(small, 2), simple.line.moves[0], v.idea.gain >= MATE_GAIN)
    assert str(len(simple.removed)) not in simple.caption and not re.search(r"\b[a-h][1-8]\b", simple.caption)
    return True


async def test_a_position_from_a_game_gets_small_and_keeps_its_idea(mistakes):
    async with Analyst(slots=1) as analyst:
        t = time.monotonic()
        done = [await reduced(analyst, v) for v in mistakes[:4]]
        assert sum(done) >= 3
        assert time.monotonic() - t < 4 * 4  # it aims at two seconds each; a busy machine gets some slack


@pytest.mark.slow
async def test_most_positions_can_be_reduced(mistakes):
    async with Analyst(slots=1) as analyst:
        done = [await reduced(analyst, v) for v in mistakes[5::8]]
    assert sum(done) >= 0.75 * len(done)


async def test_without_an_idea_there_is_nothing_to_simplify():
    async with Analyst(slots=1) as analyst:
        board = chess.Board()
        line = await analyst.best(board, 20_000)
        assert await simplify(analyst, board, line, find_idea(board, line)) is None


@pytest.mark.parametrize("idea", TACTICS)
async def test_the_library_is_sound(idea):
    fens = {library(idea, chess.WHITE, n).fen for n in range(12)}
    assert len(fens) >= 3
    async with Analyst(slots=1) as analyst:
        for n in range(len(fens)):
            simple = library(idea, chess.WHITE, n)
            board = chess.Board(simple.fen)
            assert board.is_valid() and board.turn == simple.turn == chess.WHITE
            assert chess.popcount(board.occupied) <= MOST and simple.removed == ()
            assert simple.idea.id == idea
            lines = await analyst.lines(board, 2)
            assert is_clear(lines, simple.line.moves[0], simple.idea.gain >= MATE_GAIN), simple.fen
            assert find_idea(board, await follow(analyst, board, lines[0])).id == idea, simple.fen


@pytest.mark.parametrize("idea", TACTICS)
def test_the_library_serves_both_colours(idea):
    white, black = library(idea, chess.WHITE, 1), library(idea, chess.BLACK, 1)
    board = chess.Board(black.fen)
    assert board.turn == black.turn == chess.BLACK and board.mirror().fen() == white.fen
    assert black.idea.id == idea and black.line.win == white.line.win
    for move in black.line.moves:
        assert move in board.legal_moves
        board.push(move)
