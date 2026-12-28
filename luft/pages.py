"""JSON for the screens around the board: people, games, the map, the notebook, settings."""

from __future__ import annotations

import json
import os

import chess
from fastapi import APIRouter, HTTPException, Request

from luft.lessons import cards, skills
from luft.opponents.roster import REGULARS, VISITORS
from luft.store import memory

router = APIRouter(prefix="/api")


def _room(request: Request):
    return request.app.state.room


@router.get("/people")
async def people(request: Request) -> dict:
    s = _room(request).store
    level = _room(request).rating

    def one(p) -> dict:
        score = memory.record(s, p.id)
        return {"id": p.id, "name": p.name, "rating": p.rating or max(600, level + 60), "job": p.job, "line": p.line, "visitor": p.visitor, "attacks": skills.NAMES.get(p.attacks) if p.attacks else None,
                "record": {k: score.data[k] for k in ("won", "lost", "drawn")} if score else None}

    return {"regulars": [one(p) for p in REGULARS], "visitors": [one(p) for p in VISITORS], "level": level}


@router.get("/games")
async def games(request: Request) -> list[dict]:
    s = _room(request).store
    rows = s.rows("select g.*, (select count(*) from mistakes m where m.game = g.id) as moments from games g where moves != '[]' order by id desc limit 200")
    return [{"id": r["id"], "at": r["started"], "when": memory.when(r["started"], s.now()), "foe": memory.foe_name(r["foe"]), "foe_id": r["foe"], "rating": r["foe_rating"], "you": r["you"],
             "result": r["result"], "reason": r["reason"], "moves": len(json.loads(r["moves"])), "moments": r["moments"]} for r in rows]


@router.get("/games/{id}")
async def game(id: int, request: Request) -> dict:
    s = _room(request).store
    g = s.row("select * from games where id=?", id)
    if not g:
        raise HTTPException(404)
    b, moves = chess.Board(g["start_fen"]) if g["start_fen"] else chess.Board(), []
    for uci in json.loads(g["moves"]):
        m = chess.Move.from_uci(uci)
        moves.append({"san": b.san(m), "uci": uci})
        b.push(m)
        moves[-1]["fen"] = b.fen()
    told = s.rows("select id, ply, idea, family, words, solved, win_before, win_after from mistakes where game=? order by ply", id)
    return {"id": id, "foe": memory.foe_name(g["foe"]), "foe_id": g["foe"], "you": g["you"], "result": g["result"], "reason": g["reason"], "start": g["start_fen"], "moves": moves, "moments": told}


@router.get("/map")
async def map_(request: Request) -> dict:
    s = _room(request).store
    return {"level": _room(request).rating, "skills": [{"id": k.id, "name": k.name, "rating": round(k.rating), "n": k.n, "sure": round(k.sure, 2), "trend": round(k.trend)} for k in skills.everything(s)]}


@router.get("/notebook")
async def notebook(request: Request) -> dict:
    """Everything Maren knows about the student, with where it comes from. Nothing is kept anywhere else."""
    s = _room(request).store
    now = s.now()
    notes = [{"id": n["id"], "kind": n["kind"], "text": n["text"], "when": memory.when(n["at"], now), "source": n["source"]} for n in s.rows("select * from notes order by id desc")]
    errors = s.rows("select family, error, count(*) as n from mistakes where words != '' group by family, error order by n desc")
    lately = [{"id": m["id"], "when": memory.when(m["at"], now), "foe": memory.foe_name(m["foe"]), "what": memory.HAPPENED[m["idea"] or "quiet"], "words": m["words"], "solved": bool(m["solved"]), "game": m["game"], "ply": m["ply"]}
              for m in s.rows("select m.*, g.foe from mistakes m left join games g on g.id = m.game order by m.at desc limit 40")]
    return {"notes": notes, "errors": errors, "mistakes": lately, "waiting": cards.waiting(s)}


@router.delete("/notebook/{id}")
async def forget(id: int, request: Request) -> dict:
    _room(request).store.sql.execute("delete from notes where id=?", (id,))
    return {"ok": True}


@router.get("/today")
async def today(request: Request) -> dict:
    """What the home screen offers: one main thing to do, and what is waiting."""
    room = _room(request)
    s = room.store
    return {"name": room.settings["name"], "waiting": cards.waiting(s), "lessons": s.value("select count(*) from lessons where ended is not null"),
            "homework": s.row("select id, text, target, done from homework where checked is null order by id desc limit 1"),
            "takeaway": s.value("select text from notes where kind='takeaway' order by id desc limit 1"),
            "last": s.row("select foe, result, you from games where result is not null order by id desc limit 1"), "level": room.rating}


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
