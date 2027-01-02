"""What was right about their idea: only what the board confirms, and only about the reason they gave."""

import chess
import pytest

from luft.board.credit import credit
from luft.board.model import Idea, Line, Names, Verdict
from luft.tutor.compose import LINES


def verdict(fen: str, move: str) -> Verdict:
    board, m = chess.Board(fen), chess.Move.from_uci(move)
    line = Line((m,), 0, None)
    return Verdict(board, m, 50, 20, "blunder", (line,), line, Idea("quiet"), "allowed")


FORK = "r1b1kbnr/ppppqppp/8/4p3/3nP3/2N5/PPPPQPPP/R1B1KBNR w KQkq - 6 5"  # the knight on d4 attacks the queen on e2
LOOSE = "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11"  # Nxd5 takes a pawn and attacks the queen on e7


@pytest.mark.parametrize("fen,move,reasons,words,kind,says", [
    (FORK, "e2e3", ["fear"], "", "credit_hit", "queen"),
    (FORK, "e2e3", ["plan"], "", None, ""),  # the queen came out long ago
    (FORK, "f2f3", ["fear"], "", None, ""),  # that pawn was in no danger
    (LOOSE, "c3d5", ["free"], "", "credit_takes", "pawn"),
    (LOOSE, "c3d5", ["attack"], "i hit the queen", "credit_attacks", "queen"),
    (LOOSE, "a2a3", ["attack"], "", None, ""),
    (LOOSE, "c3d5", ["attack"], "i wanted to get at his bishop on f8", None, ""),  # it is the queen that is attacked
    (LOOSE, "f1b5", ["plan"], "i wanted to get my bishop out", "credit_out", "bishop"),
    (LOOSE, "f1b5", ["plan"], "i was going after his king", None, ""),  # it does come out, and that is not what they were talking about
    (LOOSE, "e1c1", ["plan"], "", "credit_castles", ""),
    (LOOSE, "a4d7", ["king"], "", None, ""),  # everybody can see a check
    (LOOSE, "c3d5", ["unseen", "own_side"], "", None, ""),  # that is no idea at all
])
def test_credit(fen, move, reasons, words, kind, says):
    got = credit(verdict(fen, move), reasons, Names(chess.WHITE, "Tomasz"), words)
    assert (got and got[0]) == kind
    if got:
        lines = [t.format(**got[1]) for t in LINES[kind]]
        assert all("{" not in t for t in lines) and (not says or any(says in t for t in lines))
        assert kind != "credit_hit" or not any("knight" in t for t in lines)  # who attacks it may be the answer to the next question
