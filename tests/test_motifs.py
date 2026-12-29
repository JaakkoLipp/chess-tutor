import chess
import pytest

from luft.board.model import MATE_GAIN, Line
from luft.board.motifs import exchange, find_idea, lined_up, pins, ranked_ideas

A5, B7, C3, C7, D5, D7, E5, E8, F2, F6, G8 = (chess.parse_square(s) for s in ["a5", "b7", "c3", "c7", "d5", "d7", "e5", "e8", "f2", "f6", "g8"])


def line(moves: str, cp: int | None = 500, mate: int | None = None) -> Line:
    return Line(tuple(map(chess.Move.from_uci, moves.split())), None if mate else cp, mate)


def idea(fen: str, moves: str, mate: int | None = None):
    return find_idea(chess.Board(fen), line(moves, mate=mate))


# ---------------------------------------------------------------- exchanges


@pytest.mark.parametrize(("fen", "square", "expected"), [
    ("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1", D5, 3),  # nobody protects the knight
    ("4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1", D5, 0),  # rook for knight is no bargain, so White does not start
    ("3rk3/8/8/3p4/8/8/3R4/3RK3 w - - 0 1", D5, 1),  # the second rook stands behind the first one
    ("4k3/8/4p3/3q4/8/8/8/3RK3 w - - 0 1", D5, 4),  # queen for rook
    ("4k3/8/2p5/3p4/4P3/8/8/4K3 w - - 0 1", D5, 0),  # pawn for pawn
    ("3qk3/8/8/3p4/8/8/8/3RK3 b - - 0 1", D5, 0),  # the king may not count as a protector it is not
])
def test_an_exchange_counts_like_a_person(fen, square, expected):
    assert exchange(chess.Board(fen), square, chess.WHITE) == expected


def test_a_pinned_piece_does_not_protect():
    # The pawn on e6 seems to cover d5, but the rook on e1 looks through it at the king.
    board = chess.Board("4k3/8/4p3/3n4/8/2N5/8/4R1K1 w - - 0 1")
    assert exchange(board, D5, chess.WHITE) == 3
    assert [(p.pinned, p.by, p.king) for p in pins(board, chess.BLACK)] == [(chess.E6, chess.E1, chess.E8)]


def test_the_king_only_takes_what_nobody_protects():
    assert exchange(chess.Board("8/8/8/8/8/5b2/6n1/5K2 w - - 0 1"), chess.G2, chess.WHITE) == 0
    assert exchange(chess.Board("8/8/8/8/8/8/6n1/5K2 w - - 0 1"), chess.G2, chess.WHITE) == 3


def test_a_capture_that_promotes_wins_the_new_queen_too():
    assert exchange(chess.Board("3r2k1/4P3/8/8/8/8/8/4K3 w - - 0 1"), chess.D8, chess.WHITE) == 5 + 8


# ---------------------------------------------------------------- one clean example of every idea


def test_loose():
    i = idea("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1", "d1d5 e8e7 d5a5")
    assert (i.id, i.ply, i.by, i.targets, i.gain) == ("loose", 0, D5, (D5,), 3)


def test_fork_names_king_and_rook():
    i = idea("r3k3/8/8/1N6/8/8/8/4K3 w q - 0 1", "b5c7 e8d8 c7a8 d8c8")
    assert (i.id, i.ply, i.by, i.targets, i.gain) == ("fork", 0, C7, (E8, chess.A8), 5)


def test_fork_stays_a_fork_when_it_begins_with_a_pawn():
    assert idea("r3k3/2p5/8/1N6/8/8/8/4K3 w q - 0 1", "b5c7 e8d8 c7a8 d8c8").id == "fork"


def test_pin_wins_the_pinned_piece():
    i = idea("4k3/8/8/4q3/8/8/3P4/R4K2 w - - 0 1", "a1e1 e5e1 f1e1 e8d7")
    assert (i.id, i.by, i.targets, i.gain) == ("pin", chess.E1, (E5, E8), 4)


def test_pin_takes_the_protector_out_of_play():
    # The knight could be taken by the pawn, if the pawn were not pinned. That is the point, more than the fork.
    i = idea("8/4k3/4p3/8/5q2/2N5/8/4R1K1 w - - 0 1", "c3d5 e7d8 d5f4 d8d7")
    assert (i.id, i.by, i.targets) == ("pin", chess.E1, (chess.E6, chess.E7))


def test_skewer():
    i = idea("8/8/8/r4k2/8/8/8/6KR w - - 0 1", "h1h5 f5f6 h5a5 f6e6")
    assert (i.id, i.by, i.targets, i.gain) == ("skewer", chess.H5, (chess.F5, A5), 5)


def test_backrank_is_not_just_mate():
    i = idea("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "a1a8", mate=1)
    assert (i.id, i.targets, i.gain) == ("backrank", (G8,), MATE_GAIN)


def test_mate():
    assert idea("7k/8/5K2/6Q1/8/8/8/8 w - - 0 1", "g5g7", mate=1).id == "mate"


def test_a_loose_piece_is_loose_even_when_taking_it_is_mate():
    assert idea("1k1n4/ppp5/8/8/8/8/3Q4/2K5 w - - 0 1", "d2d8", mate=1).id == "loose"


def test_discovered():
    i = idea("4k3/8/q7/8/4B3/8/8/4R1K1 w - - 0 1", "e4d3 e8d7 d3a6 d7d6")
    assert (i.id, i.by, i.targets, i.gain) == ("discovered", chess.E1, (E8,), 9)


def test_trapped():
    i = idea("6k1/7p/8/8/8/8/P7/n1K5 w - - 0 1", "c1b1 h7h6 b1a1 h6h5")
    assert (i.id, i.targets, i.gain) == ("trapped", (chess.A1,), 3)


def test_defender_taken():
    i = idea("6k1/3r1ppp/5n2/6B1/8/8/8/3R2K1 w - - 0 1", "g5f6 g7f6 d1d7 g8g7")
    assert (i.id, i.targets) == ("defender", (F6, D7))


def test_promotion():
    assert idea("8/P7/8/8/8/8/k7/7K w - - 0 1", "a7a8q a2b3").id == "promotion"


def test_quiet():
    i = idea(chess.STARTING_FEN, "e2e4 e7e5 g1f3 b8c6 f1b5")
    assert (i.id, i.gain) == ("quiet", 0)


# ---------------------------------------------------------------- what a line is worth


def test_taking_back_is_not_winning():
    board = chess.Board("3qk3/8/8/8/8/8/8/3QK3 b - - 0 1")
    board.push_uci("d8d1")
    assert find_idea(board, line("e1d1 e8e7")).id == "quiet"


def test_a_sacrifice_that_is_taken_back_counts_at_the_end():
    # Rook takes, pawn takes, and only then the queen falls.
    ideas = ranked_ideas(chess.Board("6k1/3r1ppp/5n2/6B1/8/8/8/3R2K1 w - - 0 1"), line("g5f6 g7f6 d1d7 g8g7"))
    assert all(i.gain == 5 for i in ideas)


def test_an_empty_line_is_quiet():
    assert find_idea(chess.Board(), Line(())).id == "quiet"


def test_a_piece_that_stands_behind_another_one():
    """A habit names it, so it has to be there: two rooks on one file, a queen behind a bishop, and nothing behind a knight."""
    assert lined_up(chess.Board("4k3/8/3p4/8/8/8/3R4/3R2K1 w - - 0 1"), chess.D6, chess.WHITE)
    assert lined_up(chess.Board("4k3/8/8/3p4/2B5/1Q6/8/6K1 w - - 0 1"), chess.D5, chess.WHITE)
    assert not lined_up(chess.Board("4k3/8/8/3p4/2B5/8/8/3Q2K1 w - - 0 1"), chess.D5, chess.WHITE)
