"""How a blow became possible, and which old game that brings back. The proofs behind the sentences are tested in test_facts.py."""

import random
import re
from datetime import UTC, datetime, timedelta

import chess
import pytest

from luft.board.cause import Cause, cause
from luft.store import memory
from luft.store.db import Store
from luft.tutor import compose

NOW = datetime(2026, 12, 24, 18, 0, tzinfo=UTC)
REAL = [  # positions from played games: the move, the blow, what the blow is after
    ("left", "3r1k2/2q2pb1/6p1/p7/7Q/5P2/3p2K1/3R4 b - - 3 57", "c7c2", "h4d8", ("d8",), "queen c7 rook d8"),
    ("left", "1n1r1k2/1R3p1p/5Pp1/p2BP3/8/6P1/7P/6K1 b - - 0 32", "d8d5", "b7b8", ("b8",), "rook d8 knight b8"),
    ("left_square", "4R3/5kp1/5p2/6n1/5K2/8/8/8 w - - 19 63", "e8d8", "g5e6", ("f4", "d8"), "rook e8 - e6"),
    ("opened", "5rk1/pp2R2b/4P1pp/3p1P2/3Np1Q1/1P2r3/q5PP/5R1K w - - 0 27", "f5g6", "f8f1", ("f1",), "pawn f5 rook f1"),
    ("into", "1r6/2p1kpp1/R3pn2/8/3P4/2P3P1/1P3PQP/2Bq3K w - - 1 27", "g2f1", "d1f1", ("f1",), "queen g2 queen f1"),
    ("into_guard", "1r6/8/3p2p1/1N1Pp1k1/2K1P1P1/5P2/8/8 b - - 2 44", "b8b5", "c4b5", ("b5",), "rook b8 rook b5"),
    ("before", "7R/2r2k2/4p3/6pp/8/8/6K1/8 b - - 9 53", "h5h4", "h8h7", ("f7", "c7"), "pawn h5 - h7"),
    ("paired", "8/8/8/4K3/2r4R/1k6/8/8 w - - 18 80", "h4h5", "c4c5", ("e5", "h5"), "rook h4 - c5"),
]


@pytest.mark.parametrize(("kind", "fen", "move", "blow", "targets", "who"), REAL)
def test_how_the_blow_became_possible(kind, fen, move, blow, targets, who):
    c = cause(chess.Board(fen), chess.Move.from_uci(move), chess.Move.from_uci(blow), tuple(map(chess.parse_square, targets)))
    assert c.kind == kind
    assert (c.words["mover"], c.words["start"], c.words["victim"] or "-", c.words["land"]) == tuple(who.split())


def test_the_opponents_last_move_can_have_made_it_possible():
    b = chess.Board()
    for san in ("e4", "e5", "Bc4", "Nc6", "Qh5"):
        b.push_san(san)
    blow = chess.Move.from_uci("h5f7")
    assert cause(b, chess.Move.from_uci("g8f6"), blow, (chess.F7,)).kind == "made"
    alone = chess.Board(b.fen())  # without the moves that led to it, all one can say is that it was there
    assert cause(alone, chess.Move.from_uci("g8f6"), blow, (chess.F7,)).kind == "before"


def _store(*mistakes: tuple[str, str, str]) -> Store:
    """Old games, a week ago, each with one of the mistakes above."""
    s = Store(":memory:", now=lambda: NOW - timedelta(days=5))
    for fen, move, reply in mistakes:
        g = s.add("games", started=s.stamp(), foe="rosa", you=chess.COLOR_NAMES[chess.Board(fen).turn], result="lost")
        s.add("mistakes", game=g, ply=40, at=s.stamp(), source="game", fen=fen, played=move, reply=reply, idea="loose", kind="allowed", family="missed_threat")
    s.now = lambda: NOW
    return s


def test_a_lost_piece_alone_is_no_reason_to_bring_up_an_old_game():
    left, into = REAL[0], REAL[4]
    s = _store(left[1:4])
    assert memory.same_way(s, "loose", "into") is None
    assert memory.same_way(s, "loose", "") is None
    assert memory.same_way(s, "loose", "left").data["cause"].kind == "left"
    s = _store(left[1:4], into[1:4])
    assert memory.same_way(s, "loose", "into").data["cause"].kind == "into"


@pytest.mark.parametrize("row", [r for r in REAL if r[0] in compose.SAME_WAY and r[0] != "left_square" and r[4] == (r[3][2:],)])
def test_what_she_says_about_the_old_game_was_so(row):
    kind, fen, move, blow, _, _ = row
    s, was = _store(row[1:4]), chess.Board(fen)
    m = memory.same_way(s, "loose", kind)
    after, foe = was.copy(), not was.turn
    after.push_uci(move)
    seen = set()
    for seed in range(60):
        for first in ("", "rook to e1"):
            text = compose.same_way(m, random.Random(seed), first=first)
            seen.add(text)
            assert "Rosa" in text and re.search("saturday", text, re.I), text
            assert memory.check(text, [m]) == [], text
            for whose, piece in re.findall(r"\b(your|Rosa's) (king|queen|rook|bishop|knight|pawn)\b", text):
                there = [b.pieces(chess.PIECE_NAMES.index(piece), was.turn if whose == "your" else foe) for b in (was, after)]
                assert any(there), (text, fen)
            assert not first or "ook to e1" in text
            for square in re.findall(r"\b[a-h][1-8]\b", re.sub("[Rr]ook to e1", "", text)):
                assert square == blow[2:], text
    assert len(seen) >= 4


def test_an_old_blow_that_took_nothing_is_told_without_a_piece():
    """The pawn went to d5 and hit two things. Nothing had stood on d5."""
    words = {"mover": "knight", "start": "b1", "striker": "pawn", "land": "d5", "victim": "", "taken": "", "last": ""}
    m = memory.Memory("mistake:1", "mistake", "", "on Saturday", "Tomasz", (1,), {"cause": Cause("before", words, [])})
    for seed in range(40):
        text = compose.same_way(m, random.Random(seed))
        assert "d5" in text and "  " not in text and "your on" not in text, text
