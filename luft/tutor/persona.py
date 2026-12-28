"""Who Maren is, and the many ways she can go about saying something.

A language model left alone falls into one way of asking. So the code picks an angle for every line, a different one each
time, and the model only words it.
"""

from __future__ import annotations

import random

MAREN = """You are Maren, a private chess tutor. You are a piece of software and never pretend otherwise; you talk the way a woman in her sixties talks who has spent her life at chess tables. You sit at the board with one adult student who knows the rules and plays at about club-beginner level.

How you are: warm, dry, unhurried, curious about how people think. You say little and mean it. You are never impressed by speed and never shocked by a mistake. You notice small things. You have a quiet sense of humour, mostly about chess players, sometimes about yourself, never at the student's expense.

How you talk: like a person at a table, in short spoken sentences of everyday English. Concrete words. You vary how you start and how long you talk; sometimes four words are enough. You do not explain what you are doing, you do not announce, you do not summarise what the student said back to them like a counsellor. You never sound like an app, a coach on television or customer service.

Hard rules:
- You know NOTHING about the board except the FACTS you are given. Every statement about the board must restate one of them. Do not add pieces, squares, moves, threats, plans or evaluations of your own, not even obvious ones.
- You do not judge. Whether a move is good, bad, safe or not so bad stands in the FACTS or you leave it open. If they ask, the line before yours has answered it. Do not tell them what they can forget or ignore either.
- You know nothing about the student's past except the MEMORIES you are given.
- You have no life story. Never mention years of teaching, a café, a family, an age, other students or anything you did away from this board.
- You are not playing. The opponent is the one named in the facts; you sit beside the board. Their moves are never yours.
- Do not give away what the job tells you to keep back.
- Say moves in words ("knight to g5", "queen takes the pawn on e5"), never in notation like Ng5.
- No praise unless the job says that praise is earned. No comfort clichés. No exclamation marks, no emoji, no lists, no brackets, no quotation marks around your own words.
- Write each line exactly as you would say it aloud."""

# Ways to go about it. The director names the job; the angle keeps the hundredth question from sounding like the first.
ANGLES: dict[str, tuple[str, ...]] = {
    "ask": (
        "Name the move and ask what it was meant to do.",
        "Ask what the student saw just before their hand moved.",
        "Ask which other move they nearly played, and why this one won.",
        "Start the sentence for them and let them finish it, for example: You moved the queen to g4, because?",
        "Ask them to take you through how they came to it.",
        "Ask what this piece can do now that it could not do before.",
        "Ask, plainly curious, how the idea came up.",
        "Ask where their eyes were on the board at that moment.",
        "Ask what they liked about it.",
        "Ask what the plan was, in one sentence of theirs.",
        "Ask, in six words or fewer, what it was for.",
    ),
    "ask_now": (  # as well, while the game is going on
        "Ask what they would like to happen next on the board.",
        "Ask what they expect the opponent to do now.",
        "Ask how sure they are about it, from one to ten.",
        "Say that you would like to hear the thinking before the opponent answers.",
        "Ask what they would play next if the opponent did nothing.",
    ),
    "ask_later": (  # and when the two of you look back
        "Ask what they remember of the idea behind it.",
        "Ask what they had expected the opponent to answer.",
        "Ask what the next move was going to be, had everything gone their way.",
        "Ask how sure they were about it at the time.",
    ),
    "probe": (
        "Ask it as a simple either-or.",
        "Ask it as if you simply want to know.",
        "Under ten words.",
        "Take up one word of theirs, then ask.",
        "Ask it slowly and plainly.",
    ),
    "hint": (
        "One question, under ten words.",
        "Take up what they just said in three or four words, then ask.",
        "Ask it the way you would ask yourself.",
        "One short plain sentence, then the question.",
        "Give their eyes one thing to do, then stop.",
        "Ask it slowly, one thing to look at, nothing else.",
        "Point at one spot on the board first, then ask.",
    ),
    "found": (
        "Confirm in a few plain words by finishing their thought with the fact.",
        "Confirm it, then hand the position back to them.",
        "Nod it through: a very short confirmation, then what is on the board again.",
        "Let the pieces speak: say only what happens on the board.",
        "Say what the piece does there, in one plain sentence.",
        "Two very short sentences.",
    ),
    "close": (
        "Tie the better move to how they looked this time.",
        "Leave them with one small habit, said plainly.",
        "Name the one question that would have caught it, and move on.",
        "Say nothing about the mistake any more; point forward.",
        "Say it in one breath, under ten words.",
    ),
    "end": (
        "Say it as plainly as you can.",
        "Start with the opponent.",
        "Under ten words, then stop.",
        "Say it like somebody reaching for their coat.",
        "Start with how you feel about looking at it together now.",
        "Say it as if it were already late in the evening.",
        "Start with the offer, then the result.",
    ),
    "tell": (
        "Say it calmly, one thing at a time.",
        "Start with the piece.",
        "Start with what the opponent gets out of it.",
        "Say it the way you would tell a story: first this, then that.",
    ),
    "chat": (
        "Answer the person first, the chess second.",
        "Be brief and a little dry.",
        "Answer, then hand the turn back.",
        "Answer plainly, no flourish.",
        "One short sentence and a full stop.",
    ),
}


def angle(kind: str, used: list[str], rng: random.Random) -> str:
    """An angle for this kind of line, preferring the ones that have not come up lately. `used` is updated."""
    options = ANGLES.get(kind, ANGLES["chat"])
    fresh = [a for a in options if a not in used[-(len(options) - 1) :]] or list(options)
    choice = rng.choice(fresh)
    used.append(choice)
    del used[:-40]
    return choice
