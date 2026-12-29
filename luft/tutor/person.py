"""What is said to a person and not to a chess player. "Sorry, I am so stupid" gets an answer before the chess goes on, once."""

from __future__ import annotations

import re

_I_AM = r"\b(?:i'?m|i am|i feel|feeling|such an?)(?: (?:so|just|really|too|very|a|an|being|bit|quite|pretty|kind of|a bit))* "
KINDS = tuple((kind, re.compile(p, re.I)) for kind, p in (
    ("down", _I_AM + r"(?:stupid|dumb|idiot\w*|terrible|hopeless|useless|awful|trash|garbage|bad at (?:this|chess))\b|\b(?:stupid|silly) me\b|\bi suck\b|\bi(?:'ll| will) never (?:get|learn)\b|\bhow (?:dumb|stupid)\b"),
    ("tired", _I_AM + r"(?:tired|exhausted|sleepy|knackered|wiped)\b|\b(?:a |such a )?long day\b|\bcan'?t (?:think|concentrate|focus) (?:any ?more|today|right now)\b|\bbrain (?:is |'s )?(?:fried|dead|off|mush)\b|\bit'?s (?:so |really |very |too |pretty |getting |kind of )*late\b(?! (?:in|for|to)\b)|\bhalf asleep\b|\bneed (?:some |more )?(?:sleep|coffee)\b"),
    ("losing", r"\b(?:i(?:'ve| have)?|already|just) (?:\w+ )?lost (?!track|count|sight|my|the|a|this|that)(?:\w+ ){0,3}(?:games?|matches|times|in a row|today|again)\b|\b(?:two|three|four|five|six|\d) (?:loss(?:es)?|defeats)\b|\blosing streak\b|\bkeep losing(?: (?:games?|today|again|to \w+))?\W*$"),
    ("sore", r"\b(?:annoyed|angry|upset|mad|frustrated|gutted|cross|thinking) (?:about|at|over|because|that)\b[^.?!]{0,30}?\b(?:los(?:t|ing)|dropp(?:ed|ing)|blunder\w*|hanging|giving|gave)\b"),
    ("fed_up", _I_AM + r"(?:annoyed|frustrated|angry|pissed(?: off)?|fed up)\b|^\W*(?:u+gh+|a+r+gh+|damn\w*|ffs|grr+)\b|\bso annoying\b|\bfed up\b|\bi hate (?:this|it|that|chess)\b|\bso done with\b|\bsick of\b"),
    ("sorry", r"\b(?:sorry|apologies)\b(?!\s*[,.]? ?(?:what|\?))"),
    ("thanks", r"\b(?:thanks|thank you|thx)\b"),
    ("joy", r"\bha(?:ha)+\b|\bya+y\b|\bwoo+(?:hoo+)?\b|^\W*yes!+|\bawesome\b|\bthat was (?:so )?(?:fun|cool)\b|\blove (?:it|this)\b"),
))


def mood(text: str) -> str | None:
    """The first thing in these words that is about the person."""
    text = text.replace("\u2019", "'")
    return next((kind for kind, pattern in KINDS if pattern.search(text)), None)
