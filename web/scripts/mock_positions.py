"""Writes src/lib/mock-positions.json: the real positions behind the scripted conversation in src/lib/mock.ts.

Run with the server's Python from the root of the project: `PYTHONPATH=. .venv/bin/python web/scripts/mock_positions.py`.
"""

import json
from pathlib import Path

import chess
import chess.engine

from luft import home

OPENING = "d4 d5 Nf3 Bf5 e3 Nc6 Be2 Nb4"
WON = (
    "Na3 e6 O-O Nc6 b3 Bxa3 Bxa3 Nf6 Bb5 a6 Bxc6+ bxc6 Ne5 c5 Bxc5 Nd7 Nc6 Qg5 Be7 f6 c4 dxc4 bxc4 Nb6 c5 Nc4 Qa4 "
    "Nxe3 Ne5+ Kxe7 Qd7+ Kf8 Qf7#"
)


def board(sans: str, fen: str = chess.STARTING_FEN) -> chess.Board:
    b = chess.Board(fen)
    for san in sans.split():
        b.push_san(san)
    return b


def moves(sans: str, fen: str = chess.STARTING_FEN) -> list[dict]:
    b, out = chess.Board(fen), []
    for san in sans.split():
        move = b.parse_san(san)
        out.append({"san": b.san(move), "uci": move.uci()})
        b.push(move)
        out[-1]["fen"] = b.fen()
    return out


def dests(b: chess.Board) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for m in b.legal_moves:
        out.setdefault(chess.square_name(m.from_square), []).append(chess.square_name(m.to_square))
    return out


def curve(sans: str) -> list[int]:
    """White's chance to win before each move and after the last one, in percent."""
    b, out = chess.Board(), []
    with chess.engine.SimpleEngine.popen_uci(str(home.stockfish())) as engine:
        for san in [*sans.split(), None]:
            score = engine.analyse(b, chess.engine.Limit(nodes=300_000))["score"].white()
            out.append(round(100 * score.wdl(ply=b.ply()).expectation()))
            if san:
                b.push_san(san)
    return out


SIMPLE = "6k1/5ppp/8/8/1n6/8/5PPP/R3K3 b - - 0 1"
mistake = board(f"{OPENING} c3").fen()
won = board(f"{OPENING} {WON}")
assert won.is_checkmate()

data = {
    "opening": moves(OPENING),
    "openingDests": dests(board(OPENING)),
    "mistake": moves(f"{OPENING} c3")[-1],
    "punished": moves("Nc2+ Kf1 Nxa1", mistake),
    "queenTakes": moves("Nc2+ Qxc2 Bxc2", mistake),
    "retry": moves(f"{OPENING} Na3 e6")[-2:],
    "retryDests": dests(board(f"{OPENING} Na3 e6")),
    "simple": {"fen": SIMPLE, "dests": dests(chess.Board(SIMPLE)), "answer": moves("Nc2+", SIMPLE)[0]},
    "won": moves(f"{OPENING} {WON}"),
    "curve": curve(f"{OPENING} {WON}"),
}
target = Path(__file__).parents[1] / "src/lib/mock-positions.json"
target.write_text(json.dumps(data, separators=(",", ":")) + "\n")
print(target, target.stat().st_size, "bytes")
