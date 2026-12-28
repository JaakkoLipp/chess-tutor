import random
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from luft.pages import forget_moment, notebook
from luft.store import memory
from luft.store.db import Store
from luft.tutor import compose

NOW = datetime(2026, 12, 24, 18, 0, tzinfo=UTC)  # a Thursday
FEN = "6k1/5ppp/8/8/8/8/q4PPP/1R4K1 b - - 0 1"


def store_with(days_ago: int, idea: str = "backrank", foe: str = "rosa") -> Store:
    s = Store(":memory:", now=lambda: NOW - timedelta(days=days_ago))
    g = s.add("games", started=s.stamp(), foe=foe, you="black", result="lost")
    s.add("mistakes", game=g, ply=40, at=s.stamp(), source="game", fen=FEN, played="a2a1", idea=idea, kind="allowed", family="missed_threat")
    s.now = lambda: NOW
    return s


def test_names_the_day_like_a_person():
    said = {0: "earlier today", 1: "yesterday", 2: "on Tuesday", 6: "on Friday", 8: "last week", 21: "three weeks ago", 100: "in September"}
    for days, words in said.items():
        assert memory.when(NOW - timedelta(days=days), NOW) == words


def test_remembers_the_same_problem_from_another_game():
    s = store_with(2)
    [m] = memory.similar(s, "backrank", not_game=99)
    assert m.text == "On Tuesday, against Rosa, your king was stuck on the back rank."
    assert memory.similar(s, "fork") == [] and memory.similar(s, "backrank", not_game=1) == []


def test_only_lets_true_memories_through():
    [m] = memory.similar(store_with(2), "backrank")
    assert memory.check("Same corner your king was stuck in on Tuesday, against Rosa.", [m]) == []
    assert memory.check("Same problem as on Monday.", [m])
    assert memory.check("You did this against Pekka, on Tuesday.", [m])
    assert memory.check("You always do this.", [])
    assert memory.check("That is the third time.", [])
    assert memory.check("What does Rosa want?", [], here="Rosa") == []
    assert memory.check("What were you hoping for?", []) == []


def test_what_the_student_said_is_not_made_up():
    told = "i want to stop losing pieces for nothing"
    assert memory.check("You say you were 'busy'. Busy with what, I wonder?", [], told=told)
    assert memory.check("You said the move was already possible.", [], told=told)
    assert memory.check("You mentioned the queen on h5.", [], told=told)
    assert memory.check("You said you want to stop losing pieces.", [], told=told) == []
    assert memory.check("You said it yourself: losing pieces for nothing.", [], told=told) == []
    assert memory.check("Did you say anything to yourself before the knight moved?", [], told=told) == []


def test_an_old_database_catches_up(tmp_path):
    import sqlite3

    old = sqlite3.connect(tmp_path / "old.db")
    old.execute("create table games(id integer primary key, started text not null, ended text, foe text not null, foe_rating integer, you text not null, start_fen text, result text, reason text, moves text not null default '[]', lesson integer)")
    old.execute("insert into games(started, foe, you) values ('2026-01-01', 'rosa', 'white')")
    old.commit()
    old.close()
    assert Store(tmp_path / "old.db").row("select curve from games") == {"curve": "[]"}


def test_a_sentence_goes_into_the_notebook_once():
    s = Store(":memory:", now=lambda: NOW)
    for text, source in (("want to reach 1000", "said"), ("I want to reach 1000 this year", "first lesson"), ("beat my brother", "said")):
        memory.keep(s, "goal", text, source)
    assert [r["text"] for r in s.rows("select text from notes order by id")] == ["want to reach 1000", "beat my brother"]


def test_an_echo_has_to_be_their_word():
    assert memory.check("Ordinary, you said. What were you looking at?", [], told="It looked ok to me, like a normal capture.")
    assert memory.check("A normal capture, you said. What were you looking at?", [], told="It looked ok to me, like a normal capture.") == []


# -- a copy, and starting again ------------------------------------------------------------------------------------------------


def test_a_copy_holds_everything_but_the_key(tmp_path):
    s = Store(tmp_path / "luft.db")
    s.said("you", "hello")
    s.put("llm", {"api": "https://example.org", "key": "secret-key", "model": "m"})
    s.put("settings", {"name": "Kim"})
    data = s.copy()
    assert data.startswith(b"SQLite format 3") and b"secret-key" not in data
    (tmp_path / "copy.db").write_bytes(data)
    back = Store(tmp_path / "copy.db")
    assert back.recent("you") == ["hello"] and back.get("settings") == {"name": "Kim"} and back.get("llm") is None
    assert s.get("llm")["key"] == "secret-key"  # the original is untouched


def test_erasing_forgets_the_student_and_keeps_the_settings(tmp_path):
    s = Store(tmp_path / "luft.db")
    game = s.add("games", started=s.stamp(), foe="tomasz", you="white", moves=["e2e4"])
    m = s.add("mistakes", game=game, ply=0, at=s.stamp(), source="game", fen="x", played="e2e4")
    s.add("cards", mistake=m, fen="x", idea="fork", answer="e2e4", due=s.stamp(), created=s.stamp())
    s.said("you", "a sentence nobody else may read")
    s.put("rating", 900)
    s.put("settings", {"pace": 0.9})
    s.erase()
    for r in s.rows("select name from sqlite_master where type = 'table' and name not in ('kv', 'sqlite_sequence')"):
        assert s.value(f"select count(*) from {r['name']}") == 0
    assert s.get("rating") is None and s.get("settings") == {"pace": 0.9}
    s.sql.execute("pragma wal_checkpoint(truncate)")
    assert b"nobody else may read" not in (tmp_path / "luft.db").read_bytes()  # gone from the file as well


@pytest.mark.asyncio
async def test_a_moment_that_is_crossed_out_does_not_come_back():
    """The mistake, what they said about it, and the position that waits because of it."""
    s = Store(":memory:")
    ids = [s.add("mistakes", ply=3, at=s.stamp(), source="game", fen=FEN, played="a2a1", idea="loose", kind="allowed", words=w, pieces="[]") for w in ("i did not look", "too fast")]
    for i in ids:
        s.add("cards", mistake=i, fen=FEN, idea="loose", answer="a2e6", due=s.stamp(), created=s.stamp())
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(room=SimpleNamespace(store=s))))
    await forget_moment(ids[0], request)
    assert [m["words"] for m in (await notebook(request))["mistakes"]] == ["too fast"]
    assert [r["mistake"] for r in s.rows("select mistake from cards")] == ids[1:]


def test_the_same_thinking_comes_back_with_their_own_words():
    """The move is another one, and the thinking error is the same: then she has what they said about it that day."""
    s = store_with(2)
    s.set("mistakes", 1, error="grabbed_material", words="It was just standing there for free. I didn't think at all.")
    assert memory.alike(s, "grabbed_material", 99) is None  # nobody has been sure about that one
    s.set("mistakes", 1, sure=1)
    m = memory.alike(s, "grabbed_material", 99)
    assert m.data["quote"] == "It was just standing there for free" and m.foe == "Rosa" and m.when == "on Tuesday"
    assert memory.alike(s, "grabbed_material", 1) is None and memory.alike(s, "stopped_early", 99) is None  # this very game, and another error
    for seed in range(24):
        line = compose.echo(m, random.Random(seed), first="queen takes d5" if seed % 2 else "")
        assert "It was just standing there for free" in line and "Rosa" in line and "on tuesday" in line.lower() and memory.check(line, [m]) == []
        assert ("ueen takes d5" in line) == bool(seed % 2)
    memory.link(s, m)
    assert memory.alike(s, "grabbed_material", 99) is None  # she has brought that one up already


@pytest.mark.parametrize("words", ["idk", "was that bad?", "I'm so stupid, I just took it", "he said \"take it\" and i did", "well " * 20])
def test_not_everything_is_worth_quoting(words):
    s = store_with(2)
    s.set("mistakes", 1, error="grabbed_material", words=words, sure=1)
    assert memory.alike(s, "grabbed_material", 99) is None


def test_the_day_and_the_name_are_in_every_link():
    [m] = memory.similar(store_with(2), "backrank")
    said = {compose.connect(m, random.Random(seed)) for seed in range(60)}
    assert len(said) > 6 and all("Rosa" in t and "uesday" in t and memory.check(t, [m]) == [] for t in said)


def test_an_old_game_is_not_brought_up_twice_in_a_row():
    s = store_with(2)
    m = memory.same_way(s, "fork", "", 99) or memory.Memory("mistake", "x", "on Tuesday", (1,), "Rosa", {})
    assert not memory.just_linked(s)
    s.said("maren", "This was in your game with Rosa on Tuesday, too.")
    memory.link(s, m)
    assert memory.just_linked(s)
    for i in range(40):
        s.said("maren", f"line {i}")
    assert not memory.just_linked(s)
