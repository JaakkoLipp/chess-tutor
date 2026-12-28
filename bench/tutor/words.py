"""How often do the student's words alone point to the right family? 80 sentences from the coaching study, 20 per family.

    python -m bench.tutor.words
"""

import asyncio
import json
import os
from collections import Counter
from pathlib import Path

from luft.tutor import diagnosis
from luft.tutor.listen import listen
from luft.tutor.llm import LLM


async def main() -> None:
    llm = LLM(os.environ["API"], os.environ["API_KEY"], os.environ["LLM"])
    data = json.loads(Path(diagnosis.__file__).with_name("thinking_errors.json").read_text())
    cases = [(f["id"], e["id"], s) for f in data["families"] for e in f["errors"] for s in e["says"]]
    gate = asyncio.Semaphore(12)

    async def one(family, error, text):
        async with gate:
            h = await listen(llm, text, 'The student played a move. The tutor just asked: "What were you thinking there?"')
        d = diagnosis.Diagnosis()
        diagnosis.from_words(d, h)
        ranked = [name for name, score in d.ranked if score > 0]
        return family, error, text, ranked, d.lead, h, d.error if ranked else None

    results = await asyncio.gather(*(one(*c) for c in cases))
    right = sum(r[3][:1] == [r[0]] for r in results)
    asks = sum(r[4] < 1.2 for r in results)
    wrong_and_sure = [r for r in results if r[3][:1] != [r[0]] and r[4] >= 1.2]
    print(f"first family right: {right}/{len(results)}; unsure, would ask again: {asks}; wrong and sure: {len(wrong_and_sure)}")
    print(f"the finer error right: {sum(r[6] == r[1] for r in results)}/{len(results)}")
    print("by family:", dict(Counter(r[0] for r in results if r[3][:1] == [r[0]])))
    for family, error, text, ranked, lead, h, _ in results:
        if ranked[:1] != [family]:
            print(f"  {family}/{error}: {text!r} -> {ranked or 'nothing'} (lead {lead:.1f}) {h.intent} {h.reasons}")
    print(f"{llm.calls} calls, ${llm.cost:.4f}")
    await llm.close()


asyncio.run(main())
