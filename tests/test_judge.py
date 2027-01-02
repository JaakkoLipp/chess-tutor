"""Was it a mistake, and what is the story behind it? Measured on recorded engine lines, plus a few positions live."""

from collections import Counter

import chess
import pytest
import replay

from luft.board.judge import follow, judge, label, plain, saved, standing_threat
from luft.board.model import MATE_GAIN, Line
from luft.engine.stockfish import Analyst

FIVE = {"fork": "fork", "pin": "pin", "skewer": "skewer", "loose": "hangingPiece", "backrank": "backRankMate"}
NODES = 60_000


def after(*sans: str) -> chess.Board:
    board = chess.Board()
    for san in sans:
        board.push_san(san)
    return board


def line(text: str, cp: int | None = 0, mate: int | None = None) -> Line:
    return Line(tuple(map(chess.Move.from_uci, text.split())), cp, mate)


class Script:
    """An engine that says what it was told to say."""

    def __init__(self, *answers: Line) -> None:
        self.answers = list(answers)

    async def lines(self, board, n=3, nodes=None, only=()):
        return (self.answers.pop(0),)

    async def best(self, board, nodes=None):
        return self.answers.pop(0) if self.answers else None


def test_labels_follow_the_lichess_lines():
    got = [label(60, 60 - drop) for drop in (-3, 2, 4.9, 5, 9.9, 10, 14.9, 15, 50)]
    assert got == ["best", "best", "good", "inaccuracy", "inaccuracy", "mistake", "mistake", "blunder", "blunder"]


def test_nothing_is_a_blunder_when_the_game_is_decided_anyway():
    assert label(100, 91) == "inaccuracy"
    assert label(9, 0) == "inaccuracy"
    assert label(100, 80) == "blunder"


async def test_a_line_that_stops_too_early_is_continued():
    board = chess.Board()
    got = await follow(Script(line("e7e5 g1f3"), line("b8c6 f1b5 a7a6")), board, line("e2e4", 30))
    assert [m.uci() for m in got.moves] == "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6".split()  # noqa: SIM905
    assert got.cp == 30


async def test_taking_a_free_piece_comes_before_a_clever_detour():
    board = chess.Board("4k3/8/8/3n4/8/8/8/3QK3 w - - 0 1")
    detour = line("e1e2 e8e7 e2e3 e7e6 e3e4 e6d6 d1d5", 600)
    got = await plain(Script(line("d1d5 e8e7 d5e5 e7d7 e5f6 d7c7", 590)), board, detour)
    assert got.moves[0].uci() == "d1d5"
    worse = line("d1d5 e8e7 d5e5 e7d7 e5f6 d7c7", 0)
    assert await plain(Script(worse, worse, worse), board, detour) == detour  # not if it is worth much less


async def test_an_attacked_piece_is_brought_to_safety():
    """An engine may let the knight on d4 go for an attack of its own. Told like that, everybody asks: why don't I just move it?"""
    b = chess.Board("r2qk1r1/ppp2p2/3pbn2/4p1B1/3nPP2/3P4/PPP5/R2QKBR1 w Qq - 1 15")
    lets_go = Line(tuple(map(chess.Move.from_uci, "c2c3 c7c6 c3d4 d8b6 g1g2 f6h7".split())), 60)
    async with Analyst(slots=1, nodes=NODES) as a:
        told = await saved(a, b, lets_go)
        assert told.moves[0] == lets_go.moves[0] and told.moves[1].from_square == chess.D4 and len(told.moves) > 4
        takes_back = Line(tuple(map(chess.Move.from_uci, "g5f6 d8f6 g1g8 e8e7 g8a8".split())), 60)
        assert await saved(a, b, takes_back) == takes_back  # to take back is what anybody would do


async def test_an_illegal_move_is_an_error():
    with pytest.raises(ValueError, match="not a legal move"):
        await judge(Script(), chess.Board(), chess.Move.from_uci("e2e5"))


async def test_positions_everybody_knows():
    async with Analyst(slots=1) as a:
        # Black forgets about f7. The threat was there before.
        board = after("e4", "e5", "Bc4", "Nc6", "Qh5")
        v = await judge(a, board, board.parse_san("Nf6"), NODES)
        assert (v.label, v.kind, v.win_after, v.idea.gain) == ("blunder", "allowed", 0, MATE_GAIN)
        assert v.standing and v.reply.moves[0].uci() == "h5f7"

        # White does not see it either: that is a chance missed, not a mistake that gets punished.
        board.push_san("Nf6")
        v = await judge(a, board, board.parse_san("Nf3"), NODES)
        assert (v.is_mistake, v.kind, v.idea.gain) == (True, "missed", MATE_GAIN)

        # Delivering it is the best move there is, and nothing comes after it.
        v = await judge(a, board, board.parse_san("Qxf7#"), NODES)
        assert (v.label, v.win_after, v.reply.moves) == ("best", 100, ())

        # A won game thrown away by stalemate.
        board = chess.Board("7k/8/5KQ1/8/8/8/8/8 w - - 0 1")
        v = await judge(a, board, board.parse_san("Kf7"), NODES)
        assert (v.label, v.win_after, v.kind, v.idea.id) == ("blunder", 50, "allowed", "quiet")

        # The queen goes where a pawn can take it.
        board = after("e4", "e5", "Nf3", "Nc6")
        v = await judge(a, board, board.parse_san("Nxe5"), NODES)
        assert (v.kind, v.idea.id, chess.square_name(v.idea.targets[0])) == ("allowed", "loose", "e5")

        # Ordinary moves are ordinary.
        for san in ("e4", "d4", "Nf3", "c4"):
            assert not (await judge(a, chess.Board(), chess.Board().parse_san(san), NODES)).is_mistake


async def test_what_would_happen_after_a_pass():
    async with Analyst(slots=1) as a:
        found, idea = await standing_threat(a, after("e4", "e5", "Bc4", "Nc6", "Qh5"), NODES)
        assert found.moves[0].uci() == "h5f7" and idea.gain == MATE_GAIN
        assert await standing_threat(a, chess.Board(), NODES) is None
        assert await standing_threat(a, after("e4", "e5", "d4", "Bb4+"), NODES) is None  # in check nobody can pass


@pytest.fixture(scope="module")
def judged():
    return list(zip(replay.verdicts(), (tags for *_, tags in replay.puzzles()), strict=True))


def test_mistakes_from_real_games_are_seen(judged):
    assert all(v.is_mistake for v, _ in judged if v.win_before > 25)


def test_the_idea_agrees_with_the_tags(judged):
    """The full measurement is bench/chess/tune.py. This keeps a change from breaking it unnoticed."""
    seen, right = Counter(), Counter()
    for v, tags in judged:
        if v.win_before > 25:
            for tag in tags & set(FIVE.values()):
                seen[tag] += 1
                right[tag] += FIVE.get(v.idea.id) in tags
    assert sum(right.values()) >= 0.93 * sum(seen.values())
    assert all(right[tag] >= 0.85 * seen[tag] for tag in seen), (seen, right)


def test_every_idea_points_at_real_pieces(judged):
    for v, _ in judged:
        start = v.board.copy(stack=False)
        if v.kind == "allowed":
            start.push(v.move)
        told = v.reply if v.kind == "allowed" else v.best[0]
        for move in told.moves[: v.idea.ply + 1]:
            assert move in start.legal_moves
            start.push(move)
        if v.idea.id in ("fork", "pin", "skewer", "trapped", "discovered"):
            assert start.color_at(v.idea.by) == (not start.turn)
            assert all(start.color_at(t) == start.turn for t in v.idea.targets)
