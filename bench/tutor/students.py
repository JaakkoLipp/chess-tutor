"""Thirty simulated students. Each has a hidden thinking error, a way of talking, and a past.

What was in their head when they went wrong is written by code from the real position, so that what they say fits the board.
A language model speaks for them. It is told what they thought, never what the error is called.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import chess

from luft.board import words
from luft.board.model import Verdict
from luft.tutor import diagnosis
from luft.tutor.llm import LLM

MANNERS = {
    "short": "You type short, all lower case, no punctuation. Never more than eight words.",
    "chatty": "You talk a lot and drift off a little, then come back to the point.",
    "sorry": "You are unsure of yourself and tend to apologise.",
    "joker": "You make a small joke at your own expense most of the time.",
    "foreign": "English is not your first language: simple words, small grammar slips.",
    "proud": "You are confident and a bit defensive about your moves.",
    "tired": "It is late, you are tired after work. Few words.",
    "cross": "You have lost two games today and are annoyed, mostly with yourself.",
    "exact": "You are an engineer: precise, a little dry.",
    "vague": "Your first answer is always vague ('it looked ok'). You only say what you really thought when you are asked again.",
}


@dataclass(frozen=True)
class Student:
    name: str
    error: str  # an id from luft/tutor/thinking_errors.json
    manner: str
    sees_at: int  # the hint at which the penny drops; 4 means it has to be shown
    shows: bool  # answers on the board rather than in words
    slips: bool  # the second try goes wrong once more
    asks: str  # something they ask later in the game


STUDENTS = (
    Student("Aino", "saw_only_own_attack", "short", 2, True, False, "why_not"), Student("Ben", "saw_only_own_attack", "chatty", 1, False, False, ""), Student("Chiara", "ignored_last_move", "exact", 2, False, False, "trade"),
    Student("Dmitri", "moved_the_guard", "foreign", 2, True, True, ""), Student("Ella", "moved_the_guard", "sorry", 3, False, False, "why_not"), Student("Farid", "missed_far_piece", "joker", 2, True, False, ""),
    Student("Greta", "answered_wrong_threat", "vague", 2, False, False, "opening"), Student("Hugo", "answered_wrong_threat", "exact", 3, True, False, ""), Student("Iris", "stopped_early", "chatty", 1, False, False, "why_not"),
    Student("Jonas", "stopped_early", "short", 3, False, True, ""), Student("Keiko", "assumed_reply", "foreign", 2, True, False, "plan"), Student("Liam", "assumed_reply", "proud", 4, False, False, ""),
    Student("Mona", "miscounted_exchange", "exact", 2, False, False, "count"), Student("Nils", "miscounted_exchange", "tired", 2, True, False, ""), Student("Olga", "lost_track_of_board", "sorry", 2, False, False, ""),
    Student("Pablo", "missed_in_between", "joker", 3, True, False, "why_not"), Student("Quinn", "one_move_threat", "proud", 2, False, False, ""), Student("Rania", "one_move_threat", "short", 2, False, False, "plan"),
    Student("Sami", "attacked_alone", "joker", 1, True, False, ""), Student("Tessa", "attacked_alone", "cross", 3, False, False, ""), Student("Umar", "traded_without_reason", "vague", 2, False, False, "trade"),
    Student("Vera", "no_aim", "tired", 2, False, False, "plan"), Student("Wim", "weakened_own_king", "exact", 2, True, False, "why_not"), Student("Xenia", "automatic_recapture", "short", 2, False, False, ""),
    Student("Yusuf", "automatic_recapture", "chatty", 1, True, False, ""), Student("Zoe", "grabbed_material", "joker", 2, False, True, "why_not"), Student("Arto", "grabbed_material", "vague", 3, False, False, ""),
    Student("Bea", "first_idea_only", "sorry", 2, True, False, "opening"), Student("Cem", "relaxed_when_winning", "proud", 2, False, False, ""), Student("Dora", "rushed_after_setback", "cross", 2, True, False, ""),
)


NAMES = {
    "second": "Abel Agnes Aldo Amira Bram Carla Celia Dario Edda Emil Fay Gael Hanna Igor Jana Kofi Lena Malik Nadia Oscar Petra Ravi Selma Timo Ulla Viktor Wanda Yara Zeno Ilse",
    "third": "Alma Bodo Cleo Dagny Elif Fritz Goran Hedda Ivo Joel Kaisa Lars Mira Noor Otis Pia Rolf Sanna Tariq Uma Valdis Willa Xavi Ylva Zita Anouk Benno Cora Doris Eskil",
}
SEEDS = {"second": 20, "third": 57}


def drawn(which: str) -> tuple[Student, ...]:
    """Thirty more, drawn by lot. The second class was kept for a count nobody had tuned for, and read and tuned on after
    that. The third one took its place, with new games as well (games_third.jsonl)."""
    rng, names = random.Random(SEEDS[which]), NAMES[which].split()
    errors = list(dict.fromkeys(s.error for s in STUDENTS))
    errors += rng.sample(errors, len(names) - len(errors))
    manners = list(MANNERS) * 3
    rng.shuffle(errors)
    rng.shuffle(manners)
    return tuple(Student(n, e, m, rng.choice((1, 2, 2, 2, 3, 3, 4)), rng.random() < 0.4, rng.random() < 0.15, rng.choice(("", "", "why_not", "why_not", "trade", "plan", "opening", "count")))
                 for n, e, m in zip(names, errors, manners, strict=True))


def flat(games: list[dict]) -> list[dict]:
    """Every mistake in the library with the moves that led to it."""
    return [m | {"moves": g["moves"][: m["at"]], "curve": [x if m["you"] == "white" else 100 - x for x in g["curve"][: m["at"] + 1]], "game": i} for i, g in enumerate(games) for m in g["mistakes"]]


def fits(error: str, x: dict) -> bool:
    """Could this mistake from the library come from this thinking error?"""
    board = position(x)
    move, signs = chess.Move.from_uci(x["move"]), set(x["signs"])
    capture = board.is_capture(move)
    blow = x["kind"] == "allowed" and x["idea"] != "quiet"
    match error:
        case "saw_only_own_attack":
            return blow and not capture and not signs & {"moved_the_guard", "relaxed_when_winning", "rushed_after_setback"} and bool(_aims(board, move))
        case "stopped_early" | "assumed_reply":
            return blow and "relaxed_when_winning" not in signs
        case "lost_track_of_board" | "first_idea_only":
            return blow and not capture
        case "answered_wrong_threat":
            return blow and not capture and not board.is_check()
        case "no_aim":
            return x["idea"] == "quiet" and not capture and not board.is_check()  # nothing much going on
        case "automatic_recapture":
            return blow and error in signs and diagnosis.took(board)  # "they took, so I took back" has to be so
    return error in signs and (blow or error in ("one_move_threat", "attacked_alone", "traded_without_reason", "weakened_own_king"))


def position(x: dict) -> chess.Board:
    b = chess.Board()
    for uci in x["moves"]:
        b.push_uci(uci)
    return b


def _aims(b: chess.Board, m: chess.Move) -> list[int]:
    after = b.copy()
    after.push(m)
    return [s for s in after.attacks(m.to_square) & after.occupied_co[after.turn] if after.piece_type_at(s) != chess.PAWN]


def mind(v: Verdict, error: str, expected: chess.Move | None) -> str:
    """What went through the student's head, in the second person."""
    b, m = v.board, v.move
    after = b.copy()
    after.push(m)
    piece = chess.piece_name(b.piece_type_at(m.from_square))
    their = lambda s: f"their {chess.piece_name(after.piece_type_at(s))} on {chess.square_name(s)}"  # noqa: E731
    aims = sorted((s for s in after.attacks(m.to_square) & after.occupied_co[after.turn]), key=lambda s: -(after.piece_type_at(s) or 0))
    aim = their(aims[0]) if aims else "their side of the board"
    took = b.piece_type_at(m.to_square)
    prize = f"the {chess.piece_name(took)} on {chess.square_name(m.to_square)}" if took else aim
    reply = v.reply.moves[0] if v.reply.moves else None
    last = b.peek() if b.move_stack else None
    prev = b.copy()
    if last:
        prev.pop()
    last_words = words.say(prev, last) if last else ""
    answer = words.say(after, expected) if expected else "something harmless"
    near = min((s for s in chess.SquareSet(b.occupied_co[not b.turn]) if b.piece_type_at(s) not in (chess.PAWN, chess.KING) and s != (reply.from_square if reply else None)), key=lambda s: chess.square_distance(s, m.to_square), default=None)
    guarded = [s for s in b.attacks(m.from_square) & b.occupied_co[b.turn] if s not in after.attacks(m.to_square) and s != b.king(b.turn)]
    guards = f"your {chess.piece_name(b.piece_type_at(guarded[0]))} on {chess.square_name(guarded[0])}" if guarded else "something"
    return {
        "saw_only_own_attack": f"You were looking at {prize} and at what you could do to it next. What the other side might play did not enter your head.",
        "ignored_last_move": f"Their last move was {last_words}. You noticed it, thought it did nothing, and went on with the move you had already decided on.",
        "moved_the_guard": f"You only thought about where your {piece} was going and what it would do there. That it had been protecting {guards} had slipped your mind.",
        "missed_far_piece": f"You looked at the pieces near the action. {their(reply.from_square)[:1].upper()}{their(reply.from_square)[1:]}, far away, you did not see at all." if reply else "",
        "answered_wrong_threat": f"You were worried about their {chess.piece_name(b.piece_type_at(near))} on {chess.square_name(near)} coming at you, and you moved the {piece} because of that." if near is not None else "",
        "stopped_early": f"You looked ahead: you play this, they answer with {answer}, and there you stopped, because it looked good for you. You did not go on from there.",
        "assumed_reply": f"You were sure they would answer with {answer}, and you already knew what you would do after that. You did not look at other answers.",
        "miscounted_exchange": f"You counted who attacks and who protects {chess.square_name(m.to_square)} and came to the result that you have enough there.",
        "lost_track_of_board": f"You worked out a few moves in your head. In that picture the {piece} was still on {chess.square_name(m.from_square)}, and somewhere along the way you lost track of what stood where.",
        "missed_in_between": f"You took on {chess.square_name(m.to_square)} and took it for granted that they would have to take back. That they could do something else first did not occur to you.",
        "one_move_threat": f"You wanted to threaten {aim}. What happens when they simply answer the threat, you did not think about.",
        "attacked_alone": f"You wanted to get at their king with your {piece} and did not think about which other pieces could help.",
        "traded_without_reason": f"You wanted to swap pieces on {chess.square_name(m.to_square)}, because fewer pieces are easier. Who is better off afterwards, you did not ask.",
        "no_aim": "Nothing much seemed to be going on and you did not know what to do, so you just made some move.",
        "weakened_own_king": f"You pushed the pawn to {chess.square_name(m.to_square)} to gain some space and push them back. What it opens around your own king did not cross your mind.",
        "automatic_recapture": f"They took on {chess.square_name(m.to_square)}, so you took back, straight away. You did not look at anything else.",
        "grabbed_material": f"You saw that you could take {prize} and took it. Why it was standing there for the taking, you did not ask.",
        "first_idea_only": f"The {piece} to {chess.square_name(m.to_square)} was the first move you saw. It looked natural, so you played it without comparing it to anything.",
        "relaxed_when_winning": "You were clearly ahead and felt the game was as good as won, so you did not look closely any more.",
        "rushed_after_setback": "You had just lost something a move or two ago. You were annoyed and still thinking about that, and you did not really look at this move.",
    }[error]


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["say"], "properties": {"say": {"type": "string"}}}
SYSTEM = """You play the part of an adult chess student, about 800 on Lichess, in a conversation with their tutor. Speak only as the student: what a real person would type or say, one or two short sentences, casual. Never describe yourself from the outside, never name a thinking error ("I only looked at my own attack", "I miscalculated", "I rushed"), never use chess notation like Nf3. Do not thank or praise the tutor. Do not invent facts about the board: talk only about what is in your note."""


async def speak(llm: LLM, s: Student, note: str, task: str, talk: list[tuple[str, str]]) -> str:
    lines = "\n".join(f"{'TUTOR' if who == 'maren' else 'YOU'}: {text}" for who, text in talk[-8:])
    out = await llm.json(SYSTEM, f"YOUR NOTE (only you know this):\n{note}\n\nHOW YOU TALK: {MANNERS[s.manner]}\n\nTHE CONVERSATION SO FAR:\n{lines}\n\n{task}", SCHEMA, temperature=0.9, max_tokens=120)
    return " ".join((out or {"say": "hm, not sure"})["say"].split())


def candidates(library: list[dict], error: str, rng: random.Random, used: set[int]) -> list[int]:
    """Mistakes that fit this error, in random order, those nobody else has had first."""
    good = [i for i, x in enumerate(library) if fits(error, x)]
    rng.shuffle(good)
    return sorted(good, key=lambda i: i in used)
