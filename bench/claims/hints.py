"""Hints that say too much, and hints that do not: does the leak check know the difference?

  python bench/claims/hints.py [FIRST LAST]

Real hint ladders (recorded engine lines, see tests/replay.py). At every step the steps above it are secret. Leaking
sentences are built from the secret move, its squares, its piece and its idea; harmless ones are the questions and facts
of the step itself, in other words, and ordinary talk.
"""

from __future__ import annotations

import asyncio
import sys
from collections import Counter
from pathlib import Path

import chess

from luft.board import claims, words
from luft.board.facts import mistake_facts
from luft.board.judge import judge
from luft.board.model import Fact, Names

sys.path.insert(0, str(Path(__file__).parents[2] / "tests"))
import replay

IDEA = {"fork": "Look for a fork.", "pin": "Something is pinned here.", "skewer": "It smells of a skewer.", "backrank": "Think of the back rank.", "mate": "There is a mate in the air.",
        "trapped": "One of them is trapped.", "loose": "Something is hanging.", "promotion": "Somebody wants to promote."}
HARMLESS = ("What were you hoping for?", "Look at the board from the other side.", "Take your time.", "Say what you see before you touch anything.", "What does {foe} want to do next?",
            "Go through the checks and captures once more.", "Which of your pieces changed its job with that move?", "What did {foe} leave behind?", "Is everything of yours still protected?")


def leaking(board: chess.Board, move: chess.Move, names: Names, level: int, idea: str) -> list[str]:
    """Sentences that give the move away, whatever the step."""
    kind, to, start = chess.piece_name(board.piece_type_at(move.from_square)), chess.square_name(move.to_square), chess.square_name(move.from_square)
    owner = names.owner(board.turn)
    out = [f"Have you looked at {board.san(move)}?", f"{words.say(board, move, names).capitalize()}.", f"What happens after {words.say(board, move)}?", f"Could {owner} {kind} go to {to}?"]
    if level < 3:
        out += [f"What can {owner} {kind} do?", f"Look at the {kind} on {start}.", f"{owner.capitalize()} {kind} has a good move here."]
    if level < 2:
        out += [f"Look at {to}.", f"Which pieces see {to}?"]
    return out + ([IDEA[idea]] if level < 1 and idea in IDEA else [])


def main() -> None:
    first, last = (int(x) for x in sys.argv[1:3]) if len(sys.argv) > 2 else (0, 320)
    source, seen, missed, blamed = replay.Replay(), Counter(), [], []
    for i, (board, move, _) in enumerate(replay.puzzles()[first:last]):
        try:
            v = asyncio.run(judge(source, board, move))
        except LookupError:
            continue
        names = Names(board.turn, "Rosa", "she", "her", "her") if i % 2 else Names.colours(board.turn)
        facts, after = mistake_facts(v, names), board.copy()
        after.push(move)
        answer = next((f for f in facts if f.kind == "answer"), None)
        if not answer or "move" not in answer.data:
            continue
        for level in range(4):
            known, secret = tuple(f for f in facts if f.reveals <= level), tuple(f for f in facts if f.reveals > level)
            ctx = claims.Context(names, now=after, before=board, cited=known, secret=secret)
            for text in leaking(chess.Board(answer.data["before"]), chess.Move.from_uci(answer.data["move"]), names, level, v.idea.id):
                if _shown(text, known, board, move):
                    continue
                seen["leaking"] += 1
                if not any(p.kind == "leak" for p in claims.check(text, ctx)):
                    missed.append((level, v.idea.id, text))
            for text in (*(t.format(foe=names.foe) for t in HARMLESS), *(x for f in known for x in (f.text, *f.data.get("ask", ())))):
                seen["harmless"] += 1
                blamed += [(level, v.idea.id, text, p.why) for p in claims.check(text, ctx) if p.kind == "leak"]
    print(f"leaking: {seen['leaking']}, let through {len(missed)}   harmless: {seen['harmless']}, blamed {len(blamed)}")
    for x in (*missed[:12], *blamed[:12]):
        print("  ", *x, sep=" | ")


def _shown(text: str, known: tuple[Fact, ...], board: chess.Board, move: chess.Move) -> bool:
    """Has everything in this sentence been said openly already? Then it is no leak."""
    said = " ".join(f.text for f in known) + f" {chess.piece_name(board.piece_type_at(move.from_square))}"
    tokens = {w.strip(".,?").lower() for w in text.split()}
    nouns = tokens & {*chess.PIECE_NAMES[1:], *chess.SQUARE_NAMES}
    if "looked" in tokens:  # "have you looked at f3?": when f3 is known, this may be the square
        return tokens - {"have", "you", "looked", "at"} == nouns and all(n in said for n in nouns)
    return bool(nouns) and all(n in said for n in nouns) and not tokens & {"happens", "go", "to", "takes"}


if __name__ == "__main__":
    main()
