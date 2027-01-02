"""Moves to words, and words to moves.

Everything the tutor says about a move is phrased by `say`, `piece_at` and `trade`, so a move always sounds the same and
a voice can read it. Everything the student says about one is understood by `read_moves`, however it was typed or heard.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

import chess

from luft.board.model import MATE_GAIN, Line, Names

# ---------------------------------------------------------------- small words

_ONES = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
         "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def number(n: int) -> str:
    """4 -> 'four', 0 -> 'no' (as in "no pawns"). Digits from a hundred up."""
    if n < 0 or n > 99:
        return str(n)
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else "")


def join(items: Iterable[str], word: str = "and") -> str:
    """'a, b and c'."""
    items = list(items)
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} {word} {items[-1]}"


# ---------------------------------------------------------------- pieces and moves in words


def piece_at(board: chess.Board, square: chess.Square, names: Names | None = None) -> str:
    """'your knight on g5', 'Rosa's queen on d8', or 'the white knight on g5' when nobody has a name."""
    piece = board.piece_at(square)
    if piece is None:
        raise ValueError(f"there is no piece on {chess.square_name(square)}")
    owner = names.owner(piece.color) if names else f"the {chess.COLOR_NAMES[piece.color]}"
    return f"{owner} {chess.piece_name(piece.piece_type)} on {chess.square_name(square)}"


def _on_move(board: chess.Board, colour: chess.Color) -> chess.Board:
    """The same position with `colour` to move."""
    if board.turn == colour:
        return board
    board = board.copy(stack=False)
    board.turn, board.ep_square = colour, None
    return board


def say(board: chess.Board, move: chess.Move, names: Names | None = None) -> str:
    """A move the way people say it: 'knight takes c7, check', 'castles kingside', 'pawn to e8, becoming a queen, mate'.

    With names: "Rosa's knight takes c7". When two like pieces could go there: 'the knight on b1 to d2'.
    """
    piece = board.piece_at(move.from_square)
    if piece is None:
        raise ValueError(f"there is no piece on {chess.square_name(move.from_square)}")
    board = _on_move(board, piece.color)
    after = board.copy(stack=False)
    after.push(move)
    end = ", mate" if after.is_checkmate() else ", check" if after.is_check() else ""
    if board.is_castling(move):
        side = "kingside" if board.is_kingside_castling(move) else "queenside"
        who = "" if names is None else "you " if piece.color == names.you else f"{names.foe} "
        return f"{who}{'castle' if who == 'you ' else 'castles'} {side}{end}"
    name, target = chess.piece_name(piece.piece_type), chess.square_name(move.to_square)
    twins = {m.from_square for m in board.generate_legal_moves(board.pieces_mask(piece.piece_type, piece.color), chess.BB_SQUARES[move.to_square])}
    owner = f"{names.owner(piece.color)} " if names else ""
    if len(twins | {move.from_square}) > 1:
        name, owner = f"{name} on {chess.square_name(move.from_square)}", owner or "the "
    how = "takes" if board.is_capture(move) else "goes to" if names and move.promotion else "to"
    passing = " en passant" if board.is_en_passant(move) else ""
    crown = f"{' and becomes' if names else ', becoming'} a {chess.piece_name(move.promotion)}" if move.promotion else ""  # with an owner it is a sentence
    return f"{owner}{name} {how} {target}{passing}{crown}{end}"


# ---------------------------------------------------------------- material in words

_WORTH = {1: "a pawn", 2: "two pawns", 3: "a piece", 4: "a piece and a pawn", 5: "a whole rook", 6: "two pieces",
          7: "a rook and two pawns", 8: "a rook and a piece", 9: "a whole queen"}
_RANKING = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)


def material(n: int) -> str:
    """What `n` pawns' worth amounts to. Only the size is known here; use `trade` to say what was really taken."""
    n = abs(n)
    if n >= MATE_GAIN:
        return "the game"
    return _WORTH.get(n) or ("nothing" if n == 0 else "more than a queen")


def _haul(pieces: Counter) -> list[str]:
    out = []
    for kind in _RANKING:
        n, name = pieces[kind], chess.piece_name(kind)
        if n:
            out.append(f"a {name}" if n == 1 else f"{number(n)} {name}s")
    return out


def trade(board: chess.Board, line: Line | Sequence[chess.Move]) -> str:
    """What the side to move takes in this line, and what it gives up for it: 'a knight for a pawn', 'a whole rook'.

    Like pieces cancel out, so a queen trade that wins a pawn is 'a pawn'. Mate is 'the game'. The line has to end where
    the captures end, otherwise the balance is not the real one.
    """
    end = board.copy(stack=False)
    for move in getattr(line, "moves", line):
        end.push(move)
    if end.is_checkmate():
        return "the game"

    def lost(colour: chess.Color) -> Counter:
        return Counter({k: len(board.pieces(k, colour)) - len(end.pieces(k, colour)) for k in _RANKING})

    # A pawn that became a queen shows up as minus one queen lost: that is a gain for its owner, and the pawn is no loss.
    gets, gives = lost(not board.turn), lost(board.turn)
    fresh = {side: Counter({k: -n for k, n in balance.items() if n < 0}) for side, balance in (("me", gives), ("them", gets))}
    for balance, new in ((gives, fresh["me"]), (gets, fresh["them"])):
        balance[chess.PAWN] -= sum(new.values())
    gets, gives = +gets, +gives
    same = gets & gives
    traded = bool(same)
    gets, gives = gets - same, gives - same

    got, gave = _haul(gets), _haul(gives)
    got += [f"a new {chess.piece_name(k)}" for k in fresh["me"].elements()]
    gave += [f"a new {chess.piece_name(k)}" for k in fresh["them"].elements()]
    if not got and not gave:
        return "an even trade" if traded else "nothing"
    if not gave and got in (["a rook"], ["a queen"]):
        return got[0].replace("a ", "a whole ")
    return (join(got) or "nothing") + (f" for {join(gave)}" if gave else "")


# ---------------------------------------------------------------- repairing what typing and speech recognition did to it


@dataclass(frozen=True)
class Word:
    """One word, number or sign: repaired, in lower case, with its place in the original text."""

    text: str
    start: int
    end: int


def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


_SQUARE = re.compile(r"[a-h][1-8]")
_SAN = re.compile(r"(?P<kind>[kqrbn])?(?P<file>[a-h])?(?P<rank>[1-8])?(?P<x>[x:-])?(?P<to>[a-h][1-8])=?(?P<crown>[qrbn])?(?P<end>[+#])?")
_WORDS = re.compile(r"""(?<![\w-])(?:[o0]-[o0](?:-[o0])?|[kqrbn]?[a-h]?[1-8]?[x:-]?[a-h][1-8](?:=?[qrbn])?)[+\#]?(?![\w-])
                        |[^\W\d_]+(?:['’][a-z]+)?|\d+|\S""", re.I | re.X)

# How the letter and the digit of a square get written down when they are heard. Most of these are ordinary words too, so
# only plain letters with plain digits are taken at face value; everything else needs chess around it.
_LETTERS = {w: k for k, v in {"a": "a ay eh", "b": "b be bee", "c": "c see sea cee", "d": "d dee", "e": "e ee",
                              "f": "f ef eff", "g": "g gee jee", "h": "h aitch haitch age"}.items() for w in v.split()}
_DIGITS = {w: k for k, v in {"1": "1 one won", "2": "2 two to too", "3": "3 three tree free", "4": "4 four for fore",
                             "5": "5 five fife", "6": "6 six sicks", "7": "7 seven", "8": "8 eight ate"}.items() for w in v.split()}
_SURE_LETTERS, _SURE_DIGITS = _set("b c d e f g h"), _set("1 2 3 4 5 6 7 8 one two three four five six seven eight")

_KINDS = {"pawn": chess.PAWN, "knight": chess.KNIGHT, "horse": chess.KNIGHT, "bishop": chess.BISHOP, "rook": chess.ROOK,
          "tower": chess.ROOK, "queen": chess.QUEEN, "king": chess.KING}
_KINDS |= {f"{w}s": k for w, k in _KINDS.items()}
_TAKES = _set("""take takes took taking taken x capture captures captured capturing grab grabs grabbed grabbing snatch snatches eat eats eating
    kill kills killed recapture recaptures recaptured recapturing retake retakes retook""")
_GOES = _set("""go goes going went move moves moved moving play plays played playing put puts putting push pushes pushed pushing bring brings brought
    bringing develop develops developed developing jump jumps jumped jumping hop hops slide slides swing swings drop drops land lands step steps
    retreat retreats retreating advance advances come comes came run runs place shift return returns get gets sac sacrifice""")
_TAKE_HEARD = _set("tax tex text tags ticks")
_CHECKS, _MATES = _set("check checks checking"), _set("mate mates mating checkmate checkmates")
_PLACES = _set("to on from onto into at")
_MINE, _THEIRS = _set("my mine our"), _set("his her their opponent's opponents")
_ME, _FOE = _set("i i'm i'd i'll i've we we'd me"), _set("he she they him them he's she's they're he'd she'd they'd he'll she'll they'll opponent")

_REAL = _set("pan paw paws pain kin kings king cast hen hens quee tales check rookie roo roos night nights sheck cheek") | set(_KINDS)


def _slips(word: str) -> set[str]:
    """A letter dropped, doubled, or swapped with its neighbour."""
    out = {word[:i] + word[i + 1:] for i in range(1, len(word))} | {word[: i + 1] + word[i:] for i in range(len(word))}
    return out | {word[:i] + word[i + 1] + word[i] + word[i + 2:] for i in range(len(word) - 1)}


_TYPOS = {t: w for w in ("bishops", "rooks", "queens", "pawns", "knights", "castles", "bishop", "rook", "queen", "pawn", "knight", "castle", "castling", "check", "takes")
          for t in _slips(w) if len(t) > 2 and t not in _REAL}
_TYPOS |= {"nite": "knight", "knoght": "knight", "nigth": "knight", "kngiht": "knight", "bishup": "bishop", "bischop": "bishop", "biship": "bishop", "bishob": "bishop",
           "quin": "queen", "qween": "queen", "kween": "queen", "kign": "king", "knig": "king", "cheque": "check", "czech": "check", "chekmate": "checkmate",
           "casteling": "castling"}
for _w in ("castle", "take", "check"):
    _TYPOS.pop(_w, None)

# Heard instead of a piece, but words of their own: the neighbours decide.
_HEARD = {"night": "knight", "nights": "knights", "rock": "rook", "rocks": "rooks", "brook": "rook", "prawn": "pawn", "prawns": "pawns",
          "porn": "pawn", "pond": "pawn", "pone": "pawn"}
_BEFORE_NIGHT = _set("at last all every good per one late tonight friday saturday sunday monday tuesday wednesday thursday whole long")
_AFTER_NIGHT = _set("before after shift shifts out owl time mode off solid bottom")
_ACTIONS = _TAKES | _set("""with trade trades swap exchange lose loses lost move moved attack attacks attacked defend defends protect protects pin pins
    pinned fork forks hit hits win wins won threaten threatens save sacrifice sacrificed hang hangs hung develop put bring play guard guards""")
_STATES = _set("attacked pinned hanging defended protected loose trapped take takes go move jump undefended stuck lost gone free")
_GOES_ON = _TAKES | _MATES | _PLACES | _set("""check and or but then with because so is was if would could can instead maybe right i he she they it which
    that now first again there followed when looks looked seemed seems threatening attacking attacks hits hitting forks forking pins as wins winning since""")
_LEADS_IN = _set("um uh erm hmm so well maybe perhaps then and or play plays played push ok okay yes no about what try go")


def _square_at(words: list[Word], i: int) -> tuple[int, str, bool] | None:
    """(how many words, square, taken at face value?) when a square starts at word i."""
    if i >= len(words):
        return None
    first = words[i].text
    if _SQUARE.fullmatch(first):
        return 1, first, True
    j = i + 2 if i + 1 < len(words) and words[i + 1].text == "-" else i + 1
    if first not in _LETTERS or j >= len(words) or words[j].text not in _DIGITS:
        return None
    return j - i + 1, _LETTERS[first] + _DIGITS[words[j].text], first in _SURE_LETTERS and words[j].text in _SURE_DIGITS


def _is_piece(words: list[Word], i: int, chess_talk: bool) -> bool:
    """Is this 'night' a knight, this 'rock' a rook?"""
    def at(j: int) -> str:
        return words[j].text if 0 <= j < len(words) else ""

    after = at(i + 1)
    if after in _TAKES | _TAKE_HEARD or after in _CHECKS or after in _KINDS or _square_at(words, i + 1) or (after in _PLACES and _square_at(words, i + 2)):
        return True
    if at(i - 1) in _BEFORE_NIGHT or after in _AFTER_NIGHT or (after == "and" and at(i + 2) in ("day", "roll")):
        return False
    if words[i].text not in ("night", "nights"):
        return chess_talk
    j = i - 1
    while at(j) in _MINE | _THEIRS | _set("the a other your that this white's black's"):
        j -= 1
    state = after in _set("is was are were can could would will gets got") and any(at(k) in _STATES for k in range(i + 2, i + 5))
    return state or (chess_talk and j < i - 1 and at(j) in _ACTIONS)


def _wants_square(words: list[Word], i: int, used: int) -> bool:
    """'bishop see for' is c4, 'I want to see four moves' is not."""
    def at(j: int) -> str:
        return words[j].text if 0 <= j < len(words) else ""

    def chess_word(w: str) -> bool:
        return w in _KINDS or w in _TAKES or w in _GOES or w == "back" or bool(_SQUARE.fullmatch(w)) or w in _SURE_LETTERS

    before, after = at(i - 1), at(i + used)
    led = chess_word(before) or (before in _PLACES and chess_word(at(i - 2))) or all(w.text in _LEADS_IN for w in words[:i])
    return led and (not after or not after[0].isalnum() or after in _GOES_ON)


_IDIOM = re.compile(r"\W+(?:(?:good|better|more|some|any|no|a|an|the|my|your|his|her|their|quick|closer|second|another|long|good|little|whole) )*"
                    r"(?:care|time|look|moment|minute|second|break|breath|while|step back|notes?|into account|it (?:easy|slow|slowly)|for granted|too long|so long|part in|place|turns)\b", re.I)


# "The queen, to h5, that's check": a pause for breath, and still one move. Blanks, so that every word keeps its place.
_BREATH = re.compile(r"(\b(?:king|queen|rook|bishop|knight|horse|pawn))([\s,.\u2026\u2013\u2014-]*[,.\u2026\u2013\u2014][\s,.\u2026\u2013\u2014-]*)(?=(?:to|takes) [a-h][1-8]\b)", re.I)


def _read(text: str) -> list[Word]:
    text = _BREATH.sub(lambda m: m[1] + " " * len(m[2]), text)
    words = [Word(m.group().lower().replace("’", "'"), m.start(), m.end()) for m in _WORDS.finditer(text)]
    chess_talk = any(w.text in _KINDS or w.text in _TAKES or w.text in _CHECKS or _SQUARE.fullmatch(w.text) for w in words)

    pieces: list[Word] = []
    i = 0
    while i < len(words):
        w, used = words[i].text, 1
        gap = 2 if i + 1 < len(words) and words[i + 1].text == "-" else 1  # "king-side"
        beyond = words[i + gap].text if i + gap < len(words) else ""
        if w in ("king", "queen", "kings", "queens") and beyond in ("side", "sides"):
            w, used = w.rstrip("s") + "side", gap + 1
        elif w == "check" and beyond == "mate":
            w, used = "checkmate", gap + 1
        elif w in ("en", "on", "in", "un", "an", "and") and beyond in ("passant", "pasant", "passent", "peasant", "croissant"):
            w, used = "en passant", gap + 1
        elif w in _TAKES and _IDIOM.match(text, words[i].end):  # "the pawn's taken care of", "I take my time with the queen"
            w = "-"
        elif w in _TAKE_HEARD and pieces and pieces[-1].text in _KINDS and _square_at(words, i + 1):
            w = "takes"
        elif w in _HEARD and _is_piece(words, i, chess_talk):
            w = _HEARD[w]
        else:
            w = _TYPOS.get(w, w)
        pieces.append(Word(w, words[i].start, words[i + used - 1].end))
        i += used

    out: list[Word] = []
    i = 0
    while i < len(pieces):
        found = _square_at(pieces, i)
        if found and found[0] > 1 and (found[2] or _wants_square(pieces, i, found[0])):
            out.append(Word(found[1], pieces[i].start, pieces[i + found[0] - 1].end))
            i += found[0]
        else:
            out.append(pieces[i])
            i += 1
    return out


def normalise(text: str) -> str:
    """Repair chess words without touching ordinary English: 'night takes e five' -> 'knight takes e5', 'at night I play' stays."""
    out, last = [], 0
    for w in _read(text):
        raw = text[w.start:w.end]
        new = raw if raw.lower().replace("’", "'") == w.text else w.text
        out += [text[last:w.start], new[0].upper() + new[1:] if raw[0].isupper() and not _SQUARE.fullmatch(new) else new]
        last = w.end
    return "".join(out) + text[last:]


# ---------------------------------------------------------------- pieces and squares the student talks about


@dataclass(frozen=True)
class Spoken:
    """A piece somebody mentions: 'my rook', 'his queen on h4', 'the f pawn'."""

    span: tuple[int, int]
    kind: chess.PieceType
    whose: str  # "me", "foe", "white", "black", or "" when nothing says so
    where: chess.Bitboard  # the squares it may stand on, going by the words alone
    squares: tuple[chess.Square, ...] = ()  # where it can be on the board, filled in by read_pieces


_ARTICLES = _set("the a an this that these those other your one of light dark squared square colored coloured -")
_LIGHT, _DARK = chess.BB_LIGHT_SQUARES, chess.BB_DARK_SQUARES
_MIDDLE = chess.BB_CENTER  # "the pawn in the middle"
_KINGSIDE = chess.BB_FILE_E | chess.BB_FILE_F | chess.BB_FILE_G | chess.BB_FILE_H


def _noun(words: list[Word], i: int, foe: str) -> tuple[int, Spoken] | None:
    """The piece that is described from word i on, and the index of the first word after it."""
    def at(j: int) -> str:
        return words[j].text if j < len(words) else ""

    start, whose, where = i, "", chess.BB_ALL
    while True:
        w = at(i)
        if w in _MINE:
            whose = "me"
        elif w in _THEIRS or (foe and w == f"{foe}'s"):
            whose = "foe"
        elif w in ("white", "black", "white's", "black's") and at(i + 1) not in ("squared", "square"):
            whose = w[:5]
        elif w in ("light", "white"):
            where &= _LIGHT
        elif w in ("dark", "black"):
            where &= _DARK
        elif w in ("middle", "central", "centre", "center") and at(i + 1) in _KINDS:
            where &= _MIDDLE
        elif w in ("kingside", "king's", "queenside", "queen's") and at(i + 1) in _KINDS:
            where &= _KINGSIDE if w[0] == "k" else ~_KINGSIDE
        elif _SQUARE.fullmatch(w) and at(i + 1) in _KINDS:
            where &= chess.BB_SQUARES[chess.parse_square(w)]
        elif len(w) == 1 and w in "abcdefgh" and at(i + (2 if at(i + 1) == "-" else 1)) in ("pawn", "pawns", "rook") and (w != "a" or i > start or at(i + 1) == "-"):
            where &= chess.BB_FILES["abcdefgh".index(w)]
        elif w not in _ARTICLES and not (w == "own" and whose):
            break
        i += 1
    word = at(i) if at(i) in _KINDS else at(i).removesuffix("'s")  # "his bishop's on the long diagonal"
    if word not in _KINDS:
        return None
    kind, end = _KINDS[word], i + 1
    if _SQUARE.fullmatch(at(i + 2)) and at(i + 1) in ("on", "at", "from", "in"):
        where &= chess.BB_SQUARES[chess.parse_square(at(i + 2))]
        end = i + 3
    elif _SQUARE.fullmatch(at(i + 1)) and (at(i + 2) in _TAKES or at(i + 2) in ("to", "-") or _SQUARE.fullmatch(at(i + 2))):
        where &= chess.BB_SQUARES[chess.parse_square(at(i + 1))]  # "knight b1 to d2"
        end = i + 2
    elif len(at(i + 1)) == 1 and at(i + 1) in "abcdefgh" and (_SQUARE.fullmatch(at(i + 2)) or at(i + 2) in _TAKES):
        where &= chess.BB_FILES["abcdefgh".index(at(i + 1))]  # "knight b d2"
        end = i + 2
    elif at(i + 1) in ("in", "on") and at(i + 2) == "the" and at(i + 3) in ("middle", "centre", "center"):
        where &= _MIDDLE
        end = i + 4
    return end, Spoken((words[start].start, words[end - 1].end), kind, whose, where)


def read_squares(text: str) -> list[chess.Square]:
    """Every square that is named, in order, once."""
    found = []
    for w in _read(text):
        if (m := _SAN.fullmatch(w.text)) and (square := chess.parse_square(m["to"])) not in found:
            found.append(square)
    return found


def _colour(whose: str, you: chess.Color) -> chess.Color | None:
    return {"me": you, "foe": not you, "white": chess.WHITE, "black": chess.BLACK}.get(whose)


def read_pieces(text: str, board: chess.Board, you: chess.Color) -> list[Spoken]:
    """The pieces the student talks about, with the squares where they can be on this board."""
    words, out, i = _read(text), [], 0
    while i < len(words):
        if found := _noun(words, i, ""):
            i, piece = found
            colour = _colour(piece.whose, you)
            mask = board.pieces_mask(piece.kind, chess.WHITE) | board.pieces_mask(piece.kind, chess.BLACK) if colour is None else board.pieces_mask(piece.kind, colour)
            out.append(replace(piece, squares=tuple(chess.scan_forward(mask & piece.where))))
        else:
            i += 1
    return out


def invented(text: str, boards: list[chess.Board], you: chess.Color) -> bool:
    """Does it name a piece that stands on none of these boards? "The knight on d4", and there is no knight on d4."""
    seen = [read_pieces(text, b, you) for b in boards]
    return any(not any(p.squares for p in same) for same in zip(*seen, strict=True))


def nowhere(text: str, boards: Iterable[chess.Board], you: chess.Color) -> str:
    """"Maybe the knight on c2?" There is none, on any of these boards. That as a sentence, or nothing."""
    boards = list(boards)
    for p in read_pieces(text, boards[0], you):
        if chess.popcount(p.where) == 1 and not any(b.pieces_mask(p.kind, c) & p.where for b in boards for c in chess.COLORS):
            return f"There is no {chess.piece_name(p.kind)} on {chess.square_name(chess.lsb(p.where))}."
    return ""


_NOT_THERE_YET = re.compile(r"\b(?:was|were|stood|had|left|before|earlier|gone|used to|from)\b", re.I)


_PUTS = re.compile(r"\b(?:put|move|bring|play|place|swing|get|take|send|slide|push)(?:ing)? (?:her|him|it|that one|this one) (?:back |over |up |down |out )?(?:on|to|onto) ([a-h][1-8])\b", re.I)


def arrival(text: str, board: chess.Board, you: chess.Color) -> chess.Move | None:
    """"My queen on h5, that's check." She is not there, but one move takes her there: then this is the move they name. So it is
    with "my queen, I could put her on h5". Only for a piece they call their own or the other side's; "the queen on h5" may
    be a slip."""
    if (m := _PUTS.search(text)) and (named := [p for p in read_pieces(text[: m.start()], board, you) if _colour(p.whose, you) == board.turn]):
        can = [x for x in board.legal_moves if x.to_square == chess.parse_square(m.group(1).lower()) and x.from_square in named[-1].squares]
        if len(can) == 1:
            return can[0]
    for clause in re.split(r"[.?!;]|,? but ", text):
        for p in () if _NOT_THERE_YET.search(clause) else read_pieces(clause, board, you):
            if not p.squares and _colour(p.whose, you) in (board.turn, None) and chess.popcount(p.where) == 1:
                can = [m for m in board.legal_moves if chess.BB_SQUARES[m.to_square] == p.where and board.piece_type_at(m.from_square) == p.kind]
                if len(can) == 1 and (p.whose or board.gives_check(can[0]) and re.search(r"\bcheck", clause, re.I)):
                    return can[0]
    return None


# ---------------------------------------------------------------- moves the student talks about


@dataclass(frozen=True)
class Mention:
    """A move somebody mentions, matched to the legal moves of both sides."""

    span: tuple[int, int]
    whose: str = ""  # "me" (the student), "foe", or "" when nothing says so
    own_moves: tuple[chess.Move, ...] = ()  # what it can mean for the side to move
    foe_moves: tuple[chess.Move, ...] = ()  # what it can mean for the other side, if the side to move passed
    squares: tuple[chess.Square, ...] = ()  # the squares that are named
    after: tuple[chess.Move, ...] = ()  # moves named earlier in the same breath that have to be played first
    illegal: str = ""  # why it cannot be played, in plain words; empty when it can
    miscalled: chess.PieceType | None = None  # what they call the piece that is taken, when another one stands there

    @property
    def move(self) -> chess.Move | None:
        """The one move it must be, or None when the words leave a choice."""
        both = self.own_moves + self.foe_moves
        return both[0] if len(both) == 1 else None


def definite(mentions: Iterable[Mention], board: chess.Board, foe: bool | None = None) -> chess.Move | None:
    """The move they name on this board. "Push a pawn somewhere" names none, because it leaves the square open.
    `foe`: only moves of the other side (True) or only their own (False)."""
    for x in mentions:
        for said in (*((x.own_moves,) if foe is not True else ()), *((x.foe_moves,) if foe is not False else ())):
            moves = [m for m in said if m in board.legal_moves]
            if moves and len({m.to_square for m in said}) == 1:  # "one of his captures", and only one of them is left on this board: that names none
                return moves[0]
    return None


def open_ended(mentions: Iterable[Mention], board: chess.Board) -> bool:
    """They speak of a move of their own and leave open where to."""
    return any(len({m.to_square for m in x.own_moves if m in board.legal_moves}) > 1 for x in mentions)


@dataclass(frozen=True)
class _Want:
    """What the words ask of a move."""

    first: int  # words[first:last]
    last: int
    whose: str = ""
    kind: chess.PieceType | None = None
    source: chess.Bitboard = chess.BB_ALL
    target: chess.Bitboard = chess.BB_ALL
    takes: bool = False
    victim: chess.PieceType | None = None
    it: chess.PieceType | None = None  # "takes it": the piece they had spoken of before
    check: bool = False
    castle: str = ""  # "kingside", "queenside" or "any"
    crown: chess.PieceType = chess.QUEEN
    back: bool = False  # takes back: on the square of the capture before
    vague: bool = False  # not precise enough to be called illegal
    push: bool = False  # a pawn that goes straight on
    other: _Want | None = None  # a second way to read the same words ("bxc3")


_SKIP = _set("""can could would will just then simply might may should to have had has was am be been gonna wanna want wanted wants did do does also
    now probably really actually still trying try tries tried only like instead first even already maybe straight over safely always is are gets not
    never about of considered consider planned planning plan was were""")
# "take my time", "take it back", "take back that move": nothing is captured
_BEFORE_A_NOUN = _set("a an the any his her their my your which what every each some these those this that no free safe good possible of all other")
_TAKE_IDLE = re.compile(r"(?:(?:a|an|my|your|some|more|the|it|that|this|another|any) )*(?:time|look|turn|back|move|break|moment|breath|minute|second|while|care|chance|risk)s?\b(?! on| with)|part|care")
_WINGS = {"kingside": "kingside", "short": "kingside", "queenside": "queenside", "long": "queenside"}
_CASTLES = _set("castle castles castling castled")
_SQUARE_LEADS = _GOES | _set("then but or about maybe if why not no is was saw try tried just considered wanted like instead and with , . ? yes so do did even first either")
_CROWNS = {"queen": chess.QUEEN, "rook": chess.ROOK, "bishop": chess.BISHOP, "knight": chess.KNIGHT}


class _Reader:
    """Walks through the words once and collects every phrase that asks for a move."""

    def __init__(self, words: list[Word], foe: str):
        self.words, self.foe = words, foe

    def at(self, i: int) -> str:
        return self.words[i].text if 0 <= i < len(self.words) else ""

    def wants(self) -> list[_Want]:
        out, i = [], 0
        while i < len(self.words):
            want = self._written(i) or self._castles(i) or self._piece_first(i) or self._verb_first(i) or self._check_on(i) or self._bare_square(i)
            if want:
                out.append(want)
                i = max(want.last, i + 1)
            else:
                i += 1
        return out

    # -- who is moving

    def _who(self, i: int, skip: frozenset[str] = _SKIP) -> str:
        """The subject in front of word i: 'if he then takes' -> 'foe'."""
        i -= 1
        while self.at(i) in skip:
            i -= 1
        w = self.at(i)
        if w in _ME:
            return "me"
        if w in _FOE or (self.foe and w == self.foe):
            return "foe"
        return w if w in ("white", "black") else ""

    @staticmethod
    def _opposite(whose: str) -> str:
        return {"me": "foe", "foe": "me", "white": "black", "black": "white"}.get(whose, "")

    # -- the phrases

    def _written(self, i: int) -> _Want | None:
        """Nxe5, bxc3, e2e4, O-O."""
        w = self.at(i).rstrip("+#")
        whose = self._who(i, _SKIP | _GOES)
        if re.fullmatch("[o0]-[o0](-[o0])?", w):
            return _Want(i, i + 1, whose, castle="queenside" if len(w) == 5 else "kingside")
        m = _SAN.fullmatch(self.at(i))
        if not m or len(w) < 3:
            return None
        source = chess.BB_ALL
        if m["file"]:
            source &= chess.BB_FILES["abcdefgh".index(m["file"])]
        if m["rank"]:
            source &= chess.BB_RANKS[int(m["rank"]) - 1]
        from_square = m["file"] and m["rank"]
        kind = chess.PIECE_SYMBOLS.index(m["kind"]) if m["kind"] else None if from_square else chess.PAWN
        want = _Want(i, i + 1, whose, kind, source, chess.BB_SQUARES[chess.parse_square(m["to"])], check=bool(m["end"]),
                     crown=chess.PIECE_SYMBOLS.index(m["crown"]) if m["crown"] else chess.QUEEN)
        if m["kind"] == "b" and not m["file"] and self.at(i)[0] == "b":
            want = replace(want, other=replace(want, kind=chess.PAWN, source=chess.BB_FILE_B))
        return want

    def _castles(self, i: int) -> _Want | None:
        if self.at(i) not in _CASTLES:
            return None
        wing, last = "any", i + 1
        for j in (i + 1, i + 2, i - 1):
            if self.at(j) in _WINGS:
                wing, last = _WINGS[self.at(j)], max(last, j + 1)
                break
        return _Want(i, last, self._who(i), castle=wing, vague=self.at(i) == "castled")

    def _tail(self, i: int, want: _Want) -> _Want:
        """Check, mate and what a pawn becomes, after the move itself."""
        while True:
            w = self.at(i)
            if w in _CHECKS | _MATES or (w in ("with", "is", "and", "giving", "gives", ",") and self.at(i + 1) in _CHECKS | _MATES):
                i += 1 if w in _CHECKS | _MATES else 2
                want = replace(want, check=True, last=i)
            elif w in ("becoming", "making", "promoting", "promotes", "equals", "=", "for") and self.at(i + 1 + (self.at(i + 1) in ("a", "to"))) in _CROWNS:
                i += 1 + (self.at(i + 1) in ("a", "to"))
                want = replace(want, crown=_CROWNS[self.at(i)], last=i + 1)
                i += 1
            else:
                return want

    def _takes(self, i: int, want: _Want) -> _Want:
        """From the verb on: 'takes back on e5 with the queen', 'takes my knight'."""
        want = replace(want, takes=True, back=self.at(i).startswith(("recap", "retak", "retook")))
        i += 1
        if self.at(i) in ("back", "again"):
            want, i = replace(want, back=True), i + 1
        it = self.at(i) in ("it", "that", "him", "this")
        if it:
            i += 1
        if self.at(i) == "back":
            want, i = replace(want, back=True), i + 1
        if noun := _noun(self.words, i, self.foe):
            i, victim = noun
            if victim.whose and want.whose and victim.whose == want.whose:
                return replace(want, last=i)  # nobody takes their own piece; we misheard something
            want = replace(want, victim=victim.kind, target=want.target & victim.where, whose=want.whose or self._opposite(victim.whose), vague=victim.where == chess.BB_ALL)
        elif self.at(i) in ("on", "the", "at") and _SQUARE.fullmatch(self.at(i + 1)):
            want, i = replace(want, target=chess.BB_SQUARES[chess.parse_square(self.at(i + 1))]), i + 2
        elif m := _SQUARE.fullmatch(self.at(i)):
            want, i = replace(want, target=chess.BB_SQUARES[chess.parse_square(m[0])]), i + 1
        else:
            want = replace(want, vague=True)
            if it and (last := self._last_named(want.first, self._opposite(want.whose))):  # "... that hits my knight. Maybe he just takes it with the bishop."
                want = replace(want, it=last)
        if self.at(i) == "en passant":
            i += 1
        want = self._tail(i, replace(want, last=max(i, want.first + 1)))
        i = want.last
        if want.kind is None and self.at(i) in ("with", "using", "by") and (noun := _noun(self.words, i + 1, self.foe)):
            i, mover = noun
            want = self._tail(i, replace(want, kind=mover.kind, source=mover.where, whose=want.whose or mover.whose, last=i))
        return want

    def _last_named(self, end: int, whose: str) -> chess.PieceType | None:
        """The last piece of this side that was named before word `end`: that is what "it" stands for."""
        out, i = None, max(0, end - 24)
        while whose and i < end:
            if (noun := _noun(self.words, i, self.foe)) and noun[0] <= end:
                i = noun[0]
                out = noun[1].kind if noun[1].whose == whose else out
            else:
                i += 1
        return out

    def _piece_first(self, i: int) -> _Want | None:
        """'my knight takes e5', 'queen h5', 'the b1 knight goes to d2'."""
        if not (noun := _noun(self.words, i, self.foe)):
            return None
        j, mover = noun
        want = _Want(i, j, mover.whose or self._who(i, _SKIP | _GOES), mover.kind, mover.where)
        while self.at(j) in _SKIP - {"to"} or (self.at(j) in _GOES and self.at(j) not in ("play", "played")) or self.at(j) in ("back", "-"):
            j += 1
        if self.at(j) in _TAKES:
            return self._takes(j, want)
        if self.at(j) in ("to", "into", "onto") and _SQUARE.fullmatch(self.at(j + 1)):
            j += 1
        if _SQUARE.fullmatch(self.at(j)):
            return self._tail(j + 1, replace(want, target=chess.BB_SQUARES[chess.parse_square(self.at(j))], last=j + 1))
        if self.at(j) in _CHECKS | _MATES:
            place = self.at(j + 2) if self.at(j + 1) in ("on", "at", "from") else ""
            target = chess.BB_SQUARES[chess.parse_square(place)] if _SQUARE.fullmatch(place) else chess.BB_ALL
            return replace(want, target=target, check=True, vague=not place, last=j + (3 if _SQUARE.fullmatch(place) else 1))
        return None

    def _verb_first(self, i: int) -> _Want | None:
        """'take the pawn with my knight', 'push the h pawn', 'go to e5 with the queen', 'trade queens'."""
        w, who = self.at(i), self._who(i)
        if w in _TAKES:
            idle = w in ("take", "taking") and who != "foe" and _TAKE_IDLE.match(" ".join(x.text for x in self.words[i + 1:i + 5]))
            if idle:
                return None
            want = self._takes(i, _Want(i, i + 1, who))
            return None if w in ("capture", "captures") and want.vague and not want.victim and self.at(i - 1) in _BEFORE_A_NOUN else want  # "one of his captures"
        if w in ("trade", "trades", "swap", "swaps", "exchange", "trading", "exchanging") and (noun := _noun(self.words, i + 1, self.foe)):
            j, mover = noun
            if self.at(j) == "for" and (other := _noun(self.words, j + 1, self.foe)):  # "trade my bishop for his knight"
                return _Want(i, other[0], self._who(i) or mover.whose or self._opposite(other[1].whose), mover.kind, mover.where, other[1].where, takes=True, victim=other[1].kind)
            return _Want(i, noun[0], self._who(i), noun[1].kind, takes=True, victim=noun[1].kind, vague=True)
        if w in ("promote", "promotes", "promoting", "queening"):
            return self._tail(i + 1, _Want(i, i + 1, self._who(i), chess.PAWN, target=chess.BB_BACKRANKS, vague=True))
        if w not in _GOES:
            return None
        j = i + 1
        if noun := _noun(self.words, j, self.foe):
            j, mover = noun
            want = _Want(i, j, mover.whose or self._who(i), mover.kind, mover.where, vague=True, push=w.startswith("push") and mover.kind == chess.PAWN)
            if self.at(j) in ("back", "up", "down", "over"):
                j += 1
            if self.at(j) in _TAKES:
                return self._takes(j, replace(want, vague=False))
            if self.at(j) in ("to", "into", "onto", "on"):
                j += 1
            if _SQUARE.fullmatch(self.at(j)):
                return self._tail(j + 1, replace(want, target=chess.BB_SQUARES[chess.parse_square(self.at(j))], last=j + 1, vague=False))
            return want if w not in ("get", "gets", "play", "plays", "playing", "played") else None
        while self.at(j) in ("to", "into", "onto", "back", "in", "on", "there", "straight"):
            j += 1
        if not _SQUARE.fullmatch(self.at(j)):
            return None
        want = _Want(i, j + 1, self._who(i), target=chess.BB_SQUARES[chess.parse_square(self.at(j))], vague=True)
        if self.at(j + 1) in ("with", "using") and (noun := _noun(self.words, j + 2, self.foe)):
            return self._tail(noun[0], replace(want, kind=noun[1].kind, source=noun[1].where, whose=want.whose or noun[1].whose, last=noun[0], vague=False))
        plain = self.at(j - 1) == w and w.startswith(("play", "push", "go", "went"))
        return self._tail(j + 1, replace(want, kind=chess.PAWN if plain else None, vague=not plain))

    def _check_on(self, i: int) -> _Want | None:
        """'a check on f7', 'mate on h7 with the queen'."""
        if self.at(i) not in _CHECKS | _MATES:
            return None
        want, j = _Want(i, i + 1, self._who(i, _SKIP | _set("a the give gives giving have has get gets with")), check=True, vague=True), i + 1
        if self.at(j) in ("on", "at", "from") and _SQUARE.fullmatch(self.at(j + 1)):
            want, j = replace(want, target=chess.BB_SQUARES[chess.parse_square(self.at(j + 1))], last=j + 2), j + 2
        if self.at(j) in ("with", "from") and (noun := _noun(self.words, j + 1, self.foe)):
            want = replace(want, kind=noun[1].kind, source=noun[1].where, whose=want.whose or noun[1].whose, last=noun[0])
        return want if want.last > i + 1 else None

    def _bare_square(self, i: int) -> _Want | None:
        """'e4', where it is a pawn move and not just a place."""
        before = self.at(i - 1)
        led = not i or before in _SQUARE_LEADS or _SAN.fullmatch(before) or (before == "at" and self.at(i - 2).startswith("look"))
        if not _SQUARE.fullmatch(self.at(i)) or not led or self.at(i + 1) in ("square", "squares"):
            return None
        want = _Want(i, i + 1, self._who(i, _SKIP | _GOES), chess.PAWN, target=chess.BB_SQUARES[chess.parse_square(self.at(i))], vague=True)
        return self._tail(i + 1, want)


def _fits(board: chess.Board, move: chess.Move, want: _Want) -> bool:
    if want.castle:
        return board.is_castling(move) and (want.castle == "any" or (want.castle == "kingside") == board.is_kingside_castling(move))
    if not (chess.BB_SQUARES[move.from_square] & want.source and chess.BB_SQUARES[move.to_square] & want.target):
        return bool(want.other) and _fits(board, move, want.other)
    kind = board.piece_type_at(move.from_square)
    if (want.kind and kind != want.kind) or (move.promotion and move.promotion != want.crown) or (want.kind != chess.KING and board.is_castling(move)):
        return bool(want.other) and _fits(board, move, want.other)
    victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
    if want.takes and victim is None or want.push and victim:
        return False
    return want.victim in (None, victim) and want.it in (None, victim)


def _moves(board: chess.Board, want: _Want) -> tuple[chess.Move, ...]:
    found = [m for m in board.generate_legal_moves(want.source if not want.castle and not want.other else chess.BB_ALL) if _fits(board, m, want)]
    if want.check:  # believe the square more than the check
        found = [m for m in found if board.gives_check(m)] or ([] if want.target == chess.BB_ALL else found)
    return tuple(found)


def _passed(board: chess.Board) -> chess.Board | None:
    """The same position with the other side to move, or None when that cannot be (the side to move is in check)."""
    if board.is_check():
        return None
    after = board.copy(stack=False)
    after.push(chess.Move.null())
    return after


def read_moves(text: str, board: chess.Board, names: Names | None = None) -> list[Mention]:
    """Every move the student mentions, for either side, in order.

    `names` says which side the student has and what the opponent is called. Without it "I" and "he" are still told apart
    (`whose`), but not tied to a colour. In "if I take on e5 and he takes back" the second move is looked up after the first.
    """
    words = _read(text)
    out: list[Mention] = []
    here, played, last_side = board, (), None  # the position the student is imagining
    for want in _Reader(words, names.foe.lower().removeprefix("the ") if names else "").wants():
        colour = _colour(want.whose, names.you) if names else _colour(want.whose, board.turn) if want.whose in ("white", "black") else None
        whose = want.whose if want.whose in ("me", "foe", "") else "" if not names else "me" if colour == names.you else "foe"
        spots = [(board, ())]
        if played and (want.back or last_side is None or colour is None or colour != last_side):
            spots.insert(0, (here, played))  # an answer to the move before
        if want.back:
            last = played[-1] if played else board.peek() if board.move_stack else None
            if not last:
                continue
            want = replace(want, target=chess.BB_SQUARES[last.to_square])
        mention, miscalled = None, None
        if want.victim and chess.popcount(want.target) == 1 and not any(_moves(b, want) for s, _ in spots for b in (s, _passed(s)) if b):
            miscalled, want = want.victim, replace(want, victim=None)  # "her knight takes my f3 pawn", and it is a knight that stands there: the move is clear all the same
        for spot, line in spots:
            other = _passed(spot)
            own = _moves(spot, want) if colour in (None, spot.turn) else ()
            foe = _moves(other, want) if other and colour in (None, not spot.turn) and not want.back else ()
            if line and not own:
                continue
            if own or foe:
                mention = Mention(_span(words, want), whose, own, () if line else foe, _named(want), line, miscalled=miscalled)
                if (move := mention.move) and (own or not line):
                    here = (spot if own else other).copy(stack=False)
                    last_side = here.turn
                    here.push(move)
                    played = (*line, move) if own else (move,)
                    if not own:
                        here, played = board, ()  # a move for the side that is not on turn starts no line
                break
        if mention is None:
            why = "" if want.vague and not want.victim else _why_not(board, want, colour, names or Names(board.turn))
            if not why and (want.vague or want.back):
                continue
            mention = Mention(_span(words, want), whose, squares=_named(want), illegal=why)
        out.append(mention)
    return out


def moves_in(text: str, boards: Iterable[chess.Board], names: Names) -> list[Mention]:
    """What the student may mean, looked up in more than one position (after a mistake: before and after the move).
    A move counts as impossible only if it is impossible in all of them, and the reason is seen from the student's side."""
    found = [(b, m) for b in boards for m in read_moves(text, b, names)]
    possible = {m.span for _, m in found if m.own_moves or m.foe_moves}
    out, impossible = [], {}
    for b, m in found:
        if not m.illegal:
            out.append(m)
        elif m.span not in possible and (m.span not in impossible or b.turn == names.you):
            impossible[m.span] = m
    return out + list(impossible.values())


def _span(words: list[Word], want: _Want) -> tuple[int, int]:
    return words[want.first].start, words[min(want.last, len(words)) - 1].end


def _named(want: _Want) -> tuple[chess.Square, ...]:
    return tuple(next(chess.scan_forward(m)) for m in (want.source, want.target) if chess.popcount(m) == 1)


# ---------------------------------------------------------------- why a move cannot be played


def _why_not(board: chess.Board, want: _Want, colour: chess.Color | None, names: Names) -> str:
    """One true reason in plain words, or "" when there is nothing certain to say."""
    colour = board.turn if colour is None else colour
    board = _on_move(board, colour)
    whose = names.owner(colour)
    if want.castle:
        return _why_no_castling(board, colour, want.castle, names)
    if want.kind is None and chess.popcount(want.source) == 1:
        square = next(chess.scan_forward(want.source))
        if not (mover := board.piece_at(square)):
            return f"there is nothing on {chess.square_name(square)}"
        want, colour = replace(want, kind=mover.piece_type), mover.color
        board, whose = _on_move(board, colour), names.owner(colour)
    if want.victim and chess.popcount(want.target) != 1:
        if _moves(board, replace(want, target=chess.BB_ALL)):
            return ""  # not the one they describe, but another one can be taken
        who = f"{whose} {chess.piece_name(want.kind)}" if want.kind else "nothing of yours" if colour == names.you else f"no piece of {names.owner(colour)}"
        return f"{who} {'cannot' if want.kind else 'can'} take a {chess.piece_name(want.victim)} right now"
    if want.kind is None or chess.popcount(want.target) != 1:
        return ""
    name, target = chess.piece_name(want.kind), next(chess.scan_forward(want.target))
    place = chess.square_name(target)
    pieces = [s for s in board.pieces(want.kind, colour) if chess.BB_SQUARES[s] & want.source]
    if not pieces:
        where = f" on {chess.square_name(next(chess.scan_forward(want.source)))}" if chess.popcount(want.source) == 1 else ""
        return f"there is no {name}{where} to do that" if where else f"{'you have' if colour == names.you else f'{names.foe} has' if names.foe != 'your opponent' else 'your opponent has'} no {name}"
    if (own := board.piece_at(target)) and own.color == colour:
        return f"{whose} own {chess.piece_name(own.piece_type)} stands on {place}"
    if want.takes and own is None and not (want.kind == chess.PAWN and board.ep_square == target):
        return f"there is nothing on {place} to take"
    exposed, blocked = "", ""
    for square in pieces:
        move = chess.Move(square, target, chess.QUEEN if want.kind == chess.PAWN and chess.BB_SQUARES[target] & chess.BB_BACKRANKS else None)
        here = f"the {name} on {chess.square_name(square)}"
        if board.is_pseudo_legal(move):
            after = board.copy(stack=False)
            after.push(move)
            if checkers := after.attackers(not colour, after.king(colour)):
                danger = piece_at(after, checkers.pop(), names)
                exposed = f"that would put {whose} king in check from {danger}" if want.kind == chess.KING else f"that would leave {whose} king in check from {danger}"
        elif between := chess.SquareSet.between(square, target) & board.occupied:
            straight = chess.square_file(square) == chess.square_file(target) or chess.square_rank(square) == chess.square_rank(target)
            slides = {chess.BISHOP: not straight, chess.ROOK: straight, chess.QUEEN: True}.get(want.kind, False)
            if slides:
                nearest = min(between, key=lambda s: chess.square_distance(square, s))
                blocked = blocked or f"{here} is blocked by {piece_at(board, nearest, names)}"
        elif want.kind == chess.PAWN and own and chess.square_file(square) == chess.square_file(target):
            blocked = blocked or f"{here} is blocked by {piece_at(board, target, names)}; pawns only take diagonally"
    if exposed or blocked:
        return exposed or blocked
    if want.kind == chess.KING:
        return f"the king cannot reach {place} in one move"
    return f"there is no {name} that reaches {place}"


def _why_no_castling(board: chess.Board, colour: chess.Color, wing: str, names: Names) -> str:
    whose, rank = names.owner(colour), 0 if colour else 7
    king, home = board.king(colour), chess.square(4, rank)
    if king != home:
        return f"{whose} king is not on {chess.square_name(home)} any more"
    if not (board.has_castling_rights(colour)):
        return f"{whose} king or rook has already moved"
    if checkers := board.attackers(not colour, king):
        return f"{whose} king is in check from {piece_at(board, checkers.pop(), names)}"
    for side in ("kingside", "queenside"):
        if wing in (side, "any") and (board.has_kingside_castling_rights(colour) if side == "kingside" else board.has_queenside_castling_rights(colour)):
            rook = chess.square(7 if side == "kingside" else 0, rank)
            if between := chess.SquareSet.between(king, rook) & board.occupied:
                return f"{piece_at(board, min(between, key=lambda s: chess.square_distance(king, s)), names)} is in the way"
            path = [chess.square(f, rank) for f in ((5, 6) if side == "kingside" else (3, 2))]
            for square in path:
                if attackers := board.attackers(not colour, square):
                    return f"{piece_at(board, attackers.pop(), names)} covers {chess.square_name(square)}, and the king has to cross or land there"
    return f"castling {wing} is not possible any more" if wing != "any" else ""
