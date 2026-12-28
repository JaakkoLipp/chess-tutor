"""The people you play against: their own positions, their taste, and no absurd moves."""

import random

import chess
import pytest

from luft.opponents import banter, starts
from luft.opponents.play import _tempting, features
from luft.opponents.roster import EVERYONE, VISITORS
from luft.store.db import Store


def test_every_weight_in_a_style_is_something_that_is_measured():
    """A misspelled feature would never do anything, and nobody would notice."""
    known = {"motif", "bait"}
    for fen, moves in (("r1bqkbnr/ppp2ppp/2np4/4p3/4P3/3P1N2/PPP2PPP/RNBQKB1R b KQkq - 0 4", ("c8g4", "g8f6", "h7h6", "d6d5", "d8h4")),
                       ("r3k2r/ppp2ppp/2nq4/3np3/3P4/2P2N2/PP3PPP/R1BQR1K1 b kq - 0 12", ("d5c3", "e8g8", "e5d4", "d5f4", "d6g3")),
                       ("8/5k2/4p3/8/2r5/4K3/P6R/8 w - - 0 40", ("h2h7", "e3e2", "a2a4", "h2h1", "h2c2")),
                       ("r1bqkb1r/pppp1ppp/2n5/4p3/4n3/2N2N2/PPPP1PPP/R1BQKB1R w KQkq - 0 4", ("c3e4",)), ("4k3/8/8/8/1n6/8/6PP/R3K3 b Q - 0 1", ("b4c2",))):
        for uci in moves:
            known |= features(chess.Board(fen), chess.Move.from_uci(uci)).keys()
    for p in EVERYONE.values():
        assert set(p.style) <= known, (p.name, set(p.style) - known)


def test_a_pin_and_a_double_attack_are_seen():
    b = chess.Board("r1bqkbnr/ppp2ppp/2np4/4p3/4P3/3P1N2/PPP2PPP/RNBQKB1R b KQkq - 0 4")
    assert features(b, b.parse_san("Bg4"))["pins"] == 1 and features(b, b.parse_san("Be6"))["pins"] == 0
    b = chess.Board("4k3/8/8/3n4/8/8/1P4PP/R3K2R b KQ - 0 1")
    assert not features(b, b.parse_san("Nc3")).get("double")
    b = chess.Board("4k3/8/8/8/1n6/8/6PP/R3K3 b Q - 0 1")
    assert features(b, b.parse_san("Nc2+"))["double"] == 1


def test_bait_looks_free():
    b = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3")
    assert _tempting(b, b.parse_san("Nd4")) and not _tempting(b, b.parse_san("d6"))  # "the pawn on e5 is free now"


@pytest.mark.parametrize("who", [p.id for p in VISITORS])
def test_visitors_bring_a_position_of_their_own(who):
    fens = starts.everybody()[who]
    assert len(fens) >= 6 and len(set(fens)) == len(fens)
    for fen in fens:
        b = chess.Board(fen)
        assert b.is_valid() and not b.is_game_over() and not b.is_check()
    store, rng = Store(":memory:"), random.Random(1)
    for you in chess.COLORS:
        seen = []
        for _ in range(len(fens)):
            fen = starts.pick(store, who, you, rng)
            store.add("games", started=store.stamp(), foe=who, foe_rating=900, you=chess.COLOR_NAMES[you], start_fen=fen)
            seen.append(fen)
        assert len(set(seen)) == len(fens)  # none comes twice before all have been played
    assert banter.hello(store, who, rng, table=True) in banter.LINES[who]["table"]


def test_everybody_has_something_to_say_to_a_game_that_is_given_to_them():
    for who, lines in banter.LINES.items():
        assert lines["given"] and not set(lines["given"]) & set(lines["won"]), who
