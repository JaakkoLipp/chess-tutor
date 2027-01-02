import chess
import pytest

from luft.board.overlay import Shape, threats, weak_squares

QUIET = {
    "start": "",
    "Italian": "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6",
    "Spanish": "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O",
    "Queen's Gambit": "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4",
    "London": "d4 d5 Bf4 Nf6 e3 e6 Nf3 Bd6 Bg3 O-O Bd3 c5 c3 Nc6 Nbd2",
    "Caro-Kann": "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7",
}


def play(sans: str) -> chess.Board:
    board = chess.Board()
    for san in sans.split():
        board.push_san(san)
    return board


def named(shapes: list[Shape]) -> list[str]:
    return [chess.square_name(s.a) + chess.square_name(s.b) for s in shapes]


@pytest.mark.parametrize("sans", QUIET.values(), ids=QUIET.keys())
def test_an_ordinary_position_stays_empty(sans):
    board = play(sans)
    for you in chess.COLORS:
        assert threats(board, you) == []
        assert weak_squares(board, you) == []


def test_only_real_losses_are_shown_and_the_biggest_comes_first():
    # The knight on c5 is attacked by a knight and protected by a pawn: nothing to win there.
    board = chess.Board("4k3/8/4n3/2N5/1P6/8/8/4K3 b - - 0 1")
    assert threats(board, chess.WHITE) == []
    # A pawn attacks it instead. Now protection does not help.
    board.set_piece_at(chess.B6, chess.Piece(chess.PAWN, chess.BLACK))
    assert named(threats(board, chess.WHITE)) == ["b6c5"]
    board = chess.Board("4k3/8/8/2q5/8/1p4N1/B7/2R1K3 w - - 0 1")
    assert named(threats(board, chess.WHITE)) == ["c5c1", "b3a2"]


def test_a_pinned_attacker_is_no_threat():
    free = chess.Board("4k3/8/8/4n3/8/3B4/8/4K3 w - - 0 1")
    assert named(threats(free, chess.WHITE)) == ["e5d3"]
    pinned = chess.Board("4k3/8/8/4n3/8/3B4/4R3/4K3 w - - 0 1")
    assert threats(pinned, chess.WHITE) == []


def test_a_mark_in_the_words_of_the_browser():
    assert Shape(chess.C5, chess.C1).mark() == {"do": "arrow", "from": "c5", "to": "c1", "tone": "danger"}


def test_a_hole_is_a_square_no_pawn_can_guard_again():
    # The g pawn is gone. The bishop can settle on h3; f3 is just as empty, but the queen on d1 guards it.
    board = chess.Board("r1b2rk1/ppp2ppp/2n2q2/3p4/8/2P5/PP3P1P/RNBQ1RK1 w - - 0 1")
    assert weak_squares(board, chess.WHITE) == [chess.H3]
    board.set_piece_at(chess.G2, chess.Piece(chess.PAWN, chess.WHITE))
    assert weak_squares(board, chess.WHITE) == []


def test_both_sides_are_treated_alike():
    board = chess.Board("r1b2rk1/ppp2ppp/2n2q2/3p4/8/2P5/PP3P1P/RNBQ1RK1 w - - 0 1")
    turned = board.mirror()
    assert {chess.square_mirror(s) for s in weak_squares(board, chess.WHITE)} == set(weak_squares(turned, chess.BLACK))
    assert {(chess.square_mirror(s.a), chess.square_mirror(s.b)) for s in threats(board, chess.BLACK)} == {(s.a, s.b) for s in threats(turned, chess.WHITE)}
