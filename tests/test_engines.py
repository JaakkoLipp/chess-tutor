import chess
import pytest

from luft import home
from luft.engine.maia import People
from luft.engine.stockfish import Analyst


async def test_stockfish_finds_mate_and_repeats_itself():
    b = chess.Board("6k1/5ppp/8/8/8/8/q4PPP/1R4K1 w - - 0 1")
    async with Analyst(slots=1) as a:
        first = (await a.lines(b, 2))[0]
        a._cache.clear()
        assert first.mate == 1 and b.san(first.moves[0]) == "Rb8#"
        assert (await a.lines(b, 2))[0] == first


def test_maia_mirrors_black_and_depends_on_rating():
    if not (home.MODELS / "maia3_23m.onnx").exists():
        pytest.skip("Maia-3 is not downloaded")
    people = People(home.MODELS / "maia3_23m.onnx")
    b = chess.Board()
    for san in ["e4", "e5", "Bc4", "Nc6", "Qh5"]:
        b.push_san(san)
    low, high = people.policy(b, 600), people.policy(b, 2000)
    blunder = b.parse_san("Nf6")  # walks into scholar's mate
    assert abs(sum(low.values()) - 1) < 1e-4
    assert low[blunder] > 2 * high[blunder]
