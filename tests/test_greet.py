"""Hello: said once a day, so it has to be right, and it has to be another one tomorrow."""

import random
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from luft import app
from luft.board import hints
from luft.store.db import Store
from luft.tutor import compose, greet

NOW = datetime(2026, 11, 19, 18, 30, tzinfo=UTC)  # a Thursday


def _room(seed: int = 1, name: str = "") -> SimpleNamespace:
    s, rng = Store(":memory:", now=lambda: NOW), random.Random(seed)
    return SimpleNamespace(store=s, rng=rng, settings={"name": name}, pick=lambda options: compose.pick(options, s.recent(n=compose.FAR), rng))


@contextmanager
def _before(s: Store, days: float):
    """So many days ago."""
    s.now = lambda: NOW - timedelta(days=days)
    yield
    s.now = lambda: NOW


def _game(s: Store, foe: str, result: str) -> None:
    s.add("games", started=s.stamp(), ended=s.stamp(), foe=foe, you="white", result=result)
    s.said("maren", "Until next time.")


def _says(room) -> str:
    text = greet.hello(room).fallback[0]
    room.store.said("maren", text)
    return text


def test_somebody_new_hears_who_she_is():
    room = _room()
    assert "Maren" in _says(room) and greet.hello(room) is None  # and not a second time when the page is loaded again


def test_who_has_talked_with_her_does_not_hear_her_name_again():
    """Yesterday they told her what they want, and played nothing. "I am Maren. What brings you here?" would be a slap."""
    for seed in range(12):
        room = _room(seed)
        with _before(room.store, 1):
            room.store.said("you", "I want to beat my brother in law")
            if seed % 2:
                room.store.add("notes", at=room.store.stamp(), kind="goal", text="I want to beat my brother in law", source="said")
        text = _says(room)
        assert "Maren" not in text and ("brother in law" in text and "yesterday" in text) == bool(seed % 2), text


def test_who_was_here_a_moment_ago_is_not_greeted():
    room = _room()
    with _before(room.store, 2 / 24):
        _game(room.store, "rosa", "won")
    assert greet.hello(room) is None


@pytest.mark.parametrize(("days", "kind", "said"), [(0.2, "again", ""), (1, "back", ""), (3, "back", ""), (5, "days", "five days"), (30, "long", "")])
def test_how_long_they_were_away(days, kind, said):
    for seed in range(20):
        room = _room(seed)
        with _before(room.store, days):
            _game(room.store, "rosa", "won")
        first = _says(room).split("\n")[0]
        fills = {"n": f"{int(days)}" if days > 10 else "five", "weeks": "four", "name": ""}
        assert first in hints.usable(compose.lines(f"hello_{kind}", **fills), {"evening"}), first
        assert "Good morning" not in first and ("days" not in first or not said or said in first.lower())


def test_what_she_remembers_is_so():
    """The last game against the right person, a run that is long enough, and a level that has really gone up."""
    seen = set()
    for seed in range(60):
        room = _room(seed)
        s = room.store
        with _before(s, 9):
            _game(s, "pekka", "lost")
            s.add("notes", at=s.stamp(), kind="about", text="I always lose my queen early", source="first lesson")
            s.put("levels", [{"at": s.stamp(), "level": 800}])
        with _before(s, 2):
            _game(s, "rosa", "won")
            s.put("levels", [*s.get("levels"), {"at": s.stamp(), "level": 861}])
            s.add("lessons", number=2, goal="fork", started=s.stamp(), ended=s.stamp())
        text, about = _says(room), s.get("hello_about")
        seen.add(about)
        rest = text.partition("\n")[2]
        assert {"game": "Rosa" in rest or "on Tuesday" in rest, "level": "60 points" in rest, "lesson": "one move that hits two things" in rest, "about": "I always lose my queen early" in rest or "i always" in rest.lower(), None: not rest}[about], text
        assert "Pekka" not in text and "wins in a row" not in text
    assert seen == {"game", "level", "lesson", "about", None}


def test_a_run_is_counted():
    room = _room(3)
    with _before(room.store, 1):
        for foe, result in (("rosa", "won"), ("pekka", "lost"), ("pekka", "won"), ("ines", "won"), ("ines", "won")):
            _game(room.store, foe, result)
    [run] = [r for r in greet._remarks(room) if r.about == "run"]
    assert all("three" in x.lower() for x in run.options)


def test_what_they_told_her_comes_back_once_and_not_the_same_kind_of_remark_twice():
    room = _room(5)
    s = room.store
    with _before(s, 20):
        _game(s, "rosa", "lost")
        s.add("notes", at=s.stamp(), kind="about", text="I panic when he attacks my king", source="first lesson")
    heard = []
    for day in range(15, 0, -1):
        with _before(s, day):
            heard.append(_says(room))
    rests = [h.partition("\n")[2] for h in heard]
    assert sum("panic when he attacks my king" in x.lower() for x in heard) == 1 and "about" not in [r.about for r in greet._remarks(room)]
    assert not any(a and b and ("Rosa" in a) == ("Rosa" in b) for a, b in zip(rests, rests[1:], strict=False))


def test_the_day_is_counted_where_they_sit(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    app._clock("Pacific/Auckland")
    assert NOW.astimezone().day == 20
    for nonsense in ("../../etc/passwd", "Moon/Base", "", None, 5):
        app._clock(nonsense)
    assert NOW.astimezone().day == 20
    app._clock("UTC")
    assert NOW.astimezone().day == 19
