"""Moves into words, and the moves, squares and pieces a student talks about."""

import chess
import pytest

from luft.board import words
from luft.board.model import Names

ROSA = Names(chess.WHITE, "Rosa", "she", "her", "her")
ITALIAN = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 1")


def say(fen: str, san: str, names: Names | None = None) -> str:
    board = chess.Board(fen)
    return words.say(board, board.parse_san(san), names)


@pytest.mark.parametrize(("fen", "san", "text"), [
    (chess.STARTING_FEN, "e4", "pawn to e4"),
    ("r1bqkbnr/pppp1ppp/2n5/3Np3/4P3/8/PPPP1PPP/R1BQKBNR w KQkq - 0 1", "Nxc7+", "knight takes c7, check"),
    (ITALIAN.fen(), "O-O", "castles kingside"),
    ("6k1/4Pppp/8/8/8/8/8/6K1 w - - 0 1", "e8=Q#", "pawn to e8, becoming a queen, mate"),
    ("4k3/8/8/8/8/5N2/8/1N2K3 w - - 0 1", "Nbd2", "the knight on b1 to d2"),
])
def test_say(fen, san, text):
    assert say(fen, san) == text


def test_say_names_the_owner():
    board = ITALIAN.copy()
    assert words.say(board, board.parse_san("Ng5"), ROSA) == "your knight to g5"
    board.push_san("Ng5")
    assert words.say(board, board.parse_san("Qxg5"), ROSA) == "Rosa's queen takes g5"
    assert words.piece_at(board, chess.G5, ROSA) == "your knight on g5"
    assert words.join(["a", "b", "c"]) == "a, b and c"


@pytest.mark.parametrize(("text", "uci"), [
    ("Nxe5", "f3e5"), ("knight takes e5", "f3e5"), ("night takes e five", "f3e5"), ("take the pawn with my knight", "f3e5"), ("bishop to b5", "c4b5"), ("bishop b 5", "c4b5"),
    ("I castle", "e1g1"), ("castling", "e1g1"), ("d2d4", "d2d4"), ("queen e 2", "d1e2"), ("push the h pawn to h4", "h2h4"),
])
def test_moves_the_student_names(text, uci):
    found = words.read_moves(text, ITALIAN)
    assert [m.uci() for m in found[0].own_moves] == [uci], found


def test_moves_of_the_other_side_and_impossible_moves():
    reply = words.read_moves("he takes my pawn with the knight", ITALIAN.copy())
    assert not reply or reply[0].whose == "foe"
    bishop = words.read_moves("bishop to e3", ITALIAN)[0]
    assert not bishop.own_moves and bishop.illegal


@pytest.mark.parametrize("text", ["At night I play too fast.", "I see what you mean, for once.", "Be careful.", "I want to sleep before I go."])
def test_ordinary_english_is_left_alone(text):
    assert words.normalise(text) == text
    assert not words.read_moves(text, ITALIAN)


def test_the_reason_is_seen_from_the_students_side():
    """After a mistake the opponent is to move. "Why not bishop takes g7" is still about the student's own bishop."""
    names = Names(chess.WHITE, "Tomasz", "he", "him", "his")
    before = chess.Board("r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    after = before.copy()
    after.push_uci("c3d5")
    (m,) = words.moves_in("why not bishop takes g7?", (after, before), names)
    assert m.illegal == "that would leave your king in check from Tomasz's queen on e7"
    queen = words.moves_in("why not queen takes d7?", (after, before), names)
    assert not any(m.illegal for m in queen) and all(chess.Move.from_uci("a4d7") in m.own_moves + m.foe_moves for m in queen)


def test_a_piece_that_is_not_there():
    from luft.board.words import invented

    b = chess.Board()
    assert invented("I looked at whether the knight on d4 was protected", [b], chess.WHITE)
    assert not invented("I looked at whether the knight on g1 was protected", [b], chess.WHITE)
    assert not invented("my bishop needs a better square", [b], chess.WHITE)


@pytest.mark.parametrize("text, move, open_", [
    ("maybe just push a pawn somewhere to get some space?", None, True), ("move the knight", None, True), ("knight to d2", "b1d2", False), ("queen to h5", "f3h5", False), ("maybe the pawn", None, False)])
def test_a_move_without_a_square_is_no_move(text, move, open_):
    b = chess.Board("r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9")
    named = words.moves_in(text, [b], words.Names(chess.WHITE, "Tomasz", "he", "him", "his"))
    assert (m := words.definite(named, b)) == (chess.Move.from_uci(move) if move else None), m
    assert words.open_ended(named, b) == open_
