"""The talk after the game: one sentence about it, then the two or three moments that decided it, each as a conversation."""

from __future__ import annotations

import json
import re

import chess

from luft.board import words
from luft.board.judge import judge
from luft.board.model import Fact, Names
from luft.lessons import plan, skills
from luft.opponents.roster import EVERYONE
from luft.scenes import asked, talk
from luft.scenes.base import CLEAR, Button, Scene, View, place
from luft.scenes.moment import Moment
from luft.store import memory
from luft.store.memory import number
from luft.tutor import compose, glossary
from luft.tutor.speak import Brief

MOST = 3
LOST = 20  # a chance to win below which a game counts as decided
SHORT, LONG = 4, 14  # own moves: too few to ask where the game turned, and enough to ask where it was hardest
_FINE = re.compile(r"\bopening\b[^.?!]{0,30}\b(?:fine|good|ok|okay|well|alright|great|comfortable|level|equal|nice)\b|\b(?:fine|good|ok|okay|comfortable|at home|happy|liked)\b[^.?!]{0,30}\bopening\b", re.I)
_SPOT = re.compile(r"\b(?:when|where|after|before|opening|end ?game|middle ?game|(?:first|last|\d+(?:th|st|nd|rd)?) moves?|move \w+|lost|took|takes?|attack\w*|check\w*|mat(?:e|ed|ing)|trad\w*|castl\w*|blunder\w*|mistake)\b", re.I)
_THAT_ONE = re.compile(r"\b(?:again|once more|this one|that one|the same)\b", re.I)
_EVERYTHING = re.compile(r"^\W*(?:(?:oh|well|hm+|um+|honestly|uh|probably|i think|maybe|like)\W+)*(?:all of (?:it|them)|everything|the (?:whole|entire) (?:game|thing)|every move|everywhere|all(?: the time)?|(?:from )?start to finish)\b", re.I)
_NOT_FINE = re.compile(r"\b(?:not|n't|never|bad|badly|lost|wrong|worse)\b[^.?!]{0,20}\bopening\b|\bopening\b[^.?!]{0,20}\b(?:not|n't|bad|badly|lost|wrong|worse)\b", re.I)


_BECAUSE = re.compile(r"\b(?:because|forgot|did(?:n'?t| not) (?:see|look|notice|think|check|realis|realiz)|missed|overlooked|thought|wanted|was (?:trying|planning|going))\b", re.I)


class Review(Scene):
    name = "review"

    def __init__(self, room, game: int, straight: bool = False):
        """`straight`: they come directly from the game, and she has just said how many moments there are."""
        super().__init__(room)
        self.straight = straight
        s = room.store
        self.g = s.row("select * from games where id=?", game)
        p = EVERYONE[self.g["foe"]]
        self.you = self.g["you"] == "white"
        self.who = Names(self.you, p.name, p.he, p.him, p.his)
        self.moves = [chess.Move.from_uci(u) for u in json.loads(self.g["moves"])]
        rows = sorted(memory.moments(s, game), key=lambda r: r["win_after"] - r["win_before"])
        waiting = [r for r in rows if not r["told"] and not r["solved"]]
        open_ = (waiting or [r for r in rows if not (r["told"] and r["solved"])])[:MOST]
        self.rest = max(0, len(waiting) - MOST)  # three are enough for one sitting
        self.moments = sorted(open_, key=lambda r: r["ply"])
        self.all = rows
        self.good = next((x for x in reversed(s.get("good", [])) if x["game"] == game), None)
        self.at, self.ply, self.over = -1, len(self.moves), False
        self.old: dict | None = None  # a solved moment they have just named

    # -- what the student sees ------------------------------------------------------------------------------------------

    @property
    def names(self) -> Names:
        return self.who

    @property
    def heading(self) -> str:
        return f"After the game with {self.who.foe}"

    @property
    def game_id(self) -> int | None:
        return self.g["id"]

    def board_at(self, ply: int) -> chess.Board:
        b = chess.Board(self.g["start_fen"]) if self.g["start_fen"] else chess.Board()
        for m in self.moves[:ply]:
            b.push(m)
        return b

    def view(self) -> View:
        return View(self.board_at(self.ply), self.you)

    def buttons(self) -> list[Button]:
        if self.over or not self.moments:
            return [Button("rematch", "Play again", "primary"), Button("leave", "Leave")]
        return [Button("next", "Show me" if self.at < 0 else "Next moment", "primary"), Button("leave", "Leave it for today")]

    def extra(self) -> dict:
        b, moves = self.board_at(0), []
        for m in self.moves:
            moves.append({"san": b.san(m), "uci": m.uci()})
            b.push(m)
            moves[-1]["fen"] = b.fen()
        p = EVERYONE[self.g["foe"]]
        return {"game": {"id": self.g["id"], "you": self.g["you"], "moves": moves, "result": self.g["result"], "reason": self.g["reason"], "start": self.g["start_fen"],
                         "foe": {"id": p.id, "name": p.name, "rating": self.g["foe_rating"], "job": p.job, "line": p.line, "visitor": p.visitor}},
                "review": {"curve": json.loads(self.g["curve"]), "ply": self.ply, "moments": [{"ply": r["ply"], "solved": bool(r["solved"]), "id": r["id"]} for r in self.all], "good": self.good["ply"] if self.good else None}}

    # -- the talk ---------------------------------------------------------------------------------------------------------

    def _line(self, kind: str, **words_: str) -> str:
        return self.room.pick(compose.lines(kind, foe=self.who.foe, **words_))

    async def _tell(self, act: str, text: str, facts: tuple[Fact, ...] = (), cues: list | None = None, now: chess.Board | None = None) -> None:
        await self.room.tell(Brief(act=act, job="", by_hand=True, facts=facts, names=self.who, now=now or self.board_at(self.ply), fallback=(text,)), cues=cues)
        await self.room.show()

    async def enter(self) -> None:
        """She has her moments, but she asks first which ones the student has."""
        n = len(self.moments)
        await self.room.show()
        if not n:
            return await self._tell("review", self._line("talked" if any(r["told"] for r in self.all) else "no_notes"))
        text = "" if self.straight else compose.moments([chess.Board(r["fen"]).fullmove_number for r in self.moments], number(n), self.room.store.recent(n=compose.FAR), self.room.rng)
        own = len(self.moves[int(self.board_at(0).turn != self.you) :: 2])
        if own < SHORT or n == 1:  # nobody has to look for a turning point in three moves, and with a single one there is nothing to choose
            if text:
                await self._tell("review", text, (Fact("count", "moment", text, 0),))
            return await self._go_on()
        asks = [*compose.lines("where_turned", foe=self.who.foe), *(compose.lines("where_turned_long", foe=self.who.foe) if own >= LONG else ())]
        await self._tell("review", f"{text}\n{self.room.pick(asks)}".strip(), (Fact("count", "moment", text, 0),) if text else ())

    def _theirs(self, text: str, rows: list[dict] | None = None) -> dict | None:
        """The moment they have in mind, if it is one of hers: by its number, by the move they name, or by what happened there ("when he forked me")."""
        idea = None if re.search(r"\blost (?:my|a|the)\b", text, re.I) else skills.named(text)  # "when I lost my queen" is one certain move, and the board knows which
        for r in self.moments if rows is None else rows:
            if idea and idea == r["idea"]:
                return r
            before = chess.Board(r["fen"])
            n = before.fullmove_number
            if re.search(rf"\bmove (?:number )?(?:{n}|{number(n)})\b", text, re.I):
                return r
            named = {m for x in words.read_moves(text, before) if len(x.own_moves) <= 2 for m in x.own_moves}
            if named & {chess.Move.from_uci(u) for u in (r["played"], r["better"]) if u}:
                return r
        return None

    def _turned(self, i: int) -> tuple[str, dict | None]:
        """They say where the game turned. If it was decided before that, she knows when: the curve is in the notebook."""
        curve = json.loads(self.g["curve"])
        if i >= len(curve) or curve[i] is None or curve[i] > LOST:
            return "", None
        j = i
        while j and curve[j - 1] is not None and curve[j - 1] <= LOST:
            j -= 1
        rows = [r for r in self.moments if r["ply"] - self.board_at(0).ply() <= j]
        if j < 1 or not rows:
            return "", None
        row = max(rows, key=lambda r: r["ply"])
        since = self.board_at(i).fullmove_number - chess.Board(row["fen"]).fullmove_number  # from the move that decided it to the one they name
        return (self._line("turned_before", n=f"{number(since)} {'move' if since == 1 else 'moves'}", at=words.number(self.board_at(i).fullmove_number)) if since else self._line("mine_too")), row

    def _start_was_fine(self, text: str) -> str:
        """"The opening was fine." So it was, or she says nothing."""
        curve = json.loads(self.g["curve"])
        if not _FINE.search(text) or _NOT_FINE.search(text):
            return ""
        level = next((i for i, w in enumerate(curve) if w is None or w < 40 or i and curve[i - 1] is not None and curve[i - 1] - w > 12), len(curve)) - 1
        n = self.board_at(max(0, level)).fullmove_number - 1
        return self._line("start_fine", n=words.number(n)) if n >= 8 else ""

    async def _about(self, i: int, said: str = "") -> None:
        """They name a move of the game. Go there and say what it was worth. A real mistake becomes a talk of its own."""
        before, move = self.board_at(i), self.moves[i]
        self.ply = i + 1
        await self.room.show()
        v = await asked.look(self, before, move)
        if v.is_mistake and before.turn == self.you:
            row = next((r for r in self.all if r["fen"] == before.fen()), None)
            if row in self.moments[max(0, self.at):]:
                self.moments.remove(row)
                self.at = min(self.at, len(self.moments) - 1)
            await self._tell("review_answer", self._line("mine_too" if row else "had_let_go"))
            return await self.room.push(Moment(self.room, v, self.who, ms=row["ms"] if row else None, game=self.g["id"], source="review", row=row["id"] if row else None, already=said))
        whose = "" if before.turn == self.you else f"{self.who.owner(before.turn)} "
        text = f"{self._line('here_is', n=words.number(before.fullmove_number), move=whose + words.say(before, move))} {asked.worth(self, v, asked.swapped(before, self.moves[i:]), over=True)}"
        if self.moments and self.at < 0:
            text += f"\n{self._line('mine_elsewhere')}"
        after = self.board_at(self.ply)
        await self._tell("review_answer", text, (Fact("worth", "move", text.split("\n")[0], 0, after.fen(), data={"move": move.uci(), "drop": round(v.drop)}),),
                         [[CLEAR, place(after, "game"), {"do": "arrow", "from": chess.square_name(move.from_square), "to": chess.square_name(move.to_square), "tone": "you" if before.turn == self.you else "idea"}]], after)

    async def _been_through(self, row: dict) -> None:
        """They name a moment that has been talked through and solved. She says so, with their own words of that day, and offers one that is
        still open. Whoever insists gets it once more."""
        if self.room.store.last_act() == "been_through":
            return await self._open(row)
        self.old, self.ply = row, row["ply"] - self.board_at(0).ply() + 1
        said = (row["words"] or "").strip(" .\"")
        text = self._line("been_through") + (f" {self._line('you_said', words=said[:1].upper() + said[1:])}" if said else "")
        more = self.at + 1 < len(self.moments)
        self.room.offer = ("next", {}) if more else ("moment", {"id": row["id"]})
        await self._tell("been_through", f"{text}\n{self._line('open_one' if more else 'once_more')}")

    async def _open(self, row: dict) -> None:
        """The talk about one moment."""
        self.ply = row["ply"] - self.board_at(0).ply() + 1
        await self.room.show()
        v = await judge(self.room.analyst, chess.Board(row["fen"]), chess.Move.from_uci(row["played"]))
        await self.room.push(Moment(self.room, v, self.who, ms=row["ms"], game=self.g["id"], source="review", row=row["id"]))

    async def _tally(self) -> None:
        """"How did I play?" A number that can be looked up: how many of their moves gave nothing away."""
        if not (count := asked.tally(self, self.g["id"])):
            return await self._tell("review_answer", self._line("no_answer"))
        more = f"\n{self._line('shall_we', them='it' if len(self.moments) == 1 else 'them')}" if self.moments and self.at < 0 else ""
        await self._tell("review_answer", count.text + more, (count,))

    async def _go_on(self) -> None:
        self.at += 1
        if self.at < len(self.moments):
            r = self.moments[self.at]
            self.ply = r["ply"] - self.board_at(0).ply() + 1
            before, move = self.board_at(self.ply - 1), chess.Move.from_uci(r["played"])
            await self.room.show()
            v = await judge(self.room.analyst, before, move)
            if v.drop < 5:  # a closer look has changed the verdict: then there is nothing to talk about
                return await self._go_on()
            return await self.room.push(Moment(self.room, v, self.who, ms=r["ms"], game=self.g["id"], source="review", row=r["id"]))
        await self._end()

    async def _end(self) -> None:
        """The last word belongs to something the student did or said."""
        self.over = True
        if self.good:
            self.ply = self.good["ply"] - self.board_at(0).ply() + 1
            now, before = self.board_at(self.ply), self.board_at(self.ply - 1)
            text = self._line("good_move", n=str(before.fullmove_number), move=words.say(before, self.moves[self.ply - 1]))
            tens = round(self.good["share"] / 10)
            text += " " + ("Not one in ten at your level plays it there." if tens < 1 else f"About {number(tens)} in ten at your level {'plays' if tens == 1 else 'play'} it there.")
            return await self._tell("review_end", text, (Fact("good", "move", text, 0, now.fen(), data=self.good),), [[CLEAR, place(now, "game")]], now)
        # What they have only just said does not have to be read back to them.
        rows = self.room.store.rows("select n.id, n.text from notes n join mistakes m on n.source = 'mistake ' || m.id where n.kind = 'takeaway' and m.game = ? order by n.id desc", self.g["id"])
        newest = self.room.store.value("select max(id) from notes where kind = 'takeaway'")
        keep = next((r for r in rows if r["id"] != newest), None)
        last = self._line("takeaway", words=keep["text"].rstrip(".")) if keep else "" if self.rest else self._line("review_end")
        rest = self._line("the_rest", n=number(self.rest), are="is" if self.rest == 1 else "are", them="it" if self.rest == 1 else "them") if self.rest else ""
        worst = max((r for r in self.all if r["kind"] == "allowed" and skills.of(r["idea"]) in plan.GOALS), key=lambda r: r["win_before"] - r["win_after"], default=None)
        one = f"\n{self._line('one_thing', habit=plan.GOALS[skills.of(worst['idea'])][1])}" if worst and not rest else ""  # the last word is something to do in the next game
        await self._tell("review_end", f"{last} {rest}".strip() + one, cues=[[CLEAR]])

    async def resume(self, result: dict) -> None:
        if "solved" in result:
            return await self._go_on()
        await self.room.show()

    async def on_say(self, text: str) -> None:
        if self.old and self.room.store.last_act() == "been_through" and _THAT_ONE.search(text):
            return await self._open(self.old)
        heard = await self.room.hear(text, "They are talking about a finished game with their tutor.", self.board_at(self.ply))
        if heard.intent == "question" and glossary.find(text) and not asked.points(text):  # "how do I count a trade?" is about chess, and not about a move of this game
            return await talk.reply(self, heard)
        i = asked.named(text, self.board_at(0), self.moves, self.who, dict(enumerate(json.loads(self.g["curve"])))) if heard.intent not in ("quiet", "goal", "progress", "standing", "play_on") and (heard.intent != "why_not" or not heard.mentions) else None
        if (self.at >= 0 or not _EVERYTHING.search(text)) and heard.intent in ("progress", "standing", "question") and (re.search(r"\bi play(?:ed)?\b|\bmy (?:game|play)\b|\bthe game\b", text, re.I) or heard.intent == "standing" and self.ply == len(self.moves)):
            return await self._tally()
        if i is not None and i + 1 < len(self.moves) and heard.intent != "was_it_ok" and "?" not in text and self.board_at(i).turn != self.you and any(r["fen"] == self.board_at(i + 1).fen() for r in self.moments):
            i += 1  # "when her queen came to g3 I did not know what to do": it is their answer to it that she had stopped at
        if heard.intent == "was_it_ok" and i is None:
            i = next((k for k in reversed(range(self.ply)) if (k % 2 == 0) == (self.board_at(0).turn == self.you)), None) if self.ply < len(self.moves) else None
            if i is None:
                return await asked.say(self, "review_answer", asked.line(self, "which_one"))
        if self.at < 0 and self.moments and heard.intent not in ("question", "quiet", "goal", "why_not", "threat", "standing", "progress", "was_it_ok", "play_on") and not self._theirs(text):
            fine, (earlier, row) = self._start_was_fine(text), self._turned(i) if i is not None else ("", None)
            if earlier or fine and i is None:
                if row:
                    self.moments.remove(row)
                    self.moments.insert(0, row)
                await self._tell("review_answer", f"{fine} {earlier or self._line('others')}".strip())
                return await self._go_on()
        solved = [r for r in self.all if r["told"] and r["solved"]]
        if (old := (self._theirs(text, solved) if i is None else next((r for r in solved if r["fen"] == self.board_at(i).fen()), None))) and not self._theirs(text) and heard.intent not in ("quiet", "goal", "progress", "standing", "play_on"):
            return await self._been_through(old)
        if i is not None and not (self.at < 0 and self._theirs(text)):
            return await self._about(i, text if set(heard.reasons) - {"idea", "line"} or _BECAUSE.search(text) else "")
        if self.at < 0 and self.moments and _EVERYTHING.search(text):
            await self._tell("review_answer", self._line("all_of_it"))
            return await self._go_on()
        if self.at < 0 and self.moments and heard.intent not in ("question", "quiet", "goal", "why_not", "threat", "standing", "progress"):
            if theirs := self._theirs(text):
                self.moments.remove(theirs)
                self.moments.insert(0, theirs)
            if heard.intent != "play_on":
                named = heard.intent not in ("no_idea", "tell_me", "hint") and (heard.mentions or heard.reasons or _SPOT.search(text))
                await self._tell("review_answer", self._line("mine_too" if theirs else "others" if named else "mine_then"))
            return await self._go_on()
        if heard.intent == "play_on" or (heard.intent in ("answers", "chat") and len(text.split()) <= 3 and not self.over):
            return await self._go_on()
        await talk.reply(self, heard)

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "next":
                if self.room.top is self:  # a click that came while she was going on by herself is a click too many
                    await self._go_on()
            case "goto":
                self.ply = max(0, min(len(self.moves), int(args.get("ply", 0))))
                await self.room.show()
            case "moment":
                if self.room.top is self and (row := next((r for r in self.all if r["id"] == args.get("id")), None)):
                    await self._open(row)
            case "rematch":
                from luft.scenes.game import Game

                await self.room.go(Game.against(self.room, self.g["foe"], not self.you))
            case "leave":
                await self.room.home()
            case _:
                return False
        return True
