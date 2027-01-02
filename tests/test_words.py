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


UMAR = chess.Board("r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9")


@pytest.mark.parametrize(("text", "move"), [
    ("my queen on h5, that's check", "f3h5"),
    ("My queen on f3, I could just put her on h5 and that's check on his king.", "f3h5"),
    ("his king on f7", None),  # not his move
    ("the queen on h5", None),  # hers or mine? it may be a slip
    ("my queen on f3 looks at f6", None),
    ("before that my queen on h5 was fine", None),
    ("my knight on d2 could help", "b1d2"),
])
def test_a_piece_where_one_move_takes_it(text, move):
    found = words.arrival(text, UMAR, chess.WHITE)
    assert (found.uci() if found else None) == move


def test_my_own_rook_is_mine():
    [p] = words.read_pieces("it's my own rook", chess.Board("8/1pr4R/4k1p1/p3p1P1/B2b4/1K6/N7/8 b - - 0 36"), chess.WHITE)
    assert p.whose == "me" and p.squares == (chess.H7,)


def test_the_right_squares_and_the_wrong_name():
    """"Her knight on e5 takes my f3 pawn", and it is a knight that stands on f3. Which move they mean is clear all the same."""
    b = chess.Board("r1bq1rk1/ppp1bpp1/3p3p/4n2n/4P2Q/1B3N2/PPPP1PPP/RNB1K2R b KQ - 3 10")
    names = Names(chess.WHITE, "Rosa", "she", "her", "her")
    for text in ("her knight on e5 takes my f3 pawn", "her knight takes my pawn on f3 with check"):
        got = words.moves_in(text, [b], names)
        assert [m.uci() for x in got for m in x.own_moves] == ["e5f3"] and not any(x.illegal for x in got) and got[0].miscalled == chess.PAWN, text
    assert words.moves_in("her knight on g5 takes my f3 pawn", [b], names)[0].illegal


INES = chess.Board("r1bqk2r/1pp1nppp/1p1p1n2/1P6/4P1N1/2PP4/P4PPP/RN1QKB1R b KQkq - 1 10")


@pytest.mark.parametrize(("text", "move"), [
    ("Maybe she just grabs the pawn in the middle?", "f6e4"), ("she takes the middle pawn", "f6e4"), ("can she take the pawn in the centre", "f6e4"), ("she takes a pawn", None)])
def test_the_pawn_in_the_middle(text, move):
    you = words.Names(chess.WHITE, "Ines", "she", "her", "her")
    before = INES.copy(stack=False)
    before.turn = chess.WHITE
    assert words.definite(words.moves_in(text, [INES, before], you), INES, foe=True) == (chess.Move.from_uci(move) if move else None)


def test_a_capture_is_no_move():
    """"One of his captures" names none, also when only one of them is left on the other board."""
    b = chess.Board("r1bqkb1r/pp3ppp/2n5/3np3/2B5/5N2/PP3PPP/RNBQK2R w KQkq - 0 9")
    you = words.Names(chess.BLACK, "Tomasz", "he", "him", "his")
    assert not words.moves_in("If one of his captures is free, I'd guess it's the one from his queen", [b], you)
    assert not words.moves_in("which captures are there?", [b], you)
    assert {m.uci() for m in words.moves_in("the capture on d5 is good for him", [b], you)[0].own_moves} == {"c4d5", "d1d5"}


def test_only_what_is_true_of_every_capture_is_said():
    """"I take the dark-squared bishop." It cannot be done, and the other bishop can be taken: then there is no "you cannot take a bishop"."""
    b = chess.Board("4k3/8/4b3/8/5b2/3N4/8/4K3 w - - 0 1")
    you = words.Names(chess.WHITE, "Tomasz", "he", "him", "his")
    assert [m.illegal for m in words.moves_in("i take the light-squared bishop", [b], you)] in ([], [""])
    assert "f4" in {chess.square_name(m.to_square) for m in words.moves_in("i take the dark-squared bishop", [b], you)[0].own_moves}


def test_a_pawn_that_is_pushed_takes_nothing():
    b = chess.Board("rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2")
    you = words.Names(chess.WHITE, "Tomasz", "he", "him", "his")
    assert [m.uci() for m in words.moves_in("maybe push the pawn in the middle", [b], you)[0].own_moves] == ["e4e5"]


def test_it_is_what_they_have_just_named():
    """"... that hits my knight. Maybe he just takes it with the bishop." The bishop can only take the pawn on g2, and that is not what they mean."""
    b = chess.Board("b6r/p2kbB1p/1p1p1nNB/4p3/8/3P4/PP3PPP/2R3K1 b - - 1 17")
    names = Names(chess.WHITE, "Tomasz", "he", "him", "his")
    assert not words.moves_in("I don't see what he's got that hits my knight. Maybe he just takes it with the bishop.", (b,), names)
    assert [m.uci() for x in words.moves_in("Maybe he just takes it with the bishop.", (b,), names) for m in x.own_moves] == ["a8g2"]  # nothing named: the only one there is
    assert [m.uci() for x in words.moves_in("My knight is on g6, he takes it with the pawn.", (b,), names) for m in x.own_moves] == ["h7g6"]


@pytest.mark.parametrize("text", ["I take my time with the queen", "the pawn's taken care of", "I'll take a good look at the rook"])
def test_nothing_is_taken_here(text):
    b = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    assert not words.moves_in(text, (b,), Names(chess.WHITE, "Rosa", "she", "her", "her"))
