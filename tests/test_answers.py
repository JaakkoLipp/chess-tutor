"""When is an answer an answer? Everything here is settled by code; the language model would only see what is left."""

import asyncio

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
