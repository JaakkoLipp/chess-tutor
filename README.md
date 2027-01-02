<div align="center">

<img src="docs/images/desk-evening.jpg" alt="Maren has stopped a game and asks about the last move" width="100%">

# Luft

**A private chess lesson on your own computer. The tutor asks what you were thinking before she tells you anything.**

[![Licence: GPL-3.0](https://img.shields.io/badge/licence-GPL--3.0-24708A)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-24708A)
![Svelte 5](https://img.shields.io/badge/svelte-5-B86E0C)
![Runs offline](https://img.shields.io/badge/voice%20and%20chess-run%20offline-35735A)

[Start](#start) · [What a lesson feels like](#what-a-lesson-feels-like) · [Why you can trust her](#why-you-can-trust-her) · [The club](#the-club) · [How it works](#how-it-works) · [Tests](#tests)

</div>

---

*Luft* is what chess players call the square you leave open so your king can breathe. It is also what a good teacher gives you: room to think.

Most chess apps show you the best move. Luft is built around a person instead. **Maren** sits beside the board, watches you play against people of your own strength, and stops the game only when a mistake can teach you something. Then she asks: *"What did you want from it?"* She listens to your answer, in text or by voice, works out **how** you went wrong (a missed threat, a wrong calculation, a bad plan, a rushed move), and gives you hints one step at a time until you find it yourself.

## What a lesson feels like

> **You** *(queen to e3)*<br>
> **Maren:** What made e3 the right square for the queen?<br>
> **You:** It lines up on the knight. I was mostly looking at what I could do to it next.<br>
> **Maren:** Pekka can win a lot now. One enemy move gives check and attacks something else at the same time. That's called a fork: one move, two targets, and time to save only one of them. Take Pekka's pieces one by one and ask where each could go. From where would it attack two of your pieces?<br>
> **You:** Oh wait, his knight jumps to c2, and that's check.<br>
> **Maren:** That's Pekka's move, yes. *(she plays it on the board, then slides the pieces back)* Your move has to prevent that: cover the square it comes from, or move one of the two out of the way in time. What do you play?


* **She talks with you.** Type or speak at any time. Ask "why not knight to e5?" and she plays your idea out on the board.
* **She asks before she tells.** The first hint says what kind of trouble it is and how to look for it. The next ones get closer only if you stay stuck. You can always take the move back.
* **She picks her moments.** At most a few stops per game. The rest waits in her notebook for the talk afterwards.
* **She remembers.** *"Same shape as Tuesday against Pekka."* Your games, your mistakes, your own words and your goals are stored on your computer, and she only mentions what is really there.
* **Real lessons.** The first one finds your level and your weak spots. Later ones take about ten minutes: a recap, one goal, explained with a mistake of your own, a few positions, one sentence to keep, and one small task she checks next time.
* **Your own mistakes come back** as puzzles after a day, a week and a month, mixed with positions in which nothing is going on. A real game gives no warning either.
* **A map of your chess.** Skills are hills, and the fog over them lifts as you improve. Threat overlays appear later and fainter the better you see for yourself.

## Start

You need [uv](https://docs.astral.sh/uv/), [Node 20+](https://nodejs.org) and [Stockfish](https://stockfishchess.org/download/) (`apt install stockfish` or `brew install stockfish`).

```bash
git clone https://github.com/JaakkoLipp/chess-tutor.git && cd chess-tutor
```

```bash
cp .env.example .env
```

```bash
./start.sh
```

The first start fetches the models (about 1 GB) and opens <http://localhost:8011>. Or with Docker:

```bash
docker compose up
```

**A language model for her words.** Put an API key for any OpenAI-compatible service into `.env`, or enter it under Settings. The default is a small, fast model on [OpenRouter](https://openrouter.ai) that costs well under a cent per game. A local server such as Ollama or llama.cpp works too. Without any model Luft still runs: Maren then uses sentences written by hand, and understands less of what you say.

**On your phone or tablet.** `./start.sh --lan --https` opens Luft to your home network. Browsers only allow the microphone over https, so it makes its own certificate; your phone will ask you once whether to trust it. There is no login: use this at home, not on a public network.

## Why you can trust her

Language models are good with words and bad at chess. So Maren's model never judges a position, and never even sees one.

```mermaid
flowchart LR
  SF[Stockfish<br/>what is true] --> J[Judge<br/>was it a mistake, and why]
  J --> F[Facts<br/>short true sentences,<br/>sorted by how much they reveal]
  MA[Maia-3<br/>what people do] --> D
  F --> D[Director<br/>ask, hint, show or stay silent]
  D --> H[Written sentences<br/>filled with facts]
  H --> V[Voice, text, board]
  D -- small talk, feelings --> L[Language model<br/>finds the words]
  L --> C{Checks<br/>board, memory,<br/>leaks, style}
  C -- passes --> V
  C -- fails twice --> H
  Y[You] --> LI[Language model<br/>reports what you said]
  LI --> DI[Diagnosis<br/>code decides the thinking error]
  DI --> D
```

* **Stockfish decides what is true.** Code turns the position into short facts ("Her bishop on c8 can take your queen").
* **What has to be true is written by code.** Hints, explanations and memories are sentences from a large stock, filled with those facts. In a talk about a mistake, that is nearly every line.
* **The model listens, and it answers what is personal.** It only gets the facts it may use now, so it cannot give an answer away. Whatever it says is checked first: pieces against the board, memories against your stored games, hints against the answer. If a sentence fails twice, a written one takes its place.
* **Your words are quoted, not guessed at.** The model marks what you said; code checks that you really said it, and decides what it means together with the board and the clock.

**What leaves your computer:** the text of the conversation and those short facts go to the language model you chose. Chess analysis, speech in, speech out, your games and everything she remembers stay with you.

## The club

You play against people, not levels. Each has a rating, a style and a way of losing. Their moves come from [Maia-3](https://github.com/CSSLab/maia3), a model trained on how humans really play, so a weak opponent falls for what weak players fall for and does not drop a queen for no reason.

<img src="docs/images/people.webp" alt="Portraits of Maren, the regulars and the visitors" width="100%">

The **regulars** run from Pekka, a retired tram driver (620), to Mei, who has said eleven words since spring (1850). The **visitors** come to town when you have a weakness they like: the Locksmith wants your back rank, the Magpie takes whatever nobody is holding, the Juggler always has two things in the air.

## How it works

| Part | What it does | Built with |
|---|---|---|
| `luft/board` | Facts, ideas, hints, and the check of every chess claim | python-chess |
| `luft/engine` | What is true, and what people play | Stockfish, Maia-3 (ONNX) |
| `luft/tutor` | Listening, diagnosis, wording, style | any OpenAI-compatible model |
| `luft/scenes` | Game, mistake, what-if, positions, lesson, talk after the game | plain Python |
| `luft/lessons` | Plan, homework, spaced repetition, skill map, level | SQLite |
| `luft/voice` | Speech in and out, on your CPU | Parakeet, Kokoro (ONNX) |
| `web` | The board, the marks, the screens | Svelte 5, chessground |

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), the look in [docs/DESIGN.md](docs/DESIGN.md), the calls made along the way in [DECISIONS.md](DECISIONS.md), and what was learned from Chess.com, Lichess, Maia and human coaches in [references/](references/).

## Tests

Two tests decide whether Maren is any good. Both run the real app, not a copy of it.

**Chess test.** 300 puzzles from Lichess, rated 600 to 1000. In each, the first move is a real mistake and the second the best reply. A hundred of them stayed hidden until the code was finished and were run once.

| | Goal | 200 open | 100 hidden |
|---|---|---|---|
| The first move is flagged as a mistake | 95 % | 100 % | **99 %** |
| No alarm on the second move | 98 % | 100 % | **100 %** |
| The idea behind the first hint matches the puzzle | 90 % | 95.5 % | **92 %** |
| First hints that give the move away | 0 | 0 | **0** |
| Sentences flagged as false | 0 | 0 of 2,734 | **1 of 1,339**, a false alarm: on the board the sentence is true |

**Tutor test.** 30 simulated students, each with a hidden thinking error and a few old games, play and talk with her. The language model plays the students.

| | Goal | 30 new students, first run |
|---|---|---|
| She finds the hidden error, one of twenty | 80 % | **24 of 30 = 80 %** |
| She asks before she explains | every time | **25 of 25 talks** |
| Every old game she mentions is a stored game | every time | **19 of 19** |

In the other five games the mistake was a quiet one. She had no reason that she could show on the board, so she said nothing, and that counts as not found. A reader who went through the 25 talks found no stock phrases within a talk, but a handful of wrong sentences that the automatic check had let through. Those are fixed and have tests now. A second run after that found 22 of 30, and the right family of errors in 24: the students are played by a language model, and no two evenings are the same.

Three of the talks are in [docs/conversations.md](docs/conversations.md).

To repeat them: `python -m bench.chess.run open.csv --out result.json` and `python -m bench.tutor.run --out talks --students third`. The unit tests need no key:

```bash
uv run pytest
```

## Contributing

Ideas, bug reports and pull requests are welcome. Good places to start: a new opponent (`luft/opponents/roster.py` and `banter.py`), a new entry in Maren's glossary, or a sentence she should not have said, with the position in which she said it.

## Credits and licence

Luft is free software under the [GPL-3.0](LICENSE). It stands on [Stockfish](https://stockfishchess.org) and [python-chess](https://github.com/niklasf/python-chess) (GPL-3.0), [chessground](https://github.com/lichess-org/chessground) (GPL-3.0), [Maia-3](https://github.com/CSSLab/maia3) by the CSSLab in Toronto (weights AGPL-3.0, downloaded on first start), [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0), [Parakeet](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) (CC BY 4.0), and positions from the open [Lichess puzzle database](https://database.lichess.org/#puzzles) (CC0). The chess pieces and the portraits were made for this project.
