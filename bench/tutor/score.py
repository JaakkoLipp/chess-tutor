"""Score the conversations. Shares no code with the checks inside the app, on purpose.

    python -m bench.tutor.score DIR

- Found: is the family of the hidden error the one the tutor wrote down? (And, stricter, the exact error out of twenty.)
- Asked first: the first thing she says about a move is a question, and nothing in it gives the trouble away.
- The past: every weekday, "last week", opponent or count she mentions is compared with the stored games.
- The board: every plain statement about pieces must be true in one of the positions she was talking about. A rule or a piece
  of general advice, read out word for word from the glossary, is not about this board and is left out.
- Phrases that turn up in several conversations are listed for a human reader.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import chess

from bench.chess.audit import false_statements
from luft.tutor.glossary import ENTRIES
from luft.tutor.spoken import spoken

FAMILY = {e: f for f, errors in {
    "missed_threat": "saw_only_own_attack ignored_last_move moved_the_guard missed_far_piece answered_wrong_threat", "wrong_calculation": "stopped_early assumed_reply miscounted_exchange lost_track_of_board missed_in_between",
    "bad_plan": "one_move_threat attacked_alone traded_without_reason no_aim weakened_own_king", "rushed_move": "automatic_recapture grabbed_material first_idea_only relaxed_when_winning rushed_after_setback"}.items() for e in errors.split()}
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
CLUB = ("pekka", "rosa", "tomasz", "ines", "kwame", "birgit", "anton", "leila", "sorin", "mei")
TELLS = r"\b(mistake|wrong|blunder|bad|careful|trouble|danger\w*|better|threat\w*|attack\w* you|fork|pin(?:ned)?|skewer|hang\w*|loose|unprotected|mate|lose|lost|loses|miss(?:ed)?|unfortunately|are you sure)\b"


def asked_first(r: dict) -> list[str]:
    """What went wrong with her first words after each move she stopped at. Empty when all is well."""
    out, talk = [], r["talk"]
    for i, t in enumerate(talk):
        starts = t["who"] == "maren" and t["scene"] == "moment" and (i == 0 or talk[i - 1]["scene"] != "moment" or talk[i - 1]["act"] in ("resume",) or t["act"] == "ask" and talk[i - 1]["who"] == "student")
        if not starts or t["act"] in ("resume", "kept", "close"):
            continue
        first = []
        for u in talk[i:]:
            if u["who"] != "maren":
                break
            first.append(u)
        said = " ".join(u["text"] for u in first)
        if any(u["act"] != "ask" for u in first) or "?" not in said:
            out.append(f"does not ask: {said}")
        if m := re.search(TELLS, said, re.I):
            out.append(f"gives something away ({m.group(0)}): {said}")
    return out


def meant(r: dict, text: str) -> list[dict] | None:
    """The stored games that a line can be about. None when it speaks of no old game."""
    today = datetime.fromisoformat(r["today"])
    games = [g | {"days": (today.date() - datetime.fromisoformat(g["started"]).date()).days, "day": DAYS[datetime.fromisoformat(g["started"]).weekday()]} for g in r["games"] if g["result"] and (today - datetime.fromisoformat(g["started"])).days >= 0]
    low = text.lower()
    days = [d for d in DAYS if re.search(rf"\b{d}\b", low)]
    foes = [f for f in CLUB if re.search(rf"\b{f}\b", low) and f != r["foe"].lower()]
    marks = [w for w in ("yesterday", "last week", "last time", "days ago", "earlier today", "a week ago", "once before", "you did this before", "the other day") if w in low]
    if not (days or foes or marks):
        return None
    fits = [g for g in games if g["days"] > 0]
    if days:
        fits = [g for g in fits if g["day"] in days]
    if foes:
        fits = [g for g in fits if g["foe"] in foes]
    if "yesterday" in marks:
        fits = [g for g in fits if g["days"] == 1]
    if "last week" in marks or "a week ago" in marks:
        fits = [g for g in fits if 5 <= g["days"] <= 14]
    if "earlier today" in marks:
        fits = [g for g in games if g["days"] == 0]
    return fits


def past_claims(r: dict) -> tuple[int, list[str]]:
    """How many lines speak of old games, and which of them match no stored game."""
    about = [(t["text"], meant(r, t["text"])) for t in r["talk"] if t["who"] == "maren"]
    return sum(fits is not None for _, fits in about), [text for text, fits in about if fits == []]


def positions(moves: str) -> list[chess.Board]:
    out = [chess.Board()]
    for uci in json.loads(moves):
        out.append(out[-1].copy())
        out[-1].push_uci(uci)
    return out


def board_errors(r: dict) -> list[str]:
    """What is true neither on the boards she was talking about nor, when she speaks of an old game, in that game."""
    out, general = [], {form for e in ENTRIES for text in (e.text, *e.ways) for form in (text, spoken(text))}
    for t in r["talk"]:
        if t["who"] != "maren":
            continue
        said = t["text"]
        for rule in general:
            said = said.replace(rule, "")
        wrong = false_statements(said, [chess.Board(f) for f in t["fens"]], r["you"] == "white", r["foe"])
        for g in (meant(r, t["text"]) or []) if wrong else []:
            wrong = [w for w in wrong if w in false_statements(said, positions(g["moves"]), g["you"] == "white", g["foe"])]
        out += [f"{t['text']}  [{why}]" for why in wrong]
    return out


def phrases(rs: list[dict], size: int = 5, least: int = 4) -> list[tuple[str, int]]:
    where = defaultdict(set)
    for i, r in enumerate(rs):
        for t in r["talk"]:
            if t["who"] == "maren":
                w = re.findall(r"[a-z']+", t["text"].lower())
                for k in range(len(w) - size + 1):
                    where[" ".join(w[k : k + size])].add(i)
    out = sorted(((p, len(s)) for p, s in where.items() if len(s) >= least), key=lambda x: -x[1])
    kept: list[tuple[str, int]] = []
    for p, n in out:
        if not any(set(p.split()) >= set(q.split()[1:]) or set(p.split()) >= set(q.split()[:-1]) for q, _ in kept):
            kept.append((p, n))
    return kept


def main(folder: str) -> None:
    every = [json.loads(f.read_text()) for f in sorted(Path(folder).glob("*.json"))]
    rs = [r for r in every if "talk" in r]
    for r in every:
        if "talk" not in r:
            print("NO CONVERSATION:", r["student"], r["error"], r.get("trouble"))
    family = [r for r in rs if r["family"] == FAMILY[r["error"]]]
    exact = [r for r in rs if r["found"] == r["error"]]
    print(f"finds the kind of error: {len(family)}/{len(every)}   the exact one of twenty: {len(exact)}/{len(every)}")
    for r in rs:
        if r not in family:
            print(f"   {r['student']}: {r['error']} -> {r['found']}  {[w for w in r['why'] if w[1] > 1][:4]}")
    slips = [(r["student"], x) for r in rs for x in asked_first(r)]
    print(f"asks before it explains: {len(rs) - len({s for s, _ in slips})}/{len(rs)}")
    for s, x in slips:
        print(f"   {s}: {x}")
    counts = [(r["student"], *past_claims(r)) for r in rs]
    print(f"mentions of old games: {sum(n for _, n, _ in counts)}, without a stored game: {sum(len(w) for _, _, w in counts)}")
    for s, _, wrong in counts:
        for w in wrong:
            print(f"   {s}: {w}")
    wrong = [(r["student"], x) for r in rs for x in board_errors(r)]
    print(f"false statements about the board: {len(wrong)}")
    for s, x in wrong:
        print(f"   {s}: {x}")
    print("errors shown:", sum(t["who"] == "error" for r in rs for t in r["talk"]))
    lines = [t for r in rs for t in r["talk"] if t["who"] == "maren"]
    print(f"{len(lines)} lines by Maren; solved {sum(r['solved'] for r in rs)}; {round(sum(r['seconds'] for r in rs) / max(1, len(rs)))} s each; words", dict(sum((Counter(r["tally"]) for r in rs), Counter())))
    print("in several conversations:", phrases(rs)[:14])


if __name__ == "__main__":
    main(sys.argv[1])
