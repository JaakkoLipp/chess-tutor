"""Did the student find it? Code looks at the moves and pieces they name. Only when that does not settle it, the language
model compares their words with the true statement. It compares two sentences; it does not look at the position."""

from __future__ import annotations

import re

import chess

from luft.board.model import Fact, Verdict
from luft.tutor.listen import Heard
from luft.tutor.llm import LLM

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["their_answer", "match"], "properties": {
    "their_answer": {"type": "string", "description": "what the student says the opponent can do or what is wrong, in five words; empty if they give no answer"},
    "match": {"type": "string", "enum": ["same", "part", "different", "no_answer"]}}}
SYSTEM = """A chess student was asked to find something on the board. You get the TRUE ANSWER and what the student said.
same = the student names the essential thing: the opponent's move, or the piece that gets lost together with how, or the mate.
part = the student is on the right track but only names a part: only the piece in danger, only the attacking piece, or only one of two targets.
different = the student names something else.
no_answer = the student does not give an answer (asks, complains, does not know).
Judge only whether the two mean the same thing. Casual or misspelled words are fine."""


def by_move(v: Verdict, heard: Heard) -> str | None:
    """Settle it by the moves the student names, if they name one clearly."""
    blow = v.reply.moves[0] if v.reply.moves else None
    if blow is None:
        return None
    # "The pawn" can mean a dozen moves. Only words that leave two or three of them name one.
    theirs = [m for x in heard.mentions if len(getattr(x, "foe_moves", ())) <= 3 for m in x.foe_moves]
    if blow in theirs:
        return "found"
    if theirs and all(m.to_square == blow.to_square for m in theirs):
        return "found"
    return None


_MOTIF = re.compile(r"\b(mates?|checkmate|check|fork\w*|pin\w*|skewer\w*|both|back rank|trapped|promot\w*|for free|undefended|unprotected|hang\w*)\b", re.I)


def names_it(v: Verdict, text: str) -> bool:
    """Do their words touch the answer at all: the piece that strikes or its square, and the piece that is hit or the kind of blow?"""
    after = v.board.copy()
    after.push(v.move)
    board = after if v.kind == "allowed" else v.board
    line = v.reply if v.kind == "allowed" else v.best[0]
    if not line.moves:
        return False
    low, blow = text.lower(), line.moves[0]
    striker = chess.piece_name(board.piece_type_at(blow.from_square) or chess.PAWN) in low or chess.square_name(blow.from_square) in low or chess.square_name(blow.to_square) in low
    hit = {board.piece_type_at(s) for s in (*v.idea.targets, blow.to_square)} - {None}
    return striker and (any(chess.piece_name(k) in low for k in hit) or chess.square_name(blow.to_square) in low or bool(_MOTIF.search(low)))


async def assess(llm: LLM, v: Verdict, heard: Heard, truth: list[Fact], strict: bool = False) -> str:
    """'found', 'partly', 'other' or 'none'. `strict`: nobody has asked them yet, so only a clear answer counts."""
    if settled := by_move(v, heard):
        return settled
    if heard.intent in ("no_idea", "hint", "tell_me", "simpler", "feeling") and not heard.problem:
        return "none"
    answer = await llm.json(SYSTEM, "TRUE ANSWER: " + " ".join(f.text for f in truth[:3]) + f"\nTHE STUDENT SAID: {heard.text}", SCHEMA, max_tokens=80)
    if answer is None:
        named = {s for m in heard.mentions for s in getattr(m, "squares", ())}
        return "partly" if named & set(v.idea.targets) else "none"
    result = {"same": "found", "part": "partly", "different": "other", "no_answer": "none"}[answer["match"]]
    return "partly" if result == "found" and strict and not names_it(v, heard.text) else result


def by_board(v: Verdict, move: chess.Move) -> bool:
    """The student showed the reply on the board. The same blow with another piece on the same square counts too."""
    return bool(v.reply.moves) and move.to_square == v.reply.moves[0].to_square and move.from_square == v.reply.moves[0].from_square
