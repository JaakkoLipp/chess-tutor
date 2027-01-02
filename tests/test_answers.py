"""When is an answer an answer? Everything here is settled by code; the language model would only see what is left."""

import asyncio
import json
from pathlib import Path

import chess
import pytest

from luft.board import words
from luft.board.model import Line, Names, Verdict
from luft.board.motifs import find_idea
from luft.tutor import answers
from luft.tutor.listen import Heard


class Silent:
    """A language model that is not there."""

    async def json(self, *_, **__):
        return None


def verdict(fen: str, move: str, reply: str) -> Verdict:
    board = chess.Board(fen)
    after = board.copy()
    after.push(m := chess.Move.from_uci(move))
    line = Line(tuple(chess.Move.from_uci(x) for x in reply.split()), cp=300)
    good = next(x for x in board.legal_moves if x != m)
    return Verdict(board, m, 60, 20, "blunder", (Line((good,), cp=0),), line, find_idea(after, line), "allowed")


def judge(v: Verdict, text: str, **how) -> answers.Answer:
    after = v.board.copy()
    after.push(v.move)
    names = Names(v.board.turn, "Tomasz", "he", "him", "his")
    heard = Heard(text, "answers", problem=text, mentions=words.moves_in(text, (after, v.board), names))
    return asyncio.run(answers.assess(Silent(), v, heard, [], names=names, **how))


BISHOP = verdict("r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11", "c3d5", "e7e5")
FORK = verdict("r3k3/ppp2ppp/8/8/3n4/8/PPP2PPP/R3K1NR w KQq - 0 1", "h2h3", "d4c2 e1d1 c2a1")


@pytest.mark.parametrize(("text", "expected"), [
    ("his queen takes the bishop with check", "found"),
    ("he takes my bishop", "found"),
    ("Qxe5", "found"),
    ("oh the bishop. the queen or the knight just takes it", "found"),
    ("oh no my bishop is just hanging", "found"),
    ("i lose the bishop", "found"),
    ("the bishop", "partly"),
    ("e5?", "partly"),
    ("the queen maybe", "partly"),
    ("the queen can't take the bishop", "none"),
    ("hmm my knight on d5?", "none"),
    ("no idea", "none"),
])
def test_a_piece_that_is_simply_taken(text, expected):
    assert judge(BISHOP, text).verdict == expected


def test_the_piece_is_enough_when_the_target_is_known():
    assert judge(BISHOP, "the queen", shown=True).verdict == "found"
    assert judge(BISHOP, "the bishop", shown=True).verdict == "partly"


def test_a_pinned_piece_is_explained():
    a = judge(BISHOP, "the knight on d7 takes the bishop")
    assert a.verdict == "partly" and a.barred.data["because"] == "it stands between his king and your queen on a4"
    assert judge(BISHOP, "the queen or the knight takes the bishop").barred.data["from"] == "d7"
    assert judge(BISHOP, "his queen takes the bishop").barred is None


def test_a_move_that_only_became_possible_counts():
    v = verdict("rnbqkbnr/pppp1ppp/8/4p3/8/5N2/PPPPPPPP/RNBQKB1R w KQkq - 0 2", "f3d4", "e5d4")
    assert judge(v, "the pawn takes my knight").verdict == "found"
    assert judge(v, "exd4").verdict == "found"


@pytest.mark.parametrize(("text", "expected"), [
    ("the knight takes on c2 with check", "found"),
    ("the knight forks my king and rook", "found"),
    ("his knight hits the king and the rook", "found"),
    ("the knight", "partly"),
    ("my rook", "partly"),
])
def test_a_fork_has_two_halves(text, expected):
    assert FORK.idea.id == "fork"
    assert judge(FORK, text).verdict == expected


def test_a_wrong_guess_is_named():
    assert judge(BISHOP, "my rook?").stray == "rook"
    assert judge(BISHOP, "hmm my knight on d5?").stray == "knight"
    assert judge(BISHOP, "my queen on a4").stray == "queen on a4"  # another queen is involved, so the square has to be said
    assert judge(BISHOP, "the bishop").stray == ""


@pytest.mark.parametrize(("text", "kind"), [
    ("if he takes it, i'd just take back with the pawn", chess.PAWN),
    ("i can recapture", None),
    ("my knight takes back", chess.KNIGHT),
    ("then i take his queen back with my own knight", chess.KNIGHT),
])
def test_taking_back_is_about_their_own_pieces(text, kind):
    back, rest = answers.takes_back(BISHOP, text)
    assert back.square == chess.E5 and back.kind == kind and back.can == ()
    assert "pawn" not in rest and "knight" not in rest


@pytest.mark.parametrize("text", ["can i take it back?", "his queen takes the bishop", "i want to go back"])
def test_and_other_words_with_back_are_not(text):
    assert answers.takes_back(BISHOP, text) is None


LOOSE_ROOK = verdict("8/1pr4p/4k1p1/p3p1P1/B2b4/1K5R/N7/8 w - - 2 36", "h3h7", "c7h7")
LOOSE_BISHOP = verdict("b6r/p2kbB1p/1p1p1npB/4p3/7N/3P4/PP3PPP/2R3K1 w - - 0 17", "h4g6", "h7g6")
LOOSE_QUEEN = verdict("r1bqk1nr/ppp4p/5p2/2bpp3/3n1P2/3Q2PB/PPPP3P/RNB1K1NR w KQkq - 4 9", "d3b5", "d4b5")


@pytest.mark.parametrize(("v", "text", "expected", "why"), [
    (LOOSE_ROOK, "Oh, her bishop on the diagonal can just take it, can't it.", "other", "It is not the bishop."),  # and nothing about h7, which they have not named
    (LOOSE_ROOK, "So I took the pawn on h7 with my rook, and her bishop just takes my rook right there.", "partly", "Tomasz's bishop does not reach h7."),
    (LOOSE_ROOK, "his knight takes my rook", "partly", "Tomasz has no knight any more."),
    (LOOSE_ROOK, "Oh. His bishop's looking at h7. So my rook is just gone, isn't it.", "partly", "Tomasz's bishop does not reach h7."),
    (LOOSE_ROOK, "his rook takes my rook", "found", ""),
    (LOOSE_ROOK, "he takes my rook with the rook", "found", ""),
    (LOOSE_QUEEN, "if he just takes my queen on b5 with his pawn...", "partly", "None of Tomasz's pawns can take on b5."),
    (LOOSE_QUEEN, "the knight or the pawn takes my queen", "found", ""),
    (LOOSE_ROOK, "Oh no. His bishop's on the long diagonal, it's just looking straight at my rook on h7. I walked into that.", "partly", "Tomasz's bishop does not reach h7."),
    (LOOSE_ROOK, "Ugh, his bishop \u2014 it's already lined up on that diagonal to my rook on h7, isn't it.", "partly", "Tomasz's bishop does not reach h7."),
    (LOOSE_BISHOP, "Is it the bishop that can just grab it? Or am I completely making that up?", "other", "It is not a bishop."),
    (LOOSE_BISHOP, "Is it the bishop that can just grab my knight?", "partly", "None of Tomasz's bishops can take on g6."),
    (LOOSE_QUEEN, "Sorry, I'm looking at the board but I'm not sure who's actually attacking my queen right now. Is it the pawn?", "none", ""),
])
def test_the_right_square_and_the_wrong_piece_is_not_the_answer(v, text, expected, why):
    a = judge(v, text)
    assert (a.verdict, a.wrong) == (expected, why)


SAID = json.loads((Path(__file__).parent / "data" / "said.json").read_text())


@pytest.mark.parametrize("row", SAID, ids=[r["said"][:40] for r in SAID])
def test_what_students_have_really_said(row):
    """Sentences from talks with simulated students. The ones that are no answer have all been taken for one once."""
    v = verdict(row["fen"], row["move"], row["reply"])
    names = Names(v.board.turn, row["foe"], "he", "him", "his")
    board, _ = answers.scene(v)
    heard = Heard(row["said"], "explains", mentions=words.moves_in(row["said"], (board, v.board), names))
    assert answers.has_it(v, heard, names) == row["answer"]


ALONG_THE_DIAGONAL = verdict("rnbqkb1r/p2ppnpp/2p5/1p6/8/1P1P1Q2/P1P2PPP/RNB1K1NR b KQkq - 0 7", "f7g5", "c1g5 g7g6")
LEFT_ITS_POST = verdict("r1b2rk1/p4pbp/5np1/2QNq1B1/8/8/PPP1BPPP/3R1RK1 b - - 1 16", "e5e2", "g5f6 c8f5 d5e7")


@pytest.mark.parametrize(("v", "text", "what"), [
    (ALONG_THE_DIAGONAL, "I was looking at the pieces near the action. Didn't even notice their bishop sitting way back on c1.", ("striker", chess.C1)),
    (ALONG_THE_DIAGONAL, "There's a bishop on c1, way over there, I never saw it.", ("striker", chess.C1)),
    (ALONG_THE_DIAGONAL, "Honestly I was just looking at the pieces right there where the fighting was. And yeah, apparently there's a bishop sitting way back on c1 that my eyes just skipped right over.", ("striker", chess.C1)),
    (ALONG_THE_DIAGONAL, "I looked right past that bishop on c1.", ("striker", chess.C1)),
    (ALONG_THE_DIAGONAL, "I had no idea his bishop on c1 mattered.", ("striker", chess.C1)),
    (ALONG_THE_DIAGONAL, "I was doing my best impression of a calculator. Some bishop on c1 probably has opinions about that, but I couldn't tell you what they are.", ("striker", chess.C1)),
    (ALONG_THE_DIAGONAL, "I'm a bit worried about that bishop on c1.", ("striker", chess.C1)),
    (ALONG_THE_DIAGONAL, "I was just staring at his bishop on c1, like, what can I do to it next.", None),  # there it is they who want something
    (ALONG_THE_DIAGONAL, "I was eyeing the bishop on c1.", None),
    (ALONG_THE_DIAGONAL, "The bishop on c1 can't do anything, I looked.", None),
    (ALONG_THE_DIAGONAL, "I wanted to attack the king with the knight.", None),
    (LEFT_ITS_POST, "I kind of forgot she was still guarding my knight on f6.", ("guard", chess.F6)),
    (LEFT_ITS_POST, "I was only looking at where my queen was going, not at what she was doing before. She was protecting the knight on f6, and I forgot that.", ("guard", chess.F6)),
    (LEFT_ITS_POST, "I took the bishop because it was free.", None),
])
def test_what_they_notice_by_themselves(v, text, what):
    assert answers.noticed(v, text) == what


@pytest.mark.parametrize(("text", "guess"), [
    ("i don't see it. is it the bishop?", "is it the bishop?"),
    ("Um, I'm not sure... maybe his knight? Sorry, I'm probably way off.", "maybe his knight?"),
    ("I don't see it... maybe she just take my queen? I was not thinking she can do that.", "maybe she just take my queen?"),
    ("the rook then", "the rook then"),
    ("I'm not seeing it yet. My guess would be one of the pawns in front of my king, since those are usually the lonely ones.", "My guess would be one of the pawns in front of my king, since those are usually the lonely ones."),
    ("Maybe it's about the pawn in front of my bishop?", "Maybe it's about the pawn in front of my bishop?"),
    ("I looked at the bishop and thought it was fine there.", None),
    ("My knight was guarding the pawn.", None),
    ("no idea", None),
])
def test_a_guess_is_a_piece_and_nothing_else(text, guess):
    assert answers.guesses(text) == ([guess] if guess else [])


@pytest.mark.parametrize("text, guess", [
    ("is she just grabbing one of my pawns instead?", True), ("he takes one of my pawns", True), ("My knight's the one doing the taking, so...", False), ("maybe the knight's the one", True),
])
def test_one_of_mine(text, guess):
    assert bool(answers.guesses(text)) == guess


def test_a_rook_that_takes_a_rook():
    v = verdict("r2qk1r1/ppp2p2/2n1bB2/4p3/5p2/3P4/PPP5/R2QKBR1 b Qq - 0 16", "d8f6", "g1g8 e8e7")
    assert judge(v, "the rook then", shown=True).verdict == "found"
    assert judge(v, "her rook?", shown=True).verdict == "found"
    assert judge(v, "my rook", shown=True).verdict == "partly"
    assert judge(v, "the rook").verdict == "partly"


@pytest.mark.parametrize(("text", "nothing"), [
    ("no idea", None), ("i can't see it", None), ("no clue, sorry", None), ("nothing", True), ("no", True), ("nobody", True), ("i can't", True), ("nothing of mine can", True), ("no piece", True), ("i can't take back", True),
])
def test_no_idea_is_not_the_same_as_nothing(text, nothing):
    back = answers.takes_back(BISHOP, text, asked=True)
    assert (back and back[0].nothing) == nothing


@pytest.mark.parametrize(("text", "kind"), [("Uh, with a pawn probably? One of mine's right there...", chess.PAWN), ("with the knight", chess.KNIGHT), ("my knight", chess.KNIGHT), ("with one of my pawns", chess.PAWN)])
def test_when_she_asks_what_they_take_back_with(text, kind):
    back, _ = answers.takes_back(BISHOP, text, asked=True)
    assert back.kind == kind


RAVI = verdict("rnb1kb1r/p2pp1pp/2p5/qp4B1/8/1P1P1Q2/P1P2PPP/RN2K1NR w KQkq - 1 9", "b1c3", "a5c3 g5d2 c3a1")
BRAM = verdict("8/1pr4p/4k1p1/p3p1P1/B2b4/1K5R/N7/8 w - - 2 36", "h3h7", "c7h7")


@pytest.mark.parametrize(("v", "text", "found"), [
    (RAVI, "It was a check from the queen to a5. That was it, as far as I registered. It didn't seem to change anything I cared about.", False),  # the check they had to answer
    (RAVI, "the queen on a5 gave check, so i put the knight in between", False),
    (RAVI, "the queen takes c3, that's check, and my rook is gone", True),
    (BRAM, "His queen, she's on that same diagonal, she can just take my rook on h7. Ugh, I really don't want to lose another rook today.", False),  # he has none
    (BRAM, "his rook can just take my rook. I really don't want to lose another rook today.", True),
])
def test_what_they_say_about_something_else_is_no_answer(v, text, found):
    assert (judge(v, text, shown=True).verdict == "found") == found


@pytest.mark.parametrize(("text", "hands"), [
    ("I wanted to get at Ines's king with the queen.", set()),
    ("I took it with the bishop, I didn't look further.", set()),
    ("I think he can take it with the knight", {chess.KNIGHT}),
    ("he just takes it with the queen", {chess.QUEEN}),
    ("I was so locked on that, but if Ines just takes the knight with her pawn", {chess.PAWN}),
])
def test_what_they_do_with_a_piece_is_no_guess_at_his(text, hands):
    assert answers.hands(BISHOP, Heard(text)) == hands


def test_a_piece_that_only_says_where_is_not_the_one_they_mean():
    assert answers.parts(BISHOP, "maybe the pawn in front of my king?").stray == "pawn"
    assert answers.parts(BISHOP, "maybe my king?").stray == "king"
