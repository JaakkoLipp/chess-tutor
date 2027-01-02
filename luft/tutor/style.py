"""How Maren must not sound: stock phrases, unearned praise, the same phrase twice.

A person who teaches you every week does not open every sentence the same way. Repetition is measured on templates: piece
names, squares and numbers are blanked out first, so "what does her knight see from c7" and "what does her bishop see from
b4" count as the same phrase.
"""

from __future__ import annotations

import re

STOCK = re.compile(
    r"\bcan(?:not| not|'t) see (?:the|your|this|that|any) (?:board|position|game|pieces?)\b|\b(?:as an ai|language model)\b|"
    r"\b(?:great|good|nice|excellent|solid|fair|interesting|awesome|amazing|wonderful|fantastic|lovely) (?:job|work|move|question|point|try|effort|choice|idea|thinking|catch|eye|start|stuff)\b"
    r"|\bwell (?:done|played|spotted)\b|\b(?:exactly|absolutely|certainly|definitely|precisely|perfect|totally)\b[,.!]"
    r"|\blet'?s (?:take a|have a|dive|explore|break|unpack|dig|walk through|see if|look at)\b|\btake a (?:closer|deep|moment|step|second|breath)\b"
    r"|^\s*(?:remember|okay|ok|alright|all right|ah|oh|hmm|indeed|sure|of course|i see|got it)\b[,.!]"
    r"|\btell me more\b|\b(?:it|that) happens\b|\beasy to (?:miss|forget|overlook)\b"
    r"|\bfair enough\b|\bdon'?t worry\b|\bno worries\b|\bkeep (?:it )?up\b|\byou'?ve got this\b|\bhappens to (?:everyone|all of us|the best)\b|\bwe'?ve all been there\b"
    r"|\bhere'?s the (?:thing|key|catch)\b|\bthe key (?:here )?is\b|\bkeep in mind\b|\bit'?s important to\b|\bat the end of the day\b|\bthink about it\b"
    r"|\bthat'?s (?:a )?(?:great|good|okay|ok|fine|understandable|perfectly)\b|\bi (?:understand|appreciate|hear you|love|like) (?:that|how|your|the|you)\b|\bi hear you\b"
    r"|\bas (?:a|your) (?:tutor|coach|teacher)\b|\bi'?m here to\b|\bfeel free\b|\blet me know\b|\bhappy to\b|\bin chess,|\bgame[- ]changer\b|\bcrucial\b|\bkey takeaway\b"
    r"|\b(?:the|my|these|those) facts\b|\bfacts (?:i|we) (?:have|were|was)\b|\bi (?:was|am|have been|wasn'?t) (?:told|given)\b"  # a person at a board does not talk about her instructions
    r"|\ball i (?:have|know|can (?:say|tell|see|offer))\b|\bi (?:can'?t|cannot|can not|am not able to) (?:count|check|see|tell|look|give)\b[^.?!]* (?:for you|from here)\b|\bnothing more[.!]"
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

_FEELS = re.compile(r"\byou(?:'re| are| seem| sound| look| feel| must be| were)(?: to be)? (?:a (?:bit|little) |rather |so |still |very )?(?:annoyed|frustrated|tired|upset|angry|sad|cross|down|impatient|nervous|worried|afraid|scared|disappointed|bored|embarrassed|ashamed|proud)\b", re.I)

# A verdict is a claim like any other, and only facts may hold one: the model cannot see whether a move is bad or a piece is safe.
_WORTH = (r"(?:bad|good|fine|okay|ok|alright|all right|great|nice|strong|weak|safe|harmless|terrible|awful|solid|sound|winning|losing|lost|equal|better|worse|best|worst|dangerous|risky|"
          r"sensible|reasonable|natural|logical|clever|correct|wrong|serious|tragic)")
_JUDGES = re.compile(
    rf"\b(?:not|nothing|never|\w+n't) (?:(?:that|so|too|very|really|all|half|quite|as|exactly) )*({_WORTH}|a disaster|the end of the world)\b"
    r"|\b(?:it|that|this|one|move|position|idea|plan|you|king|queen|rook|bishop|knight|pawn|everything|all)(?:'s|'re| is| are| was| were| looks?| stands?| seems?) "
    rf"(?:(?:a|an|quite|very|really|perfectly|just|still|all|pretty|now|more or less|much|far|little|bit) )*({_WORTH})\b"
    r"|\bno (harm|danger|problem|disaster|tragedy)\b|\b(can live with)\b|\bthe (right|wrong|best|worst|better) (?:move|idea|plan|choice)\b"
    r"|\b(good|bad|better|worse|best|worst|winning|losing|lost|equal|strong|weak) (?:position|game|side|chances|shape|square|spot)\b", re.I)
# Neither can it know what does not matter. "The queens can wait" is a false trail when a queen is what this is about.
_WAVES = re.compile(
    r"\b(?:can|may|could) wait\b|\bforget (?:about )?(?:the|your|that|it|his|her|them|those)\b|\bnever mind\b|\bignore\b|\bleave (?:the|your|that|his|her) \w+ (?:alone|be|out)\b"
    r"|\b(?:is|are) not (?:the|your) (?:point|problem|issue|worry)\b|\b(?:does|do)(?: not|n't) matter\b|\bnot (?:about )?(?:the|your|that|his|her) (?:king|queen|rook|bishop|knight|pawn)s?\b", re.I)

# "Take Leila's rook on f6. Which squares can it reach?" means "look at", but a chess player hears a capture.
_TAKE = re.compile(r"(?:^|[.!?:;,]\s+|\b(?:so|then|now|just|first|and|right|let's)\s+)take (?:the|that|this|his|her|their|your|my|\w+'s) (?:\w+ )?(?:king|queen|rook|bishop|knight|pawn|piece)s?\b", re.I)

# Pictures one remembers. The same one again a few minutes later is a mannerism.
IMAGES = tuple(re.compile(p, re.I) for p in (
    r"\b(?:notebook|pages?|pencil|pen|ink|drawer|margin|paper|underlin\w+|scoresheet|(?:wrote|written|writing|write) (?:it|that|this|you|down)|in (?:the|my) book|on my list)\b",
    r"\b(?:bills?|prices?|pay|paid|debts?|bargain|owe|present)\b", r"\b(?:doors?|holes?|leak\w*|windows?|roof)\b", r"\b(?:coffee|kettle|tea|chair|coat|sleep|eat)\b",
    r"\b(?:walk(?:ed|s)? (?:into|past|home)|crossing|road|village|step back)\b"))


def worn(text: str, recent: list[str]) -> str | None:
    """The image in this text that she has used a short while ago."""
    for image in IMAGES:
        if (m := image.search(text)) and any(image.search(r) for r in recent[:60]):
            return m.group(0)
    return None


_PIECE = re.compile(r"\b(?:king|queen|rook|bishop|knight|pawn|piece)(s?)\b", re.I)
_SQUARE = re.compile(r"\b[a-h][1-8]\b", re.I)
_NUMBER = re.compile(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I)
_WHO = re.compile(r"\b(?:his|her|their|hers|theirs|he|she|they|him|them|pekka|rosa|tomasz|ines|kwame|birgit|anton|leila|sorin|mei|black|white|the \w+(?=')|\w+'s)\b", re.I)
_WORD = re.compile(r"[a-z<>']+")
_DULL = frozenset((
    "a an and as at be but by can do for from had has have if in is it its me my no not of on one or our so that the then there this to up was we were what when where which who will with would you your <p> <s> <n> <w> "
    # telling what moves on a board takes the same few verbs every time; that is no tic
    "take takes taken go goes move moves moved play plays played check mate back after before still also attack attacks hit hits").split())


def nameless(text: str) -> str:
    return _WHO.sub("<w>", text)


_QUOTE = re.compile(r'"[^"]*"')
_A_MOVE = re.compile(r"<p> (?:takes|to) <s>")
_DAY = re.compile(r"\b(?:(?:on )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|yesterday|earlier today|last week|(?:\w+|a few) (?:days|weeks) ago|a week ago|this (?:morning|afternoon|evening))\b", re.I)


def shape(text: str) -> str:
    """The sentence without what changes from one position to the next: people, pieces, squares, moves, days and what somebody has said."""
    for pattern, blank in ((_QUOTE, "<q>"), (_DAY, "<d>"), (_SQUARE, "<s>"), (_PIECE, "<p>"), (_A_MOVE, "<m>"), (_WHO, "<w>")):
        text = pattern.sub(blank, text)
    return text.lower()


def template(text: str) -> list[str]:
    """The sentence as words, with pieces, squares, numbers and people blanked out."""
    t = text.replace("’", "'").lower()
    for pattern, blank in ((_SQUARE, "<s>"), (_PIECE, "<p>"), (_NUMBER, "<n>"), (_WHO, "<w>")):
        t = pattern.sub(blank, t)
    return _WORD.findall(t)


def _grams(words: list[str], n: int, own: int = 2) -> set[tuple[str, ...]]:
    """Runs of n words of which at least `own` carry some meaning."""
    runs = (tuple(words[i : i + n]) for i in range(len(words) - n + 1))
    return {run for run in runs if sum(w not in _DULL for w in run) >= own}


def _phrases(words: list[str], close: bool) -> set[tuple[str, ...]]:
    """What must not come back: four words with some meaning while it is still in the ear, five words for longer."""
    return _grams(words, 4) | _grams(words, 5, 1) if close else _grams(words, 5)


def repeats(text: str, recent: list[str], facts: list[str] = ()) -> str | None:
    """The phrase this text shares with something Maren said lately (newest first), or None.

    Words that come from the facts of this moment are no tic: the same thing on the board is called the same every time.
    """
    words = template(text)
    given = set().union(*(_phrases(template(f), True) for f in facts))
    for age, old in enumerate(recent):
        before = template(old)
        if len(words) >= 3 and words[:3] == before[:3] and age < 15 and any(w not in _DULL for w in words[:3]):
            return " ".join(text.split()[:3])
        if len(words) >= 2 and words[:2] == before[:2] and age < 3 and any(w not in _DULL for w in words[:2]):
            return " ".join(text.split()[:2])
        shared = (_phrases(words, age < 12) & _phrases(before, age < 12)) - given
        if shared:
            return " ".join(min(shared)).replace("<p>", "piece").replace("<s>", "square").replace("<n>", "number").replace("<w>", "they")
    return None


def check(text: str, recent: list[str], praise: bool = False, questions: int = 1, words: int = 45, facts: list[str] = ()) -> list[str]:
    """What is wrong with the sound of this text. Empty means it may be said. `facts`: what this line may restate."""
    out = []
    given = " ".join(facts).lower()
    if m := STOCK.search(text):
        out.append(f'"{m.group(0).strip()}" is a stock phrase')
    if not praise and (m := next((x for x in PRAISE.finditer(_PRAISE_OK.sub("", text)) if x.group(0).lower() not in given), None) or re.match(r"(?:good|fine|nice|lovely|better)\b(?=[.,])", text, re.I)):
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
    if (m := _TAKE.search(text.replace("’", "'"))) and m.group(0).strip(" .,;:!?").lower() not in given:
        out.append(f'"{m.group(0).strip()}" sounds like a capture; say "look at" when you mean that')
    if m := _GUESS.search(text):
        out.append(f'"{m.group(0)}": do not guess; say what the facts say or leave it out')
    if (m := _FEELS.search(text)) and "?" not in text:
        out.append(f'"{m.group(0)}": do not tell them how they feel')
    for sentence in re.split(r"(?<=[.!?;:])\s+", text):
        if sentence.endswith("?"):
            continue
        if not praise and (m := _JUDGES.search(sentence)) and next(filter(None, m.groups())).lower() not in given:
            out.append(f'"{m.group(0)}": you cannot see whether that is so; no verdict that is not in the facts')
        if m := _WAVES.search(sentence):
            out.append(f'"{m.group(0)}": do not tell them what does not matter; you do not know')
    if (image := worn(text, recent)) and image.lower() not in given:
        out.append(f'"{image}": you used that picture a short while ago; say it plainly')
    if phrase := repeats(text, recent, facts):
        out.append(f'you used "{phrase}" recently; open and phrase it differently')
    return out
