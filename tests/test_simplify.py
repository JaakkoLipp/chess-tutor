"""Fewer pieces, same idea. Everything is checked with python-chess and a real engine."""

import time

import chess
import pytest
import replay

from luft.board.judge import follow
from luft.board.model import IDEAS, MATE_GAIN
from luft.board.motifs import find_idea
from luft.board.simplify import CLEARLY, MOST, library, simplify
from luft.engine.stockfish import Analyst

TACTICS = [idea for idea in IDEAS if idea != "quiet"]


async def is_clear(analyst: Analyst, board: chess.Board, move: chess.Move, mates: bool) -> bool:
    """The engine's own opinion, with a normal search: this move, and nothing else comes close."""
    lines = await analyst.lines(board, 2)
    if lines[0].moves[0] != move:
        return False
    if len(lines) == 1:
        return True
    if mates:
        return (lines[0].mate or 0) > 0 and not (lines[1].mate or 0) > 0
    return lines[0].win - lines[1].win >= CLEARLY


async def test_a_position_from_a_game_gets_small_and_keeps_its_idea():
    done = tried = 0
    async with Analyst(slots=1) as analyst:
        for v in replay.verdicts()[::12]:
            if v.kind != "allowed" or v.idea.id == "quiet":
                continue
            tried += 1
            board = v.board.copy()
            board.push(v.move)
            t = time.monotonic()
            simple = await simplify(analyst, board, v.reply, v.idea)
            assert time.monotonic() - t < 4  # it aims at two seconds; a busy machine gets some slack
            if simple is None:
                continue
            done += 1
            small = chess.Board(simple.fen)
            assert small.is_valid() and small.turn == board.turn == simple.turn
            assert chess.popcount(small.occupied) <= MOST
            # Only pieces taken away, nothing moved and nothing added.
            assert all(small.piece_at(s) == board.piece_at(s) for s in chess.SquareSet(small.occupied))
            assert set(simple.removed) == set(chess.SquareSet(board.occupied & ~small.occupied))
            assert simple.line.moves[0] == v.reply.moves[0]
            assert (simple.idea.id, set(simple.idea.targets)) == (v.idea.id, set(v.idea.targets))
            assert await is_clear(analyst, small, simple.line.moves[0], v.idea.gain >= MATE_GAIN)
    assert tried >= 20 and done >= 0.7 * tried


async def test_without_an_idea_there_is_nothing_to_simplify():
    async with Analyst(slots=1) as analyst:
        board = chess.Board()
        line = await analyst.best(board, 20_000)
        assert await simplify(analyst, board, line, find_idea(board, line)) is None


@pytest.mark.parametrize("idea", TACTICS)
async def test_the_library_is_sound(idea):
    async with Analyst(slots=1) as analyst:
        seen = set()
        for turn in chess.COLORS:
            for n in range(3):
                simple = library(idea, turn, n)
                board = chess.Board(simple.fen)
                seen.add(simple.fen)
                assert board.is_valid() and board.turn == turn == simple.turn
                assert chess.popcount(board.occupied) <= MOST
                assert simple.idea.id == idea == find_idea(board, simple.line).id
                if turn == chess.WHITE:  # the other colour is the same position in the mirror
                    line = await follow(analyst, board, (await analyst.lines(board, 1))[0])
                    assert find_idea(board, line).id == idea
                    assert await is_clear(analyst, board, simple.line.moves[0], simple.idea.gain >= MATE_GAIN)
        assert len(seen) == 6
