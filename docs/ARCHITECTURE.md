# Luft: architecture

Luft is a private chess tutor for one student. It runs on the student's own computer and is used in a browser, on that computer or on another device in the same home network.

## The rule everything follows

> The tutor never says anything false about the board or about the student.

```
 Stockfish ──► judge ──► ideas ──► FACTS ──► director ──► LLM ──► CHECKS ──► voice + text + board
 (what is true)       (code)              (what to do now) (words)  (code)
                                   ▲                        │
 Maia-3 ── what people do ─────────┘     student ──► LLM ──► observations ──► code decides
```

* **Stockfish decides what is true.** Maia-3 tells us what people do. Neither talks to the student.
* **Code turns a position into facts.** A `Fact` is one short true sentence plus the data that proves it.
* **The director (code) decides what happens next**: ask, hint, show, simplify, stay silent. The LLM never decides that.
* **The LLM has two jobs.** `listen`: turn what the student said into observations. `speak`: put the allowed facts into words.
  It is never given a FEN, an engine line, or a fact that is not allowed yet. A hint cannot leak an answer the LLM was never told.
* **Code checks every sentence before it is shown or spoken**: chess claims against the board, memories against stored games, hints for leaks, wording for repetition and unearned praise. A sentence that fails is rewritten once or twice, then replaced by a sentence composed by code.

## Layout

```
luft/
  board/      the truth layer. Pure functions over python-chess, plus the engine where needed. No LLM, no database.
    model.py      Line, Idea, Fact, Verdict, Names            <- shared vocabulary, read this first
    motifs.py     which idea makes a line work (fork, pin, ...)
    judge.py      was this move a mistake, how bad, why
    facts.py      Verdict -> facts, sorted into a hint ladder
    words.py      moves to words, words to moves
    plans.py      plain reasons for mistakes that lose nothing (a bad trade, a rook that never moves)
    claims.py     does this sentence say something false? (reading.py: from a sentence to claims; leaks.py: does it give the answer away?)
    hearsay.py    is it true what the student says about the board?
    credit.py     what was right about their idea
    simplify.py   the same idea with fewer pieces
    overlay.py    threats and weak squares for the overlays
  engine/     stockfish.py (Analyst), maia.py (People)
  tutor/      llm.py, listen.py, speak.py, style.py (repetition, praise, stock phrases), persona.py, diagnosis.py (thinking
              errors), moments.py (is it worth interrupting?), compose.py (everything she says by hand, and which
              of it comes when), person.py ("sorry", "I'm tired"), tale.py (what kind of game it was), glossary.py (general questions)
  scenes/     what is happening at the desk: lobby, game, moment (one mistake, from question to retry), explore, cards, lesson,
              review. talk.py answers what belongs to no scene, asked.py the usual questions: was that okay, who is better, what
              does he want, how am I doing
  lessons/    plan.py, homework.py, cards.py (1 day, 1 week, 1 month), skills.py, level.py
  opponents/  roster.py (who), play.py (how they choose a move), banter.py (what they say), starts.json (the positions
              visitors bring along, found by bench/opponents/starts.py)
  voice/      tts.py, stt.py, speech_text.py
  store/      SQLite: db.py, memory.py (what the tutor remembers, with sources)
  room.py     one student, one room: owns the scene stack, talks to every connected browser
  app.py      HTTP + WebSocket
web/          Svelte 5 + TypeScript + Vite. chessground for the board.
bench/        chess/ (300 puzzles) and tutor/ (30 simulated students)
data/         everything personal or downloaded: database, models, audio cache. Never committed.
```

Rules for the code: small modules, plain functions, dataclasses, type hints, comments that say *why*. No framework inside the app. One obvious place for each thing. Python 3.11+, line length 120, `ruff` clean, tests next to behaviour in `tests/`.

## Shared vocabulary

`luft/board/model.py` is the contract. Colours are python-chess colours, squares are python-chess ints, win chances are 0-100 from the named side's view and use the Lichess formula.

### Names in sentences

`Names(you, foe, he, him, his)`: the student is always "you". The opponent has a name and pronouns ("Rosa", she/her) or is "Black"/"White" in a puzzle ("they"). Facts are written with these names so the LLM does not have to guess.

### Facts and the hint ladder

`Fact.reveals` says how much a fact gives away. The director only hands over facts up to the current level, plus the matching question.

| reveals | when | what it may contain | example (fork) |
|---|---|---|---|
| 0 | always | only what the student did: their own move, their time | "You moved your knight from f3 to g5." |
| 1 | first hint | the idea in general words. No square, no piece name that identifies the answer, no move | "One enemy move can hit two things at once." |
| 2 | second hint | what is in danger, or the area | "The two things are your king and the rook on a8." |
| 3 | third hint | the piece that does it, or the exact question to ask | "It is her knight that does it." |
| 4 | after that, or when the student finds it | the move and the line, played out on the board | "Knight takes c7 is check and also attacks the rook on a8." |

"The answer" is both the opponent's punishing move and the better move the student had. Neither may appear below level 4.

### Ideas and Lichess tags

`loose`=hangingPiece, `fork`, `pin`, `skewer`, `backrank`=backRankMate, `mate`=mate/mateInN and named mates, `discovered`=discoveredAttack/doubleCheck, `trapped`=trappedPiece, `defender`=deflection/attraction/overloading/capturingDefender, `promotion`=promotion/advancedPawn, `quiet`=no tactic.

### Thinking errors

Four families, fixed: `missed_threat`, `wrong_calculation`, `bad_plan`, `rushed_move`. Each has five finer errors, in `luft/tutor/thinking_errors.json`. The LLM reports observations ("they never mentioned the reply", "they expected a recapture"); `diagnosis.py` combines them with the board and the clock and decides.

## Words

A scene describes what has to be said in a `Brief`: the job, the facts, what must stay secret, and lines written by code to fall back on. `Writer` turns it into sentences.

- `by_hand=True` takes one of those lines and asks no model. That is so for everything that needs no answer to the student's own words, and always for sentences about how the student thought.
- Otherwise the model writes, the checks read, and a line that fails twice is replaced by a composed one. Whoever worded a line stands in the beat (`by`), and `bench/tutor` reads it.
- `compose.pick` chooses among several lines: one she has not used lately. Lines that begin with `~` in `compose.py` are the dry ones. They come rarely, never close to another one, and not again for months; `style.worn` does the same for pictures (door, price, notebook).
- `Room.pick` is the same for scenes that put a sentence together from parts.

## Scenes

`Room` keeps a stack of scenes. A scene handles `on_enter`, `on_move(uci, ms)`, `on_say(text)`, `on_act(name, args)`, `on_leave`. A mistake pushes a `Moment` on top of the game; a "what if" pushes `Explore` on top of that; popping returns to exactly where the student was. The server owns all state; the browser can be reloaded at any time.

## WebSocket protocol (`/ws`, JSON, one object per message, `t` is the type)

Browser to server:

| t | fields | meaning |
|---|---|---|
| `hello` | | answer with `state` and `log` |
| `move` | `uci, ms, board` | the student moved a piece on board number `board` after `ms` milliseconds |
| `say` | `text, via` ("text"/"voice") | the student said something |
| `act` | `name, args` | a button: `start_game {opponent, color}`, `takeback`, `hint`, `show`, `simpler`, `play_on`, `back`, `resign`, `rematch`, `start_lesson`, `start_cards`, `start_review {game}`, `next`, `no_trick`, `leave` |
| `heard` | `id, beat, cut` | how far the tutor's words got; `cut` when the student interrupted |
| `prefs` | `{...}` | changed settings |

Server to browser:

| t | fields | meaning |
|---|---|---|
| `state` | whole snapshot, see below | authoritative; the browser animates the difference |
| `tutor` | `id, act, beats, chips` | the tutor speaks. Each beat: `text`, `by` (who worded it: `by hand`, `model`, `second try`, `composed`), `audio` (URL or null), `cues` played when the beat starts |
| `foe` | `text` | the opponent says something |
| `noted` | `count` | the tutor wrote something in the notebook, for after the game |
| `log` | `entries` | the recent conversation, for a reload; `now` marks what belongs to the current activity |
| `error` | `text` | something went wrong, in plain words |

`state`:

```ts
{ scene: 'lobby'|'game'|'moment'|'explore'|'cards'|'lesson'|'review',
  board: { id, fen, orientation, last?: [from,to], check?: square,
           movable: { color: 'white'|'black'|'both'|null, dests: Record<square, square[]> },
           frame: 'game'|'whatif'|'simple'|'puzzle', caption?: string },
  game?: { id, foe: Person, you: 'white'|'black', moves: {san, uci, fen}[], result?, reason?, record, traps?: {seen, set} },
  lesson?: { title, goal, steps: {label, done, now}[], minutes },
  cards?: { done, total },
  tutor: { mood: 'calm'|'leaning'|'thinking'|'listening'|'amused'|'concerned', busy: boolean },
  buttons: { name, label, args?, kind?: 'primary'|'quiet' }[],
  overlays: { threats: Shape[], weak: square[], strength: number },   // strength 1 = beginner, 0 = faded out
  noted: number }
```

Cues, in the order they are played (all generated by code from checked facts, never by the LLM):

```ts
{do:'arrow', from, to, tone} | {do:'ring', squares, tone} | {do:'shade', squares, tone} | {do:'clear'}
{do:'play', uci, fen}        // slide this move; fen is the position after it
{do:'set', fen, frame, caption?}   // change to another position, pieces glide
{do:'wait', ms}
// tone: 'idea' (Maren's ink), 'danger', 'good', 'you'
```

Cues run on a demo layer. When the last beat ends the browser glides back to `state.board`.

HTTP: `POST /api/listen` (audio in, `{text}` out), `GET /api/voice/{id}` (waits until the clip is ready), `GET /api/people`, `/api/games`, `/api/games/{id}`, `/api/map`, `/api/notebook`, `/api/status`, `GET|PUT /api/settings`.

## Settings and environment

`LUFT_HOME` (default `./data`), `LUFT_STOCKFISH`, and for the LLM the three names `API`, `API_KEY`, `LLM` (any OpenAI-compatible endpoint, OpenRouter by default). They can also be set in the app; the key is stored in `data/`, never in the browser and never logged.
