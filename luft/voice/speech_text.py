"""Written chess text <-> what is said aloud.

`for_speech` prepares a sentence for the voice. `from_speech` tidies what the recogniser heard, and is careful to
leave ordinary English alone: it only rewrites a word when the words around it say "this is about chess".
"""

from __future__ import annotations

import re

PIECES = {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight"}
ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["_", "_", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


def number(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    if n < 1000 or (1100 <= n < 2000 and n % 100 == 0):  # "fifteen hundred", as people say ratings
        rest = n % 100
        return f"{number(n // 100)} hundred" + (f" and {number(rest)}" if rest else "")
    if n < 1_000_000:
        rest = n % 1000
        return f"{number(n // 1000)} thousand" + (f"{' and' if rest < 100 else ''} {number(rest)}" if rest else "")
    return " ".join(ONES[int(d)] for d in str(n))


def ordinal(n: int) -> str:
    head, sep, last = number(n).rpartition("-" if "-" in number(n) else " ")
    last = ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return head + sep + last


# ---------------------------------------------------------------------------------------------- written -> spoken

SAN = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?:(?P<castle>[O0]-[O0](?:-[O0])?)"
    r"|(?P<piece>[KQRBN])?(?P<dis>[a-h]?[1-8]?)(?P<x>x)?(?P<to>[a-h][1-8])(?:=?(?P<promo>[QRBN]))?)"
    r"(?P<check>[+#])?(?:[!?]{1,2})?(?![A-Za-z0-9])"
)
# A number glued to a move ("12.Nf3", "12...Qd7"), which nobody reads aloud.
MOVE_NUMBER = re.compile(r"(?<![\d.])\d{1,2}(?:\.\.\.|\.)\s?(?=(?:[KQRBN][a-h1-8x]|[a-h][1-8x]|O-O))")


def for_speech(text: str, letter_a: str = "A") -> str:
    """Make written chess text sound right.

    `letter_a` is what stands for the file letter "a". An engine that would read "A eight" as the article can pass a
    marker here and substitute the sound itself.
    """
    t = text.replace("’", "'").replace("‘", "'")
    t = re.sub(r"[\"“”«»*_`]+(?![\w])|(?<![\w])[\"“”«»*_`]+|^#+\s*", "", t)  # quotes and markdown, never the "#" of mate
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", t)
    t = re.sub(r"½\s*-\s*½|1/2\s*-\s*1/2", "a draw", t)
    t = MOVE_NUMBER.sub("", t)
    t = re.sub(r"(?<![\w.])(?:\.\.\.|…)\s?(?=(?:[KQRBN]?[a-h1-8]?x?[a-h][1-8]|O-O))", "", t)  # "...Nf6": Black's move
    t = re.sub(r"(?<=[a-h][1-8])[-–](?=[KQRBN]?[a-h][1-8])", " to ", t)
    t = SAN.sub(lambda m: _say_move(m, letter_a), t)
    t = re.sub(r"(?<![A-Za-z'])([a-h])-(file|pawn)(s?)\b", lambda m: f"{_letter(m[1], letter_a)} {m[2]}{m[3]}", t)
    t = _say_numbers(t)
    t = t.replace("...", "…").replace("&", " and ")
    t = re.sub(r"\s+[-–—]\s+|\s*[—–]\s*", " — ", t)
    t = re.sub(r"\s*[(\[]\s*", ", ", t)
    t = re.sub(r"\s*[)\]](?=\s*[.,!?;:])", "", t)
    t = re.sub(r"\s*[)\]]", ",", t)
    t = re.sub(r",(\s*[,.!?;:])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip(" ,")


def _letter(file: str, letter_a: str) -> str:
    return letter_a if file == "a" else file


def _square(square: str, letter_a: str) -> str:
    return " ".join(_letter(c, letter_a) if c.isalpha() else ONES[int(c)] for c in square)


def _say_move(m: re.Match, letter_a: str) -> str:
    before, after = m.string[: m.start()], m.string[m.end():]
    if m["castle"]:
        verb = "castle" if re.search(r"\b(?:to|should|can|could|will|would|must|might|may|not|don't)\s+$", before, re.I) else "castles"
        words = verb + (" long" if len(m["castle"]) == 5 else "")
    else:
        words = [PIECES[m["piece"]]] if m["piece"] else []
        if m["dis"]:
            words.append(_square(m["dis"], letter_a))
        if m["x"]:
            words.append("takes")
        words.append(_square(m["to"], letter_a))
        if m["promo"]:
            words.append(f"promoting to a {PIECES[m['promo']]}")
        words = " ".join(words)
    if m["check"]:
        words += ", check" if m["check"] == "+" else ", checkmate"
        if re.match(r"\s+[a-z]", after):
            words += ","
    if m.start() == 0 or re.search(r"[.!?]\s+$", before):
        words = words[0].upper() + words[1:]
    return words


def _say_numbers(t: str) -> str:
    def score(m: re.Match) -> str:
        a, b = int(m[1]), int(m[2])
        if a > 20 or b > 20:
            return f"{number(a)} to {number(b)}"
        return f"{'nil' if a == 0 else number(a)} {'nil' if b == 0 else number(b)}"

    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"\b(\d+)\s?[-–]\s?(\d+)\b", score, t)
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: f"{number(int(m[1]))} {'oh ' if '0' < m[2] < '10' else ''}{number(int(m[2])) if int(m[2]) else 'o' + chr(39) + 'clock'}", t)
    t = re.sub(r"\b(\d+)\s?\+\s?(\d+)\b", lambda m: f"{number(int(m[1]))} plus {number(int(m[2]))}", t)
    t = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: ordinal(int(m[1])), t)
    t = re.sub(r"\b(\d+)\.(\d+)\b", lambda m: f"{number(int(m[1]))} point {' '.join(ONES[int(d)] for d in m[2])}", t)
    t = re.sub(r"(?<![\w])\+(?=\d)", "plus ", t)
    t = re.sub(r"(?<![\w])-(?=\d)", "minus ", t)
    t = re.sub(r"(\d)\s?%", r"\1 percent", t)
    return re.sub(r"\d+", lambda m: number(int(m[0])), t)


# ----------------------------------------------------------------------------------------------- heard -> written

NUMBER_WORDS = {w: str(i) for i, w in enumerate(ONES[1:9], 1)}
# Words a recogniser writes for a rank or a file letter. Only trusted next to other chess words.
RANK_SOUNDS = {"won": "1", "to": "2", "too": "2", "tree": "3", "free": "3", "for": "4", "fore": "4", "fife": "5", "sex": "6", "ate": "8", "aid": "8"}
FILE_SOUNDS = {"ay": "a", "eh": "a", "hey": "a", "bee": "b", "be": "b", "see": "c", "sea": "c", "cee": "c", "si": "c", "dee": "d", "de": "d", "ee": "e",
               "he": "e", "eff": "f", "ef": "f", "if": "f", "gee": "g", "jee": "g", "ji": "g", "aitch": "h", "age": "h", "ach": "h", "each": "h"}
PIECE_SOUNDS = {
    "knight": ("night", "nite", "nights", "knights", "knife", "nigh"),
    "rook": ("rock", "rooke", "ruck", "brook", "rouk", "roque", "rug", "root", "look", "luke"),
    "bishop": ("bishops", "bishup", "pishop", "bischop"),
    "queen": ("quin", "quine", "queens", "kween"),
    "king": ("keen", "kings", "kin"),
    "pawn": ("porn", "pond", "pon", "bon", "bawn", "paw", "pwn", "pawns", "palm", "pone", "spawn"),
}
SOUND_OF = {heard: piece for piece, sounds in PIECE_SOUNDS.items() for heard in sounds}
PIECE_WORDS = set(PIECES.values()) | {"pawn"}
CHESS_WORDS = PIECE_WORDS | {"check", "checkmate", "mate", "castle", "castles", "castled", "takes", "capture", "captures", "fork", "forks", "forked",
                             "pin", "pinned", "skewer", "attack", "attacks", "loose", "hanging", "defended", "square", "file", "rank", "diagonal", "hint", "blunder"}
# Words that lead up to a square: "on e5", "takes d5", "rook to a1".
BEFORE_SQUARE = PIECE_WORDS | {"takes", "take", "took", "to", "on", "from", "at", "onto", "play", "played", "move", "moved", "and", "or", "then", "square", "x"}
# Words that can follow a finished move, so a sound-alike before them really was a rank.
AFTER_SQUARE = {"", "to", "takes", "check", "checkmate", "and", "or", "then", "instead", "because", "but", "so", "first", "next", "now", "with",
                "is", "was", "mate", "again", "please", "too", "square", "pawn", "knight", "bishop", "rook", "queen", "king"}
OWNERS = {"my", "your", "his", "her", "their", "the", "a", "that", "this", "which", "other"}

TOKEN = re.compile(r"[A-Za-z]+(?:'[a-z]+)?|\d+|\S")


def from_speech(text: str) -> str:
    """Repair the usual recognition slips of spoken chess, and write squares as "f3"."""
    t = text.replace("’", "'")
    t = _written_moves(t)
    words = [[w, m.start(), m.end()] for m in TOKEN.finditer(t) for w in [m[0]]]
    low = [w[0].lower() for w in words]
    chessy = any(w in CHESS_WORDS or re.fullmatch(r"[a-h][1-8]", w) for w in low) or bool(
        re.search(r"\b[a-h]\s+(?:one|two|three|four|five|six|seven|eight)\b", t, re.I)) or len(low) <= 4
    out: list[str] = []
    gaps: list[str] = []
    i, last_end = 0, 0
    while i < len(words):
        word, start, end = words[i]
        new, used = word, 1
        square = _square_at(low, i, out, chessy)
        if square:
            new, used = square
        elif chessy and low[i] in SOUND_OF and _is_piece(low, i, out):
            new = SOUND_OF[low[i]] + ("s" if low[i].endswith("s") else "")
        elif low[i] in ("check", "cheque", "chick", "czech") and _next(low, i) in ("mate", "made", "might", "meat", "mates"):
            new, used = "checkmate", 2
        elif low[i] in ("cheque", "chick", "czech") and chessy:
            new = "check"
        elif low[i] in ("tax", "text", "tags", "takis") and out and out[-1].lower() in PIECE_WORDS:
            new = "takes"
        elif chessy and low[i] in ("folk", "folks", "forks") and _next(low, i) in ("my", "your", "his", "her", "the", "both", "me"):
            new = "forks" if low[i] != "folk" else "fork"
        gaps.append(t[last_end:start])
        out.append(new)
        last_end = words[i + used - 1][2]
        i += used
    return "".join(g + w for g, w in zip(gaps, out, strict=True)) + t[last_end:]


def _written_moves(t: str) -> str:
    """Recognisers often write "Nf3", "E-4" or "A one": bring them to one shape."""
    def move(m: re.Match) -> str:
        return for_move(m["piece"], m["dis"], m["x"], m["to"])

    t = re.sub(r"(?<![A-Za-z0-9])(?P<piece>[KQRBN])(?P<dis>[a-h]?[1-8]?)(?P<x>x)?(?P<to>[a-h][1-8])(?![A-Za-z0-9])", move, t)
    t = re.sub(r"(?<![A-Za-z0-9'])([A-Ha-h])[-.]?([1-8])(?![A-Za-z0-9])", lambda m: m[1].lower() + m[2], t)
    t = re.sub(r"(?<![A-Za-z0-9'])([B-Hb-h])[- .](?=[1-8](?![A-Za-z0-9]|\.\d))", lambda m: m[1].lower(), t)
    t = re.sub(r"\b([a-h][1-8])x(?=[a-h][1-8])", r"\1 takes ", t)
    return re.sub(r"(?<![A-Za-z0-9])(?:O-O-O|0-0-0)(?![A-Za-z0-9])", "castle long", re.sub(r"(?<![A-Za-z0-9-])(?:O-O|0-0)(?![A-Za-z0-9-])", "castle", t))


def for_move(piece: str, dis: str, x: str | None, to: str) -> str:
    return " ".join(p for p in (PIECES[piece], dis, "takes" if x else "", to) if p)


def _next(low: list[str], i: int, step: int = 1) -> str:
    j = i + step
    return low[j] if j < len(low) and low[j][0].isalnum() else ""


def _square_at(low: list[str], i: int, out: list[str], chessy: bool) -> tuple[str, int] | None:
    """A square spread over two words ("f three", "see six"), or swallowed into one ("before")."""
    if not chessy:
        return None
    w, nxt, after = low[i], _next(low, i), _next(low, i, 2)
    prev = out[-1].lower() if out else ""
    led = prev in BEFORE_SQUARE
    closed = after in AFTER_SQUARE
    if w == "before" and not out and nxt == "to":  # "before to attack" is not English
        return "b4", 1
    if w == "before" and prev in PIECE_WORDS and closed and nxt != "you":
        return "b4", 1
    letter = w if len(w) == 1 and w in "abcdefgh" else FILE_SOUNDS.get(w)
    rank = nxt if nxt in "12345678" and len(nxt) == 1 else NUMBER_WORDS.get(nxt)
    heard = rank is None
    if heard:
        rank = RANK_SOUNDS.get(nxt)
    if not letter or not rank:
        return None
    if len(w) == 1 and w != "a" and not heard:
        return letter + rank, 2
    # From here on one half is an ordinary English word, so the company it keeps decides.
    if heard and (len(w) != 1 or w == "a") and not (prev in PIECE_WORDS | {"takes"} and closed):
        return None
    if heard and not (closed and (led or not prev)):
        return None
    if not heard and w == "a" and not (led and (closed or prev in PIECE_WORDS | {"takes"})):
        return None
    if not heard and len(w) > 1 and not (closed and (led or not prev or prev in {"not", "is", "about", "my", "the"})):
        return None
    return letter + rank, 2


def _is_piece(low: list[str], i: int, out: list[str]) -> bool:
    """Is this sound-alike really a piece? "last night" and "a rock concert" must survive."""
    nxt, after = _next(low, i), _next(low, i, 2)
    prev = out[-1].lower() if out else ""
    rest = [_next(low, i, k) for k in (1, 2, 3)]

    def squareish(a: str, b: str) -> bool:
        return bool(re.fullmatch(r"[a-h][1-8]", a)) or (len(a) == 1 and a in "abcdefgh" or a in FILE_SOUNDS) and (b in NUMBER_WORDS or b in "12345678" and b != "")

    if squareish(nxt, after) or (prev == "the" and len(out) > 1 and out[-2].lower() in ("move", "moved", "take", "attack")):
        return True
    if len(nxt) == 1 and nxt in "abcdefgh" and after in ("to", "takes") and squareish(rest[2], _next(low, i, 4)):
        return True  # "knight b to d2"
    if nxt in ("takes", "to", "on", "from", "x") and (squareish(after, rest[2]) or after in PIECE_WORDS or after in ("my", "your", "his", "her", "the")):
        return nxt == "takes" or squareish(after, rest[2])
    if low[i] in ("night", "nights", "knights", "pawns", "queens", "kings", "bishops", "porn", "pond", "pishop", "bawn"):
        owned = prev in ("my", "your", "his", "her", "their") and any(w in CHESS_WORDS for w in low)
        return owned or prev == "takes" or any(w in PIECE_WORDS for w in (prev, nxt, after))
    return prev == "takes" or (prev in ("my", "your", "his", "her") and low[i] in ("rock", "keen", "quin") and nxt in ("", "and", "is", "on", "takes"))
