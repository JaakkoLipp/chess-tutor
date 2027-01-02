"""The server: one page, one WebSocket, a handful of plain JSON endpoints. One student, any number of open browsers."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from luft import home, pages
from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.room import Room
from luft.scenes.lobby import Lobby
from luft.store.db import Store
from luft.tutor.llm import LLM

log = logging.getLogger("luft")
WEB = Path(os.environ.get("LUFT_WEB", Path(__file__).parent.parent / "web" / "dist"))


def model_settings(store: Store) -> tuple[str, str, str]:
    """Where the words come from. What was set in the app wins over the environment."""
    saved = store.get("llm", {})
    return (saved.get("api") or os.environ.get("API") or "https://openrouter.ai/api/v1",
            (saved.get("key") or os.environ.get("API_KEY") or "").removeprefix("-"),
            saved.get("model") or os.environ.get("LLM") or "deepseek/deepseek-v4.1-flash-1214")


def _voice():
    """Speech is optional: without its models Luft works in text."""
    try:
        from luft.voice import Voice

        return Voice()
    except Exception as e:  # a missing library or model must not keep the board from opening
        log.warning("no voice: %s", e)
        return None


@asynccontextmanager
async def life(app: FastAPI):
    store = Store(home.HOME / "luft.db")
    analyst = await Analyst(slots=int(os.environ.get("LUFT_ENGINES", "2"))).start()
    people = await asyncio.to_thread(lambda: People(home.fetch("maia")))
    llm = LLM(*model_settings(store))
    voice = await asyncio.to_thread(_voice)
    app.state.room = room = Room(store, analyst, people, llm, voice)
    await room.push(Lobby(room))
    yield
    for task in list(room.tasks):
        task.cancel()
    await llm.close()
    await analyst.close()


app = FastAPI(title="Luft", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


def room(request: Request | WebSocket) -> Room:
    return request.app.state.room


@app.middleware("http")
async def headers(request: Request, call_next):
    """Nothing here is meant to be embedded, sniffed or fetched by another site."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _same_origin(ws: WebSocket) -> bool:
    """A page on another site must not be able to talk to the tutor through the student's browser."""
    origin = ws.headers.get("origin")
    return origin is None or origin.split("://", 1)[-1] == ws.headers.get("host") or origin in os.environ.get("LUFT_ORIGINS", "").split(",")


def _clock(zone: str | None) -> None:
    """Days are counted where the student sits. "Yesterday" and "good evening" would be wrong in a container that runs on UTC."""
    if not isinstance(zone, str) or zone == os.environ.get("TZ") or not hasattr(time, "tzset"):
        return
    try:
        ZoneInfo(zone)
    except (KeyError, ValueError, OSError):  # not a place on this earth
        return
    os.environ["TZ"] = zone
    time.tzset()


@app.websocket("/ws")
async def talk(ws: WebSocket) -> None:
    if not _same_origin(ws):
        return await ws.close(4403)
    await ws.accept()
    r = room(ws)

    async def send(msg: dict) -> None:
        await ws.send_text(json.dumps(msg))

    r.listeners.add(send)
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            if msg.get("t") == "hello":
                _clock(msg.get("zone"))
                await send(r.state())
                await send({"t": "log", "entries": r.log()})
                r.spawn(r.hello())
            else:
                r.spawn(r.handle(msg))
    except (WebSocketDisconnect, json.JSONDecodeError):
        pass
    finally:
        r.listeners.discard(send)


# -- voice --------------------------------------------------------------------------------------------------------------------


@app.post("/api/listen")
async def listen(request: Request) -> JSONResponse:
    """Speech in (16-bit mono PCM), text out."""
    voice = room(request).voice
    if voice is None:
        raise HTTPException(503, "Speech is not set up.")
    audio = await request.body()
    if len(audio) > 6_000_000:
        raise HTTPException(413, "That was too long. Half a minute is plenty.")
    rate = int(request.query_params.get("rate", 16000))
    return JSONResponse({"text": await voice.hear(audio, rate)})


@app.get("/api/voice/{clip}")
async def voice(clip: str, request: Request) -> Response:
    """The sound of a sentence. Waits until it has been spoken."""
    task = room(request).clips.get(clip)
    if task is None:
        raise HTTPException(404)
    try:
        audio, kind = await asyncio.wait_for(asyncio.shield(task), 20)
    except Exception as e:
        raise HTTPException(503, "No sound for this one.") from e
    return Response(audio, media_type=kind, headers={"Cache-Control": "private, max-age=3600"})


# -- pages ----------------------------------------------------------------------------------------------------------------------

app.include_router(pages.router)

if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


@app.get("/{path:path}")
async def page(path: str) -> Response:
    """Files of the built web app; everything else is the app itself."""
    file = (WEB / path).resolve()
    if path and file.is_file() and WEB.resolve() in file.parents:
        return FileResponse(file)
    if path.startswith("api/"):
        raise HTTPException(404)
    if not (WEB / "index.html").exists():
        return Response("The web app has not been built yet: cd web && npm install && npm run build", media_type="text/plain")
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
