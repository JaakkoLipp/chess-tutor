# Decisions

Calls made while building, without stopping to ask. **Review** marks the ones where your taste or your situation matters most.

## Product

1. **Name and character.** The app is called *Luft* (air: the escape square you give your king, and room to think). The tutor is *Maren*, in her sixties, warm, dry and unhurried. **Review**: the name and the person are easy to change (`luft/tutor/persona.py`, `web/`).
2. **No evaluation bar during a game.** It answers "who is better" before you have asked yourself. It appears in the review, as a pressure curve.
3. **Maia-3 is used for more than opponents.** It also says how likely a player of your level is to find or miss a move. That decides whether a mistake can teach you something, whether praise is earned, and what your level is. Stockfish alone still decides what is true.

## Truth

4. **The LLM never sees the position or the engine line.** It gets short checked facts, and only those allowed at the current hint level, so it cannot leak an answer it was never told. Its text is still checked, sentence by sentence.
5. **The LLM reports observations, code makes the diagnosis.** In a first test the model often picked the wrong thinking error when asked directly, but it is good at simple questions such as "did they mention the opponent's reply?".
6. **"Already lost" in the chess test** means Stockfish gives three pawns down or worse, or a forced mate, before the first move. The Lichess puzzle generator draws the same line. 65 of 500 candidates were dropped for this reason.
7. **The puzzle test was fixed before any tuning.** 60 puzzles per tag, rated 600-1000, in an order that depends only on the puzzle id. 200 open, 100 hidden. All tuning uses a separate pool of 2,000.

## Technology

8. **Python on the server, Svelte in the browser, SQLite for storage.** Speech and models run on the server, so a phone on your network gets the same tutor as your computer.
9. **Maia-3 runs from ONNX files** (community conversions of the official weights) instead of PyTorch. That saves about 1 GB of installation. A move takes 20-40 ms on a normal CPU.
10. **LLM:** the model you named for testing, `deepseek/deepseek-v4.1-flash-1214` through OpenRouter, is used for the tutor and for the simulated students. The names are the ones you gave: `API`, `API_KEY`, `LLM`.
11. **Licences. Review:** Stockfish, python-chess and chessground are GPL-3.0, Maia-3's weights are AGPL-3.0. Fine for running it at home. If you ever offer the app to other people, its source has to stay open under a compatible licence.

## Process

12. **The key you pasted in the chat** is kept in a file outside the repository and is not written to commits or logs. It expires after 24 hours; delete it at OpenRouter if you want it gone sooner.
13. **Wake-up after the usage reset** uses this session's own scheduler, not GitHub. Scheduled GitHub workflows only run from `main`, and nothing here is pushed to `main`.
