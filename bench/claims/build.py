"""Let the language model talk about the positions, once, and keep what it wrote.

  python bench/claims/build.py true FIRST LAST OUT.json     sentences that restate true facts
  python bench/claims/build.py lies FIRST LAST OUT.json     plausible sentences that are wrong, with the claim they make
  python bench/claims/build.py talk 0 N OUT.json            ordinary tutor talk that says nothing about a position

Needs API, API_KEY and LLM in the environment. The output is raw: measure.py reads it, a person checks what looks odd.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import sys

import chess
from positions import as_fact, line_fact, noun, spots, truths, who

from luft.tutor.llm import LLM
from luft.tutor.persona import ANGLES, MAREN

STYLES = [a for kind in ("ask", "hint", "found", "tell", "chat", "close") for a in ANGLES[kind]] + [
    "A plain statement, the way you would point at the board.", "Two short sentences: first what stands there, then what it means.", "A question that rests on the fact.",
    "Tell it as something you notice while you pour the tea.", "Six words or fewer.", "Compare the two sides.", "Start with the square.", "Use a pronoun for the second mention of a piece.",
    "Say what is missing.", "Say who does what to whom.", "A dry remark that still carries the fact.", "Say it as a warning.", "Join two facts with because, so or but.",
]
LINES = {"type": "object", "additionalProperties": False, "required": ["lines"], "properties": {"lines": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["say", "uses"], "properties": {"say": {"type": "string"}, "uses": {"type": "array", "items": {"type": "string"}}}}}}}
WRONG = {"type": "object", "additionalProperties": False, "required": ["lines"], "properties": {"lines": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["say", "wrong"], "properties": {"say": {"type": "string"}, "wrong": {"type": "string"}}}}}}


async def true_lines(llm: LLM, s, seed: int) -> list[dict]:
    rng = random.Random(seed)
    everything = truths(s, rng)
    facts = [as_fact(s, c, i) for i, c in enumerate(rng.sample(everything, min(9, len(everything))))] + [line_fact(s, 90)]
    if rng.random() < 0.4:
        facts.append(as_fact(s, everything[0], 91))  # the student's or the opponent's last move
    styles = rng.sample(STYLES, 10)
    prompt = "FACTS (all you know about the board):\n" + "\n".join(f"[{f.id}] {f.text}" for f in facts) + "\n\nYOUR JOB NOW: write 10 separate lines. Each line stands alone, said on a different day, and " \
        "restates one to three of the facts in your own words. Never add anything about the board that the facts do not say.\n" + "\n".join(f"Line {i + 1}: {a}" for i, a in enumerate(styles))
    out = await llm.json(MAREN, prompt, LINES, temperature=0.9, max_tokens=1100)
    by_id = {f.id: f for f in facts}
    return [{"id": s.id, "say": x["say"].strip(), "facts": [by_id[u.strip("[] ")].text for u in x["uses"] if u.strip("[] ") in by_id]} for x in (out or {"lines": []})["lines"]]


async def lies(llm: LLM, s, seed: int) -> list[dict]:
    pieces = "; ".join(noun(s, q, p) for q, p in s.now.piece_map().items())
    prompt = f"THE POSITION: {pieces}. {who(s, s.now.turn).capitalize()} {'are' if s.now.turn == s.names.you else 'is'} to move.\nTHE LAST MOVE: {as_fact(s, truths(s, random.Random(0))[0], 0).text}\n\n" \
        "Write 10 separate lines about this position that sound just like you, plausible and natural, each with ONE factual mistake about the board: a wrong square, a wrong owner, a wrong piece, an attack or a defence that does " \
        "not exist, a wrong count, a check that is none, a pin that is none, a move that is not possible, wrong material, something that did not happen. Vary the mistake and the wording. In `wrong` say in plain words what is false."
    out = await llm.json(MAREN.split("Hard rules:")[0], prompt, WRONG, temperature=1.0, max_tokens=1500)
    return [{"id": s.id, "say": x["say"].strip(), "wrong": x["wrong"]} for x in (out or {"lines": []})["lines"]]


async def talk(llm: LLM, seed: int) -> list[dict]:
    rng = random.Random(seed)
    themes = ["asking what the student was thinking", "slowing them down", "small talk before a game", "habits at the board", "general advice about thinking ahead", "dry humour about chess players", "losing and trying again",
              "getting tired", "how to look at a position", "going back to the game", "patience and the clock", "answering 'I don't know'", "teaching principles that hold in every game", "the end of a lesson", "asking them to look again"]
    prompt = "Write 20 separate lines, one or two sentences each, about: " + "; ".join(rng.sample(themes, 4)) + ". They must fit any position: say nothing about where pieces stand in the game at hand, who attacks what, or who is better."
    out = await llm.json(MAREN.split("Hard rules:")[0], prompt, LINES, temperature=1.0, max_tokens=1500)
    return [{"say": x["say"].strip()} for x in (out or {"lines": []})["lines"]]


async def main(kind: str, first: int, last: int, out: str) -> None:
    llm, gate = LLM(os.environ["API"], os.environ["API_KEY"], os.environ["LLM"], timeout=60), asyncio.Semaphore(4)

    async def one(job):
        async with gate:
            return await job

    if kind == "talk":
        jobs = [talk(llm, i) for i in range(first, last)]
    else:
        make = true_lines if kind == "true" else lies
        jobs = [make(llm, s, first * 1000 + i) for i, s in enumerate(spots(first, last))]
    rows = [r for part in await asyncio.gather(*map(one, jobs)) for r in part if r["say"]]
    json.dump(rows, open(out, "w"), indent=0, ensure_ascii=False)
    print(len(rows), "lines ->", out, f"${llm.cost:.4f}", llm.trouble)


if __name__ == "__main__":
    assert chess.__version__
    asyncio.run(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]))
