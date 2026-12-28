"""JSON for the screens around the board: people, games, the map, the notebook, settings."""

from __future__ import annotations

import json
import os

import chess
from fastapi import APIRouter, HTTPException, Request

from luft.lessons import cards, homework, level, plan, skills
from luft.opponents.roster import REGULARS, VISITORS
from luft.store import memory

router = APIRouter(prefix="/api")


def _room(request: Request):
    return request.app.state.room


@router.get("/people")
async def people(request: Request) -> dict:
    s = _room(request).store
    level = _room(request).rating
    met = {r["foe"] for r in s.rows("select distinct foe from games where moves != '[]'")}
    weak = set(plan.weak_points(s, 3))  # a visitor comes to town when their subject is a weak spot

    def one(p) -> dict:
        score = memory.record(s, p.id)
        return {"id": p.id, "name": p.name, "rating": p.rating or max(600, level + 60), "job": p.job, "line": p.line, "visitor": p.visitor, "attacks": skills.NAMES.get(p.attacks) if p.attacks else None, "in_town": p.attacks in weak if p.attacks else None,
                "record": {k: score.data[k] for k in ("won", "lost", "drawn")} if score else None, "met": p.id in met}

    return {"regulars": [one(p) for p in REGULARS], "visitors": [one(p) for p in VISITORS], "level": level}


GAMES = ("select g.*, (select count(distinct m.fen) from mistakes m where m.game = g.id) as moments, "
         "(select count(distinct m.fen) from mistakes m where m.game = g.id and m.solved = 0 and m.fen not in (select fen from mistakes where game = g.id and solved = 1)) as open from games g")


def _game(s, r: dict) -> dict:
    """One line in a list of games. `moves` counts full moves, `open` the moments nobody has talked about yet."""
    return {"id": r["id"], "at": r["started"], "when": memory.when(r["started"], s.now()), "foe": memory.foe_name(r["foe"]), "foe_id": r["foe"], "rating": r["foe_rating"], "you": r["you"],
            "result": r["result"], "reason": r["reason"], "moves": (len(json.loads(r["moves"])) + 1) // 2, "moments": r["moments"], "open": r["open"], "curve": json.loads(r["curve"]), "first": _start(r).ply(), "lesson": r["lesson"] is not None}


def _start(g: dict) -> chess.Board:
    return chess.Board(g["start_fen"]) if g["start_fen"] else chess.Board()


@router.get("/games")
async def games(request: Request) -> list[dict]:
    s = _room(request).store
    return [_game(s, r) for r in s.rows(f"{GAMES} where moves != '[]' order by id desc limit 200")]


@router.get("/games/{id}")
async def game(id: int, request: Request) -> dict:
    s = _room(request).store
    g = s.row("select * from games where id=?", id)
    if not g:
        raise HTTPException(404)
    b, moves = _start(g), []
    for uci in json.loads(g["moves"]):
        m = chess.Move.from_uci(uci)
        moves.append({"san": b.san(m), "uci": uci})
        b.push(m)
        moves[-1]["fen"] = b.fen()
    told = s.rows("select id, ply, idea, family, words, solved, win_before, win_after from mistakes where game=? order by ply", id)
    return {"id": id, "foe": memory.foe_name(g["foe"]), "foe_id": g["foe"], "you": g["you"], "result": g["result"], "reason": g["reason"], "start": g["start_fen"], "moves": moves, "moments": told}


@router.get("/map")
async def map_(request: Request) -> dict:
    """The skills as numbers, with what they rest on. `sure` runs from 0 (never seen) to 1 (well known): that is the fog."""
    s = _room(request).store
    tried = {r["skill"]: r for r in s.rows("select skill, count(*) as tried, sum(right) as right from attempts group by skill")}
    goal = s.value("select goal from lessons where goal is not null order by id desc limit 1")
    out = []
    for k in skills.everything(s):
        t = tried.get(k.id, {"tried": 0, "right": 0})
        games = {m["game"] for m in s.rows("select game, coalesce(plain, idea) as idea, family from mistakes where (kind = 'allowed' or plain is not null) and game is not null") if k.id in (skills.of(m["idea"]), skills.of(m["family"] or ""))}
        out.append({"id": k.id, "name": k.name, "rating": round(k.rating), "n": k.n, "sure": round(k.sure, 2), "trend": round(k.trend), "history": skills.history(s, k.id), "what": plan.GOALS[k.id][0], "habit": plan.GOALS[k.id][1],
                    "tried": t["tried"], "right": t["right"], "games": len(games), "now": k.id == goal, "practice": bool(plan.materials(k.id))})
    return {**_level(s), "skills": out}


def _level(s) -> dict:
    """Where the student stands: an estimate, how far off it may be, and how it has moved."""
    lv = level.read(s)
    return {"level": round(lv.rating), "give": round(lv.give), "known": lv.moves >= 10, "levels": s.get("levels", [])}


@router.get("/notebook")
async def notebook(request: Request) -> dict:
    """Everything Maren knows about the student, with where it comes from. Nothing is kept anywhere else."""
    s = _room(request).store
    now = s.now()
    notes = [{"id": n["id"], "kind": n["kind"], "text": n["text"], "when": memory.when(n["at"], now), "source": _source(s, n["source"])} for n in s.rows("select * from notes order by id desc")]
    errors = s.rows("select family, error, count(*) as n from mistakes where words != '' group by family, error order by n desc")
    lately = [{"id": m["id"], "when": memory.when(m["at"], now), "foe": memory.foe_name(m["foe"]), "what": memory.happened(m["idea"], json.loads(m["pieces"]))[0], "words": m["words"], "solved": bool(m["solved"]), "game": m["game"], "ply": m["ply"]}
              for m in s.rows("select m.*, g.foe from mistakes m left join games g on g.id = m.game order by m.at desc limit 40")]
    return {"notes": notes, "errors": errors, "mistakes": lately, "waiting": cards.waiting(s)}


@router.delete("/notebook/{id}")
async def forget(id: int, request: Request) -> dict:
    _room(request).store.sql.execute("delete from notes where id=?", (id,))
    return {"ok": True}


@router.get("/lessons")
async def lessons(request: Request) -> dict:
    """The next lesson and the ones that were."""
    s = _room(request).store
    past = [{"number": r["number"], "when": memory.when(r["started"], s.now()), "goal": plan.GOALS[r["goal"]][0] if r["goal"] else None, "why": r["why"], "takeaway": r["takeaway"], "own_words": bool(r["own_words"]),
             "homework": s.row("select text, target, done, checked is not null as checked from homework where lesson = ?", r["id"]), "steps": json.loads(r["steps"])}
            for r in s.rows("select * from lessons where ended is not null order by id desc")]
    if not past:
        return {"number": 1, "goal": None, "past": []}
    g = plan.next_goal(s)
    return {"number": len(past) + 1, "goal": {"skill": g.skill, "what": g.what, "habit": g.habit, "why": g.why.text, "again": g.again}, "homework": _homework(s), "past": past}


def _homework(s) -> dict | None:
    if not (task := homework.open_task(s)):
        return None
    return {"kind": task["kind"], "text": task["text"], "target": task["target"], "done": homework.progress(s, task), "foe": json.loads(task["data"]).get("foe")}


@router.get("/positions")
async def positions(request: Request) -> dict:
    """Moments from the student's own games: due now, coming back later, and learned. What is in them stays a secret."""
    s = _room(request).store
    rows = s.rows("select c.id, c.fen, c.stage, c.due, m.at, g.foe, g.you from cards c left join mistakes m on m.id = c.mistake left join games g on g.id = m.game order by c.due limit 200")
    out = [{"id": r["id"], "fen": r["fen"], "you": "white" if r["fen"].split()[1] == "w" else "black", "foe": memory.foe_name(r["foe"]), "when": memory.when(r["at"], s.now()) if r["at"] else None, "stage": r["stage"],
            "state": "learned" if r["stage"] >= len(cards.STAGES) else "waiting" if r["due"] <= s.stamp() else "coming", "due": memory.ahead(r["due"], s.now())} for r in rows]
    themes = [{"id": id, "name": skills.NAMES[id], "what": plan.GOALS[id][0]} for id in THEMES]
    return {"cards": out, "waiting": cards.waiting(s), "homework": _homework(s), "themes": themes}


THEMES = ("loose", "fork", "pin", "skewer", "backrank", "mate", "discovered", "threats", "calculation", "endgame", "planning")


@router.get("/today")
async def today(request: Request) -> dict:
    """What the home screen offers: one thing to do now, chosen by code, and what else is waiting."""
    room = _room(request)
    s = room.store
    row = s.row(f"{GAMES} where result in ('won', 'lost', 'drawn') order by id desc limit 1")
    last = _game(s, row) if row else None
    open_ = s.row(f"{GAMES} where result is null and moves != '[]' order by id desc limit 1")
    lesson = s.row("select number, ended, goal from lessons where ended is not null order by id desc limit 1")
    task, waiting = _homework(s), cards.waiting(s)
    offers = []
    if open_ and len(json.loads(open_["moves"])) >= 4:
        offers.append(_offer("game", f"Go on with {memory.foe_name(open_['foe'], inside=True)}", f"Move {(_start(open_).ply() + len(json.loads(open_['moves']))) // 2 + 1}, and it is {'your' if _to_move(open_) else 'not your'} turn.", "Go on", "continue_game", game=open_["id"]))
    if not lesson:
        offers.append(_offer("lesson", "The first lesson", "About fifteen minutes. A few questions, a few positions, a short game. Then you get your level and a plan.", "Start the lesson", "start_lesson"))
    elif lesson["ended"] < s.stamp(hours=-12):
        g = plan.next_goal(s)
        offers.append(_offer("lesson", f"Lesson {lesson['number'] + 1}", f"Ten minutes on {g.what}.", "Start the lesson", "start_lesson"))
    if last and last["open"] and s.row("select id from games where id=? and ended > ?", last["id"], s.stamp(days=-2)):
        n = last["open"]
        offers.append(_offer("review", f"Your game with {last['foe']}", f"{'One moment' if n == 1 else f'{memory.number(min(n, 3)).capitalize()} moments'} to talk about.", "Talk it through", "start_review", game=last["id"]))
    left = task["target"] - task["done"] if task and task["kind"] == "positions" else 0
    if waiting:
        n = f"{memory.number(waiting).capitalize()} from your own games"
        offers.append(_offer("positions", "Your positions", f"{n}, and the homework." if left > waiting else f"{n} {'is' if waiting == 1 else 'are'} waiting.", "Look at it" if waiting == 1 else "Look at them", "start_cards"))
    elif left:
        offers.append(_offer("positions", "Homework", f"{memory.number(left).capitalize()} position{'' if left == 1 else 's'} to go.", "Do it now", "start_cards"))
    foe = task["foe"] if task and task["foe"] and task["done"] < task["target"] else min(REGULARS, key=lambda p: abs(p.rating - room.rating)).id
    offers.append(_offer("play", f"A game with {memory.foe_name(foe, inside=True)}", next(p.line for p in REGULARS if p.id == foe), "Play", "start_game", opponent=foe, foe=foe))
    took = s.row("select text, source from notes where kind='takeaway' order by id desc limit 1")
    return {"name": room.settings["name"], **_level(s), "lessons": lesson["number"] if lesson else 0, "waiting": waiting, "homework": task, "offers": offers, "last": last,
            "takeaway": {**took, "source": _source(s, took["source"])} if took else None, "goal": plan.GOALS[lesson["goal"]][0] if lesson and lesson["goal"] else None}


def _source(s, source: str | None) -> str:
    """Where a note comes from, for people: "lesson 2", "your game with Tomasz"."""
    kind, _, id = (source or "").partition(" ")
    if kind != "mistake":
        return source or ""
    foe = s.value("select g.foe from mistakes m join games g on g.id = m.game where m.id = ?", id)
    return f"your game with {memory.foe_name(foe, inside=True)}" if foe else "one of your positions"


def _offer(kind: str, title: str, line: str, button: str, act: str, **args) -> dict:
    return {"kind": kind, "title": title, "line": line, "button": button, "act": act, "args": args}


def _to_move(g: dict) -> bool:
    return (_start(g).turn == chess.WHITE) == ((len(json.loads(g["moves"])) % 2 == 0) == (g["you"] == "white"))


@router.get("/status")
async def status(request: Request) -> dict:
    room = _room(request)
    return {"llm": {"ready": room.llm.ready, "model": room.llm.model, "calls": room.llm.calls, "cost": round(room.llm.cost, 4), "trouble": room.llm.trouble},
            "voice": room.voice.status() if room.voice else {"ready": False}, "words": dict(room.writer.tally)}


@router.get("/settings")
async def settings(request: Request) -> dict:
    room = _room(request)
    saved = room.store.get("llm", {})
    return room.settings | {"llm": {"api": saved.get("api") or os.environ.get("API", ""), "model": room.llm.model, "has_key": room.llm.ready}}


@router.put("/settings")
async def save(request: Request) -> dict:
    """The key goes in and never comes out again."""
    room, body = _room(request), await request.json()
    if "llm" in body:
        old = room.store.get("llm", {})
        new = {k: str(v).strip() for k, v in body.pop("llm").items() if k in ("api", "key", "model") and v}
        if new.get("api", room.llm.api) != room.llm.api and "key" not in new:
            new["key"] = "-"  # a key belongs to one address; it is never sent along to a new one
        room.store.put("llm", old | new)
        await room.new_model()
    await room.handle({"t": "prefs", **body})
    return await settings(request)
