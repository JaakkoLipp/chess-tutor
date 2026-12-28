"""How Maren must not sound: stock phrases, unearned praise, the same phrase twice.

A person who teaches you every week does not open every sentence the same way. Repetition is measured on templates: piece
names, squares and numbers are blanked out first, so "what does her knight see from c7" and "what does her bishop see from
b4" count as the same phrase.
"""

from __future__ import annotations

import re

STOCK = re.compile(
    r"\b(?:great|good|nice|excellent|solid|fair|interesting|awesome|amazing|wonderful|fantastic|lovely) (?:job|work|move|question|point|try|effort|choice|idea|thinking|catch|eye|start|stuff)\b"
    r"|\bwell (?:done|played|spotted)\b|\b(?:exactly|absolutely|certainly|definitely|precisely|perfect|totally)\b[,.!]"
    r"|\blet'?s (?:take a|have a|dive|explore|break|unpack|dig|walk through|see if|look at)\b|\btake a (?:closer|deep|moment|step|second)\b"
    r"|^\s*(?:remember|okay|ok|alright|all right|ah|oh|hmm|indeed|sure|of course|i see|got it)\b[,.!]"
    r"|\bdon'?t worry\b|\bno worries\b|\bkeep (?:it )?up\b|\byou'?ve got this\b|\bhappens to (?:everyone|all of us|the best)\b|\bwe'?ve all been there\b"
    r"|\bhere'?s the (?:thing|key|catch)\b|\bthe key (?:here )?is\b|\bkeep in mind\b|\bit'?s important to\b|\bat the end of the day\b|\bthink about it\b"
    r"|\bthat'?s (?:a )?(?:great|good|okay|ok|fine|understandable|perfectly)\b|\bi (?:understand|appreciate|hear you|love|like) (?:that|how|your|the|you)\b|\bi hear you\b"
    r"|\bas (?:a|your) (?:tutor|coach|teacher)\b|\bi'?m here to\b|\bfeel free\b|\blet me know\b|\bhappy to\b|\bin chess,|\bgame[- ]changer\b|\bcrucial\b|\bkey takeaway\b"
    r"|\bmakes (?:total |perfect |a lot of )?sense\b|\bsounds like (?:a plan|you)\b|\bput yourself in\b|\bthrough (?:his|her|their) eyes\b",
    re.I | re.M,
)
PRAISE = re.compile(
    r"\b(?:brilliant|excellent|superb|outstanding|impressive|beautiful(?:ly)?|perfect(?:ly)?|bravo|proud|clever|smart|sharp eye|good eye|nicely|well|"
    r"strong move|fine move|good move|best move|only move|you found|that is it|that'?s it|spot on|great|good for you)\b", re.I)
_PRAISE_OK = re.compile(r"\b(?:as well|might as well|well before|how well|very well|well enough|too well)\b", re.I)
_EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿]")
_CONTRAST = re.compile(r"\b(?:is|was|it'?s|that'?s|are)(?:n'?t| not)\b[^.?!]{0,60}[,;—–-]+ ?(?:it'?s|it is|but|that'?s)\b", re.I)

_NOT_THE_FOE = re.compile(r"\b(?:me to (?:do|play|move|answer|reply|take)|my (?:next )?(?:move|reply|turn)|I (?:take|capture|castle|reply)|against me)\b", re.I)

_GUESS = re.compile(r"\b(?:likely|probably|presumably|i (?:guess|suppose|imagine))\b", re.I)

_PIECE = re.compile(r"\b(?:king|queen|rook|bishop|knight|pawn|piece)(s?)\b", re.I)
_SQUARE = re.compile(r"\b[a-h][1-8]\b", re.I)
_NUMBER = re.compile(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I)
_WHO = re.compile(r"\b(?:his|her|their|hers|theirs|he|she|they|him|them|pekka|rosa|tomasz|ines|kwame|birgit|anton|leila|sorin|mei|black|white|the \w+(?=')|\w+'s)\b", re.I)
_WORD = re.compile(r"[a-z<>']+")
_DULL = frozenset((
    "a an and as at be but by can do for from had has have if in is it its me my no not of on one or our so that the then there this to up was we were what when where which who will with would you your <p> <s> <n> <w> "
    # telling what moves on a board takes the same few verbs every time; that is no tic
    "take takes taken go goes move moves moved play plays played check mate back after before still").split())


def template(text: str) -> list[str]:
    """The sentence as words, with pieces, squares, numbers and people blanked out."""
    t = text.replace("’", "'").lower()
    for pattern, blank in ((_SQUARE, "<s>"), (_PIECE, "<p>"), (_NUMBER, "<n>"), (_WHO, "<w>")):
        t = pattern.sub(blank, t)
    return _WORD.findall(t)


def _grams(words: list[str], n: int) -> set[tuple[str, ...]]:
    """Runs of n words that carry some meaning of their own."""
    runs = (tuple(words[i : i + n]) for i in range(len(words) - n + 1))
    return {run for run in runs if sum(w not in _DULL for w in run) >= 2}


def repeats(text: str, recent: list[str]) -> str | None:
    """The phrase this text shares with something Maren said lately (newest first), or None."""
    words = template(text)
    for age, old in enumerate(recent):
        before = template(old)
        if len(words) >= 3 and words[:3] == before[:3] and age < 15 and any(w not in _DULL for w in words[:3]):
            return " ".join(text.split()[:3])
        if len(words) >= 2 and words[:2] == before[:2] and age < 3 and any(not w.startswith("<") for w in words[:2]):
            return " ".join(text.split()[:2])
        shared = _grams(words, 4 if age < 12 else 5) & _grams(before, 4 if age < 12 else 5)
        if shared:
            return " ".join(min(shared)).replace("<p>", "piece").replace("<s>", "square").replace("<n>", "number").replace("<w>", "they")
    return None


def check(text: str, recent: list[str], praise: bool = False, questions: int = 1, words: int = 45) -> list[str]:
    """What is wrong with the sound of this text. Empty means it may be said."""
    out = []
    if m := STOCK.search(text):
        out.append(f'"{m.group(0).strip()}" is a stock phrase')
    if not praise and (m := PRAISE.search(_PRAISE_OK.sub("", text)) or re.match(r"(?:good|fine|nice|lovely|better)\b(?=[.,])", text, re.I)):
        out.append(f'"{m.group(0)}" is praise, and nothing here earned it')
    if "!" in text or _EMOJI.search(text):
        out.append("no exclamation marks and no emoji")
    if text.count("?") > questions:
        out.append("ask at most one question" if questions else "do not ask a question here")
    if len(text.split()) > words:
        out.append(f"too long: say it in at most {words} words")
    if m := _CONTRAST.search(text):
        out.append(f'"{m.group(0)}": say what it is, not what it is not')
    if m := _NOT_THE_FOE.search(text):
        out.append(f'"{m.group(0)}": you are the tutor beside the board, not the opponent')
    if m := _GUESS.search(text):
        out.append(f'"{m.group(0)}": do not guess; say what the facts say or leave it out')
    if phrase := repeats(text, recent):
        out.append(f'you used "{phrase}" recently; open and phrase it differently')
    return out
