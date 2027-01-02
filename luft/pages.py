"""JSON for the screens around the board: people, games, the map, the notebook, settings."""

from __future__ import annotations

import json
import os

import chess
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from luft.lessons import cards, level, plan, skills
from luft.lessons import today as today_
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

    return {"regulars": [one(p) for p in REGULARS], "visitors": [one(p) for p in VISITORS], "level": here["level"] if (here := _level(s))["known"] else level}


GAMES = ("select g.*, (select count(distinct m.fen) from mistakes m where m.game = g.id) as moments, "
         "(select count(distinct m.fen) from mistakes m where m.game = g.id and m.solved = 0 and m.told = 0 and m.fen not in (select fen from mistakes where game = g.id and (solved = 1 or told = 1))) as open from games g")


def _game(s, r: dict) -> dict:
    """One line in a list of games. `moves` counts full moves, `open` the moments nobody has talked about yet."""
    return {"id": r["id"], "at": r["started"], "when": memory.when(r["started"], s.now()), "foe": memory.foe_name(r["foe"]), "foe_id": r["foe"], "rating": r["foe_rating"], "you": r["you"],
            "result": r["result"], "reason": r["reason"], "moves": (len(json.loads(r["moves"])) + 1) // 2, "moments": r["moments"], "open": r["open"], "curve": json.loads(r["curve"]), "first": today_.start(r).ply(), "lesson": r["lesson"] is not None}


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
    b, moves = today_.start(g), []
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


@router.delete("/moments/{id}")
async def forget_moment(id: int, request: Request) -> dict:
    """A moment, what they said about it, and the position that would come back because of it."""
    sql = _room(request).store.sql
    sql.execute("delete from cards where mistake=?", (id,))
    sql.execute("delete from mistakes where id=?", (id,))
    return {"ok": True}


@router.get("/lessons")
async def lessons(request: Request) -> dict:
    """The next lesson and the ones that were."""
    s = _room(request).store
    past = [{"number": r["number"], "when": memory.when(r["started"], s.now()), "goal": "getting to know each other" if r["number"] == 1 else plan.GOALS[r["goal"]][0] if r["goal"] else None, "why": r["why"], "takeaway": r["takeaway"], "own_words": bool(r["own_words"]),
             "homework": s.row("select text, target, done, checked is not null as checked from homework where lesson = ?", r["id"]), "steps": json.loads(r["steps"])}
            for r in s.rows("select * from lessons where ended is not null order by id desc")]
    if not past:
        return {"number": 1, "goal": None, "past": []}
    g = plan.next_goal(s)
    return {"number": len(past) + 1, "goal": {"skill": g.skill, "what": g.what, "habit": g.habit, "why": g.why.text, "again": g.again}, "homework": today_.homework_now(s), "past": past}


@router.get("/positions")
async def positions(request: Request) -> dict:
    """Moments from the student's own games: due now, coming back later, and learned. What is in them stays a secret."""
    s = _room(request).store
    rows = s.rows("select c.id, c.fen, c.stage, c.due, m.at, g.foe, g.you from cards c left join mistakes m on m.id = c.mistake left join games g on g.id = m.game order by c.due limit 200")
    out = [{"id": r["id"], "fen": r["fen"], "you": "white" if r["fen"].split()[1] == "w" else "black", "foe": memory.foe_name(r["foe"]), "when": memory.when(r["at"], s.now()) if r["at"] else None, "stage": r["stage"],
            "state": "learned" if r["stage"] >= len(cards.STAGES) else "waiting" if r["due"] <= s.stamp() else "coming", "due": memory.ahead(r["due"], s.now())} for r in rows]
    themes = [{"id": id, "name": skills.NAMES[id], "what": plan.GOALS[id][0]} for id in THEMES]
    return {"cards": out, "waiting": cards.waiting(s), "homework": today_.homework_now(s), "themes": themes}


THEMES = ("loose", "fork", "pin", "skewer", "backrank", "mate", "discovered", "threats", "calculation", "endgame", "planning")


@router.get("/today")
async def today(request: Request) -> dict:
    """What the home screen offers: one thing to do now, chosen by code, and what else is waiting."""
    room = _room(request)
    s = room.store
    row = s.row(f"{GAMES} where result in ('won', 'lost', 'drawn') order by id desc limit 1")
    lesson = s.row("select number, goal from lessons where ended is not null order by id desc limit 1")
    took = s.row("select text, source from notes where kind='takeaway' order by id desc limit 1")
    return {"name": room.settings["name"], **_level(s), "lessons": lesson["number"] if lesson else 0, "waiting": cards.waiting(s), "homework": today_.homework_now(s), "offers": today_.offers(s, room.rating), "last": _game(s, row) if row else None,
            "takeaway": {**took, "source": _source(s, took["source"])} if took else None, "goal": plan.GOALS[lesson["goal"]][0] if lesson and lesson["goal"] else None}


def _source(s, source: str | None) -> str:
    """Where a note comes from, for people: "lesson 2", "your game with Tomasz"."""
    kind, _, id = (source or "").partition(" ")
    if kind != "mistake":
        return source or ""
    foe = s.value("select g.foe from mistakes m join games g on g.id = m.game where m.id = ?", id)
    return f"your game with {memory.foe_name(foe, inside=True)}" if foe else "one of your positions"


@router.get("/status")
async def status(request: Request) -> dict:
    room = _room(request)
    return {"llm": {"ready": room.llm.ready, "model": room.llm.model, "calls": room.llm.calls, "cost": round(room.llm.cost, 4), "trouble": room.llm.trouble},
            "voice": room.voice.status() if room.voice else {"ready": False}, "words": dict(room.writer.tally)}


@router.get("/copy")
async def copy(request: Request) -> Response:
    """Everything she knows, as one SQLite file. Put it back as luft.db and she remembers."""
    s = _room(request).store
    return Response(s.copy(), media_type="application/vnd.sqlite3", headers={"Content-Disposition": f'attachment; filename="luft-{s.now():%Y-%m-%d}.db"', "Cache-Control": "no-store"})


@router.delete("/everything")
async def erase(request: Request) -> dict:
    """Forget the student. (A browser never lets another site send a DELETE here.)"""
    await _room(request).erase()
    return {"erased": True}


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
