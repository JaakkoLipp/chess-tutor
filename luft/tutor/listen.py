"""The language model's first job: what did the student just say?

It reports observations, small things that can be read off the words. It does not judge the move, the position or the
student; diagnosis.py does that, together with the board and the clock.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from luft.tutor.llm import LLM

INTENTS = {
    "explains": "tells what they were thinking, wanted, planned or expected with their move",
    "no_idea": "says they do not know, had no reason, or cannot see it",
    "answers": "answers the tutor's question about the position: names a move, a threat, a piece, or what went wrong",
    "why_not": "asks about another move or line: why not X, what if I play X, can I play X, what about X",
    "hint": "asks for help or a clue",
    "tell_me": "asks for the answer outright: just tell me, show me, what is the best move",
    "simpler": "does not get the idea and wants an easier example or another explanation",
    "takeback": "wants to take the move back or try again",
    "play_on": "wants to go on with the game, skip this, or move on",
    "question": "asks a general question about chess, openings, rules, a word, their progress, or this app",
    "feeling": "mainly expresses a feeling: frustration, tiredness, joy, boredom",
    "goal": "says what they want to achieve or learn in general",
    "chat": "small talk or a joke",
    "quiet": "wants the tutor to be quiet or talk less",
    "resign": "wants to give up the game",
}
MOODS = ("calm", "curious", "unsure", "frustrated", "tired", "amused", "pleased")

# What a student's explanation can consist of. The names describe the words, not the mistake.
REASONS = {
    "own_idea": "a concrete thing THEY were going for: a capture, a threat, an attack on a certain piece or square, a check, a mate, a fork, winning something",
    "reply": "what the OPPONENT would do, could not do or had to do next, or a sequence of moves (I go, he goes, then I)",
    "count": "counting: attackers against defenders, points, what is even or who ends up ahead after trades",
    "plan": "a general aim without a concrete target: space, activity, development, king safety, trading to make it simpler, attacking on one side of the board, improving a piece, opening or closing lines, a slow regrouping",
    "not_looked": "they did not see, forgot, or never looked at a piece, move or threat of the opponent; or they were only busy with their own side",
    "hurry": "they hardly thought: a reflex, a habit, a glance, a feeling, 'obvious', in a rush, not paying attention, no reason at all",
}

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["reasons", "problem", "mood", "goal", "about_me", "intent"],
    "properties": {
        "reasons": {"type": "array", "maxItems": 3, "description": "the parts of their explanation, the most important first; empty if they explain nothing",
            "items": {"type": "object", "additionalProperties": False, "required": ["quote", "kind"], "properties": {
                "quote": {"type": "string", "description": "the student's exact words"}, "kind": {"type": "string", "enum": list(REASONS)}}}},
        "problem": {"type": "string", "description": "What they now say is wrong, or what the opponent can do to them, close to their words. Empty if none."},
        "mood": {"type": "string", "enum": list(MOODS)},
        "goal": {"type": "string", "description": "a goal they state for their chess in general, in their words. Empty if none."},
        "about_me": {"type": "string", "description": "something lasting about themselves worth remembering (likes, dislikes, time they have, fears). Empty if none."},
        "intent": {"type": "string", "enum": list(INTENTS)},
    },
}

SYSTEM = """You listen for a chess tutor. A student has said something, typed or spoken, often casual, clipped or badly spelled. Fill in the form with what the words show. Quotes are copied exactly from the student. Never quote the situation or the tutor. Do not judge the move, do not solve the position, do not guess beyond the words.

Kinds of reasons:
""" + "\n".join(f"- {k}: {v}" for k, v in REASONS.items()) + """

Intents:
""" + "\n".join(f"- {k}: {v}" for k, v in INTENTS.items()) + """

Examples (student -> reasons; intent):
"i saw his rook and wanted it" -> own_idea "saw his rook and wanted it"; explains
"there was a pawn hanging on b7 so i grabbed it" -> own_idea "a pawn hanging on b7 so i grabbed it"; explains
"he goes there, i go here, and the knight drops" -> reply "he goes there, i go here, and the knight drops"; explains
"i figured he would just castle" -> reply "he would just castle"; explains
"its protected twice so it can't be lost" -> count "its protected twice"; explains
"wanted to get my pieces out" -> plan "wanted to get my pieces out"; explains
"i was thinking about the long diagonal, making the bishop happy" -> plan "making the bishop happy"; explains
"wanted his queen, never noticed the bishop behind it" -> not_looked "never noticed the bishop behind it", own_idea "wanted his queen"; explains
"i was completely in my own world there" -> not_looked "completely in my own world"; explains
"idk just played it" -> hurry "just played it"; no_idea
"it seemed natural" -> hurry "it seemed natural"; explains
"no clue what i should be looking for" -> (no reasons); no_idea
"oh no the queen" after a hint -> (no reasons), problem "the queen"; answers
"can i not just check him first" -> (no reasons); why_not"""


@dataclass
class Heard:
    text: str
    intent: str = "chat"
    reasons: dict[str, str] = field(default_factory=dict)  # kind -> exact words, the most important first
    problem: str = ""
    mood: str = "calm"
    goal: str = ""
    about_me: str = ""
    mentions: list = field(default_factory=list)  # moves found by luft.board.words, not by the model


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace("’", "").replace("'", ""))


def said(quote: str, text: str) -> bool:
    """Is this really a quote? Small slips are fine, invented words are not."""
    q, t = _words(quote), set(_words(text))
    return bool(q) and sum(w in t for w in q) >= 0.75 * len(q)


async def listen(llm: LLM, text: str, context: str) -> Heard:
    """`context` is what the student is reacting to: the tutor's last words and, in a moment, the move in question."""
    form = await llm.json(SYSTEM, f"SITUATION: {context}\n\nTHE STUDENT SAYS: {text}", SCHEMA, temperature=0.0, max_tokens=350)
    if form is None:
        return _by_keywords(text)
    # Everything the diagnosis rests on is a quote, and code checks that the student really said it.
    reasons = {}
    for r in form["reasons"]:
        if said(r["quote"], text):
            reasons.setdefault(r["kind"], r["quote"])
    return Heard(text, form["intent"], reasons, form["problem"], form["mood"], form["goal"], form["about_me"])


# -- without a language model ------------------------------------------------------------------------------------------

_KEYS = (
    ("takeback", ("take it back", "take that back", "takeback", "take back", "undo", "try again")),
    ("play_on", ("play on", "keep playing", "continue", "skip", "move on", "next")),
    ("tell_me", ("tell me", "show me", "best move", "the answer", "solution")),
    ("simpler", ("simpler", "easier", "don't get it", "dont get it", "don't understand", "dont understand")),
    ("hint", ("hint", "help", "clue")),
    ("why_not", ("why not", "why can't", "why cant", "what if", "what about", "can i play", "could i")),
    ("no_idea", ("don't know", "dont know", "no idea", "idk", "dunno", "not sure", "just moved", "just played")),
    ("resign", ("i resign", "give up")),
    ("quiet", ("be quiet", "shut up", "stop talking", "less talking")),
    ("feeling", ("frustrat", "annoy", "stupid", "hate this", "tired", "ugh")),
)


def _by_keywords(text: str) -> Heard:
    low = text.lower().replace("’", "'")
    intent = next((name for name, keys in _KEYS if any(k in low for k in keys)), "explains")
    h = Heard(text, intent=intent)
    if any(k in low for k in ("just moved", "just played", "quick", "didn't think", "didnt think", "no reason", "autopilot", "reflex")):
        h.reasons["hurry"] = text
    if any(k in low for k in ("didn't see", "didnt see", "missed", "forgot", "didn't look", "didnt look")):
        h.reasons["not_looked"] = text
    if any(k in low for k in ("then he", "then she", "then i", "i take", "takes back", "if he", "if she")):
        h.reasons["reply"] = text
    if any(k in low for k in ("ugh", "stupid", "hate", "frustrat", "annoy")):
        h.mood = "frustrated"
    return h
