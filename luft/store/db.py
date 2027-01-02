"""One SQLite file for one student. Plain SQL, no ORM.

Times are stored in UTC. `Store.now` can be replaced in tests, so a student can come back "on Tuesday".
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SCHEMA = """
create table if not exists kv(key text primary key, value text not null);
create table if not exists games(
  id integer primary key, started text not null, ended text, foe text not null, foe_rating integer, you text not null,
  start_fen text, result text, reason text, moves text not null default '[]', lesson integer,
  curve text not null default '[]');
create table if not exists mistakes(
  id integer primary key, game integer references games(id), ply integer, at text not null, source text not null,
  fen text not null, played text not null, reply text, better text, idea text, kind text,
  win_before real, win_after real, ms integer,
  family text, error text, words text, hints integer default 0, solved integer default 0, told integer default 0, pieces text not null default '[]', plain text, sure integer default 0);
create table if not exists cards(
  id integer primary key, mistake integer references mistakes(id), fen text not null, idea text not null,
  answer text not null, stage integer not null default 0, due text not null, created text not null);
create table if not exists attempts(
  id integer primary key, at text not null, source text not null, ref text, skill text not null, rating integer,
  right integer not null, ms integer, hints integer default 0, lesson integer);
create table if not exists said(
  id integer primary key, at text not null, who text not null, act text, text text not null, scene text, game integer);
create table if not exists lessons(
  id integer primary key, started text not null, ended text, number integer not null, goal text, why text,
  takeaway text, own_words integer default 0, steps text not null default '[]');
create table if not exists homework(
  id integer primary key, lesson integer references lessons(id), at text not null, kind text not null, text text not null,
  target integer not null, done integer not null default 0, data text not null default '{}', checked text);
create table if not exists notes(
  id integer primary key, at text not null, kind text not null, text text not null, source text);
create index if not exists said_who on said(who, id);
create index if not exists cards_due on cards(due);
"""


class Store:
    def __init__(self, path: Path | str, now: Callable[[], datetime] | None = None):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.sql = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.sql.row_factory = sqlite3.Row
        self.sql.execute("pragma journal_mode=wal")
        self.sql.executescript(SCHEMA)
        self._catch_up()
        self.now = now or (lambda: datetime.now(UTC))

    def _catch_up(self) -> None:
        """A database from an older version gets the columns that have been added to the schema since."""
        wanted = sqlite3.connect(":memory:")
        wanted.executescript(SCHEMA)
        for (table,) in wanted.execute("select name from sqlite_master where type = 'table'").fetchall():
            have = {c[1] for c in self.sql.execute(f"pragma table_info({table})")}
            for _, name, kind, required, default, _ in wanted.execute(f"pragma table_info({table})").fetchall():
                if name not in have:
                    rule = f" not null default {default}" if required and default is not None else f" default {default}" if default is not None else ""
                    self.sql.execute(f"alter table {table} add column {name} {kind}{rule}")
        wanted.close()

    # -- small helpers ------------------------------------------------------------------------------------------------

    def stamp(self, **later: float) -> str:
        return (self.now() + timedelta(**later)).astimezone(UTC).isoformat(timespec="seconds")

    def rows(self, query: str, *args: Any) -> list[dict]:
        return [dict(r) for r in self.sql.execute(query, args)]

    def row(self, query: str, *args: Any) -> dict | None:
        r = self.sql.execute(query, args).fetchone()
        return dict(r) if r else None

    def value(self, query: str, *args: Any) -> Any:
        r = self.sql.execute(query, args).fetchone()
        return r[0] if r else None

    def add(self, table: str, **fields: Any) -> int:
        fields = {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in fields.items()}
        marks = ",".join("?" * len(fields))
        return self.sql.execute(f"insert into {table}({','.join(fields)}) values({marks})", tuple(fields.values())).lastrowid

    def set(self, table: str, id: int, **fields: Any) -> None:
        fields = {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in fields.items()}
        self.sql.execute(f"update {table} set {','.join(f'{k}=?' for k in fields)} where id=?", (*fields.values(), id))

    # -- settings and profile -----------------------------------------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        v = self.value("select value from kv where key=?", key)
        return default if v is None else json.loads(v)

    def put(self, key: str, value: Any) -> None:
        self.sql.execute("insert into kv values(?,?) on conflict(key) do update set value=excluded.value", (key, json.dumps(value)))

    def copy(self) -> bytes:
        """The whole file as it is now, without the key for the language model."""
        out = sqlite3.connect(":memory:")
        self.sql.backup(out)
        out.execute("delete from kv where key = 'llm'")
        out.commit()
        out.execute("vacuum")
        data = out.serialize()
        out.close()
        return data

    def erase(self) -> None:
        """Forget the student. What stays is how the app is set up: the settings and where the words come from."""
        tables = [r["name"] for r in self.rows("select name from sqlite_master where type = 'table' and name not like 'sqlite_%' and name != 'kv'")]
        self.sql.execute("pragma foreign_keys = off")
        self.sql.execute("begin")
        for table in tables:
            self.sql.execute(f"delete from {table}")
        self.sql.execute("delete from kv where key not in ('settings', 'llm')")
        self.sql.execute("commit")
        self.sql.execute("vacuum")

    # -- conversation -------------------------------------------------------------------------------------------------

    def said(self, who: str, text: str, act: str | None = None, scene: str | None = None, game: int | None = None) -> int:
        return self.add("said", at=self.stamp(), who=who, act=act, text=text, scene=scene, game=game)

    def last_act(self) -> str | None:
        """What kind of line Maren said last."""
        return self.value("select act from said where who = 'maren' order by id desc limit 1")

    def recent(self, who: str | Iterable[str] = "maren", n: int = 60) -> list[str]:
        """The latest lines, newest first."""
        who = [who] if isinstance(who, str) else list(who)
        marks = ",".join("?" * len(who))
        return [r["text"] for r in self.rows(f"select text from said where who in ({marks}) order by id desc limit ?", *who, n)]
