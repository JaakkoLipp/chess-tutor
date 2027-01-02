"""Is it true what the student says about the board? A wrong correction would be worse than none, so doubt means silence."""

import chess
import pytest

from luft.board import words
from luft.board.hearsay import ahead, weigh
from luft.board.model import Names

BEFORE = chess.Board("r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
AFTER = BEFORE.copy()
AFTER.push_uci("c3d5")  # the queen can take on e5 with check now
NAMES = Names(chess.WHITE, "Tomasz", "he", "him", "his")


@pytest.mark.parametrize("text, true, fact", [
    ("hmm. the knight hits the queen though?", True, ""),
    ("but my knight attacks the queen", True, ""),
    ("i am attacking his queen!", True, ""),
    ("isn't his knight pinned?", True, ""),
    ("my queen pins the knight on d7", True, ""),
    ("his pawn on c5 is protected", True, ""),
    ("can his queen take my bishop?", True, ""),
    ("my bishop on e5 is protected", False, "Your bishop on e5 has no protection."),
    ("is my bishop on e5 safe?", False, "Tomasz's queen on e7 attacks your bishop on e5, and nothing protects it."),  # the knight on d7 is pinned
    ("his queen is pinned", False, "Tomasz's queen on e7 is not pinned."),
    ("nothing can take my bishop", False, "Somebody can: Tomasz's queen takes e5, check."),
    ("i mean nobody can take it right", False, "Somebody can: Tomasz's queen takes e5, check."),
    ("his king can't move", False, "It can: Tomasz's king to d8."),
    ("the knight on e5 is hanging", False, "Your bishop is on e5, not a knight."),
    ("my queen protects the bishop on e5", False, "Your queen on a4 does not defend your bishop on e5."),
    ("oh. the knight on a5 comes and takes my queen, doesn't it", False, "There is no knight on a5."),
    ("his bishop on f1 looks at my king", False, "The bishop on f1 is yours."),
])
def test_what_a_look_at_the_board_can_settle(text, true, fact):
    h = weigh(text, [AFTER, BEFORE], NAMES, "Your bishop on e5. What could take it?")
    assert h and (h.true, h.fact) == (true, fact)


VERA = chess.Board("4r1k1/p5pp/8/1pp1P3/4R1P1/8/P6P/2K5 b - - 0 23")
MONA = chess.Board("r1bqkb1r/pp3ppp/2n2n2/3Pp3/2B5/5N2/PP3PPP/RNBQK2R b KQkq - 0 8")


@pytest.mark.parametrize("text, board, fact", [
    ("Oh, the king could take that f7 pawn, right?", VERA, "There is no pawn on f7."),
    ("the king could go to f7", VERA, None),
    ("The bishop takes d5. My count was fine, but the bishop was pinned to the king, so it was never protecting the square.", MONA, "No bishop was pinned to a king."),
    ("my knight was pinned", MONA, "Your knight was not pinned."),
    ("his knight was pinned", MONA, "Tomasz's knight was not pinned."),
    ("i thought the bishop was pinned", MONA, None),
    ("his pawn on f2 was pinned", chess.Board("rnb1kbnr/pppp1ppp/8/4p3/4P2q/8/PPPP1PPP/RNBQKBNR w KQkq - 1 3"), None),  # so it was
])
def test_what_they_say_about_a_move_ago(text, board, fact):
    names = Names(chess.BLACK, "Tomasz", "he", "him", "his")
    h = weigh(text, [board], names)
    assert (h.fact if h and not h.true else None) == fact


def test_a_yes_to_one_half_is_no_yes_to_the_other():
    h = weigh("my knight attacks the queen, and his queen is pinned", [AFTER, BEFORE], NAMES)
    assert h and (h.true, h.fact) == (False, "Tomasz's queen on e7 is not pinned.")
    assert weigh("my knight attacks the queen. isn't his knight pinned? nice", [AFTER, BEFORE], NAMES).asked


@pytest.mark.parametrize("text", [
    "my bishop is protected",  # one is, the other is not
    "i wanted to attack his queen",
    "the knight on f6 hits my knight",  # no knight there, but one could go: they may be a move ahead
    "i had a knight on a5 before",
    "if he takes i take back",
    "then my queen is lost",
    "i thought the bishop was protected",
    "maybe his knight can take it",
    "it's the knight. it can go to c7",
    "my position is fine",
    "i will protect the bishop next",
    "that one is protected",
    "he is better at this than me",
    "i did not see that his queen can take the bishop",
    "why is my bishop on e5 so weak",
])
def test_doubt_means_silence(text):
    assert weigh(text, [AFTER, BEFORE], NAMES, "Your bishop on e5. What could take it?") is None


def test_the_square_may_come_first():
    b = chess.Board("r1bq1rk1/ppp1bpp1/3p3p/4n2n/4P2Q/1B3N2/PPPP1PPP/RNB1K2R b KQ - 3 10")
    h = weigh("her knight on e5 takes my f3 pawn", [b], Names(chess.WHITE, "Rosa", "she", "her", "her"))
    assert h and not h.true and h.fact == "Your knight is on f3, not a pawn."


@pytest.mark.parametrize("text", ["Oh wait, the knight on a7... no, the knight can just take my queen on b5, can't it?", "Oh, right, the knight on a7 was actually a pawn, my bad."])
def test_what_they_put_right_themselves_needs_no_correction(text):
    b = chess.Board("r1bqk1nr/ppp4p/5p2/1Qbpp3/3n1P2/6PB/PPPP3P/RNB1K1NR b KQkq - 5 9")
    names = Names(chess.WHITE, "Rosa", "she", "her", "her")
    assert weigh("the knight on a7 can take my queen", [b], names).fact == "Rosa's pawn is on a7, not a knight."
    assert not (h := weigh(text, [b], names)) or h.true


def test_the_other_side_of_the_board():
    b = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1")
    n = Names(chess.BLACK, "Rosa", "she", "her", "her")
    assert weigh("her rook can take on d8", [b], n) is None or weigh("her rook can go to d8", [b], n).true
    assert weigh("nothing attacks my pawn on g7", [b], n).true and not weigh("her rook on d1 is attacked", [b], n).true


def test_what_is_said_after_a_named_move_is_about_the_board_after_it():
    """"Her queen comes to a5, checking me. And she hits the knight at the same time." So she does, from a5."""
    b = chess.Board("rnbqkb1r/ppp2ppp/3p1n2/1N2p3/4P3/8/PPPP1PPP/R1BQKBNR b KQkq - 0 4")
    names = Names(chess.WHITE, "Rosa", "she", "her", "her")
    text = "Right, her queen comes to a5. And her queen hits the knight on b5."
    b.remove_piece_at(chess.C7)
    assert not weigh(text, [b], names).true
    mentions = words.moves_in(text, [b], names)
    assert weigh(text, [b, *ahead([b], mentions)], names).true


@pytest.mark.parametrize("text, true", [
    ("my pieces are all defended", False), ("are all my pieces protected?", False), ("everything is protected", False), ("all my pawns are protected", True), ("nothing of mine is hanging", False), ("is everything safe?", False),
])
def test_all_of_them_means_every_one(text, true):
    h = weigh(text, [AFTER, BEFORE], NAMES)
    assert h and h.whole and h.true == true and h.fact == ("" if true else "One of them is." if "nothing" in text else "Not all of them are.")


def test_all_of_them_can_be_so():
    b = chess.Board("4k3/8/8/8/8/3P4/2P5/1K6 w - - 0 1")
    names = Names(chess.WHITE, "Tomasz", "he", "him", "his")
    assert weigh("all my pawns are protected", [b], names).true and weigh("my pieces are all protected", [b], names).true


def test_a_piece_does_not_take_its_own_side():
    b = chess.Board("rnbqkb1r/ppp2ppp/3p1n2/3Pp1B1/4P3/8/PPP2PPP/RN1QKBNR b KQkq - 2 4")
    b.push_san("Bg4")
    h = weigh("Oh, my bishop on g4 is taking the knight on f6?", [b], Names(chess.BLACK, "Rosa", "she", "her", "her"))
    assert h and not h.true and h.fact == "Both of those are yours."
    h = weigh("her bishop on g5 attacks the knight on f6", [b], Names(chess.BLACK, "Rosa", "she", "her", "her"))
    assert h and h.true
    h = weigh("oh, the bishop on g4 could take on f6, right?", [b, chess.Board("rnbqkb1r/ppp2ppp/3p1n2/3Pp1B1/4P3/8/PPP2PPP/RN1QKBNR b KQkq - 2 4")], Names(chess.BLACK, "Rosa", "she", "her", "her"))
    assert h and not h.true and h.asked and (h.fact, h.meant) == ("The bishop on g4 is yours. Rosa's is on g5.", "the bishop on g5 could take on f6")
    assert weigh("if she takes, my queen on d8 takes on f6", [b], Names(chess.BLACK, "Rosa", "she", "her", "her")) is None  # after her move that is a bishop of hers


@pytest.mark.parametrize("text", ["i went further past the bishop to f6", "my knight on d5 was hanging", "is my bishop safe?", "the bishop on g4 takes the knight on f6", "his queen is pinned"])
def test_without_a_board_there_is_nothing_to_weigh(text):
    assert weigh(text, [], NAMES) is None


FAR_ROOK = chess.Board("8/1pr4R/4k1p1/p3p1P1/B2b4/1K6/N7/8 b - - 0 36")
PEKKA = Names(chess.WHITE, "Pekka", "he", "him", "his")


@pytest.mark.parametrize("text", ["He can just not move the rook.", "he can simply not take it with the rook", "he doesn't have to move his rook"])
def test_what_he_may_leave_undone_is_no_claim_about_the_board(text):
    assert weigh(text, [FAR_ROOK], PEKKA) is None
    assert weigh("He cannot move the rook.", [FAR_ROOK], PEKKA).true is False


@pytest.mark.parametrize("text", ["nothing's actually pointing at my rook, is it?", "Nothing is looking at my rook.", "nothing attacks my rook, does it?", "there is nothing aimed at my rook",
                                  "He's got his knight and bishop over there but nothing's actually pointing at my rook, is it?"])
def test_nothing_looks_at_it_means_nothing_attacks_it(text):
    h = weigh(text, [FAR_ROOK], PEKKA)
    assert h and not h.true and h.fact == "Your rook on h7 is attacked by Pekka's rook on c7."


QUINN = chess.Board("rnbqkbnr/ppp1pppp/8/3p4/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2")
AFTER_QUINN = QUINN.copy()
AFTER_QUINN.push_uci("g8f6")


@pytest.mark.parametrize("text, fact", [
    ("The pawn takes my knight on f6.", "None of Tomasz's pawns can take on f6."),
    ("the pawn on e4 takes my knight on f6", "The pawn on e4 cannot take on f6."),
    ("his bishop can just take my knight on f6", "None of Tomasz's bishops can take on f6."),
    ("his queen takes my queen", "Tomasz's queen cannot take on d8."),
    ("the pawn on e4 takes my pawn on d5", None),  # it can
    ("then the pawn takes my knight on f6", None),  # a move later, perhaps
    ("if he pushes, the pawn takes my knight", None),
    ("his pawn takes my pawn", None),  # which one?
])
def test_a_capture_that_cannot_happen(text, fact):
    h = weigh(text, [AFTER_QUINN, QUINN], Names(chess.BLACK, "Tomasz", "he", "him", "his"))
    assert (h.fact if h and h.reach else None) == fact


UMAR = "r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9"


@pytest.mark.parametrize("said,fact", [
    ("His king's just sitting there on g8 and I've got the queen right there.", "Rosa's king is on e8, not on g8."),  # it could castle there, but they speak of now
    ("My queen to h5 would be check. His king is on g8.", "Rosa's king is on e8, not on g8."),
    ("their knight is still sitting on c6", "Rosa's knights are on b8 and h6, not on c6."),
    ("His king's just sitting there on e8.", ""),
    ("his king could be on g8 in one move", ""),
])
def test_where_a_piece_is_said_to_sit(said, fact):
    h = weigh(said, [chess.Board(UMAR)], Names(chess.WHITE, "Rosa"))
    assert (h.fact if h and not h.true else "") in (fact, "Rosa's knight is on h6, not on c6."), h


@pytest.mark.parametrize("said,fact", [
    ("Isn't there just the plain knight check, or am I missing something obvious again?", "Kwame has no check with a knight."),
    ("he has a queen check", ""),
    ("if he had a knight check i would see it", ""),
    ("my bishop check looked good", "You have no check with a bishop."),
])
def test_a_check_that_nobody_has(said, fact):
    b = chess.Board("rnb1kb1r/p2pp1pp/2p5/qp4B1/8/1P1P1Q2/P1P2PPP/RN2K1NR w KQkq - 1 9")
    after = b.copy()
    after.push_uci("b1c3")
    h = weigh(said, [after, b], Names(chess.WHITE, "Kwame"))
    assert (h.fact if h and not h.true else "") == fact, h


def test_nothing_of_mine_covers_it():
    """Her king stood next to the rook, and "Nothing of mine covers d2" got the answer that the rook was guarded by that king."""
    board = chess.Board("r7/pp5p/8/8/2b5/P1R5/3R1PPP/2k3K1 b - - 3 33")
    names = Names(chess.WHITE, "Rosa", "she", "her", "her")
    assert weigh("Nothing of mine covers d2, so it's just gone.", [board], names, "").true
    h = weigh("Nothing of mine covers g2.", [board], names, "")
    assert not h.true and h.fact == "Your king on g1 looks at g2."
