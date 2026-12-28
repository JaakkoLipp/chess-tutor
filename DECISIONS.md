# Decisions

Calls made while building, without stopping to ask. **Review** marks the ones where your taste or your situation matters most.

## Product

1. **Name and character.** The app is called *Luft* (air: the escape square you give your king, and room to think). The tutor is *Maren*, in her sixties, warm, dry and unhurried. **Review**: the name and the person are easy to change (`luft/tutor/persona.py`, `web/`).
2. **No evaluation bar during a game.** It answers "who is better" before you have asked yourself. It appears in the review, as a pressure curve.
3. **Maia-3 is used for more than opponents.** It also says how likely a player of your level is to find or miss a move. That decides whether a mistake can teach you something, whether praise is earned, and what your level is. Stockfish alone still decides what is true.
4. **She says plainly that a move fails, and takes her time with why.** Human coaches do the same. Pretending that everything is open ("interesting, tell me more") would be a kind of lie, and you would notice.
5. **After you find a better move, she asks why it works.** Your sentence goes into the notebook in your words and comes back in the next lesson. A move without a reason is worth little.
6. **Overlays come later and fainter as you improve.** At your level they appear three seconds after it is your turn, so you look for yourself first. They never appear while she is talking about a mistake or in puzzles, because they would give the answer away.
7. **Your own mistakes come back with calm positions in between**, about one in four. They are taken from the moment before a tactic in Lichess games and look like all the others.
8. **Opponents talk a little.** Their lines are written by hand and never mention the position, so they cannot be false.
9. **The visitors (bosses) play at your level, except in the one thing they are very good at.** They see it whenever it is there and steer towards it when it is not. They come to town when that thing is one of your weak spots; you can invite them any time.
10. **No streaks, badges or points.** The pull of one more game should come from the people and from the feeling of getting better. **Review**: if you miss them, a gentle version is easy to add.
11. **General chess questions** ("should I trade when I'm ahead?") are answered from about fifty entries written by hand, because the language model may not say anything about chess that nobody has checked.

## Truth

12. **The LLM never sees the position or the engine line.** It gets short checked facts, and only those allowed at the current hint level, so it cannot leak an answer it was never told. Its text is still checked, sentence by sentence.
13. **The LLM reports observations, code makes the diagnosis.** In a first test the model often picked the wrong thinking error when asked directly, but it is good at simple questions. It marks the words in which you say something ("I was worried about his rook"), code checks that you really said them, and decides between twenty thinking errors together with the board and the clock. When the evidence is thin, she asks one more question. When it stays thin, she says nothing about how your mistake came about.
14. **"Already lost" in the chess test** means Stockfish gives three pawns down or worse, or a forced mate, before the first move. The Lichess puzzle generator draws the same line. 65 of 500 candidates were dropped for this reason.
15. **The puzzle test was fixed before any tuning.** 60 puzzles per tag, rated 600-1000, in an order that depends only on the puzzle id. 200 open, 100 hidden. All tuning uses a separate pool of 2,000.

## Technology

16. **Python on the server, Svelte in the browser, SQLite for storage.** Speech and models run on the server, so a phone on your network gets the same tutor as your computer.
17. **Maia-3 runs from ONNX files** (community conversions of the official weights) instead of PyTorch. That saves about 1 GB of installation. A move takes 20-40 ms on a normal CPU.
18. **LLM:** the model you named for testing, `deepseek/deepseek-v4.1-flash-1214` through OpenRouter, is used for the tutor and for the simulated students. The names are the ones you gave: `API`, `API_KEY`, `LLM`.
19. **Licences. Review:** Stockfish, python-chess and chessground are GPL-3.0, Maia-3's weights are AGPL-3.0. Fine for running it at home. If you ever offer the app to other people, its source has to stay open under a compatible licence.
20. **Speech runs on the server's CPU:** Parakeet (CC BY 4.0) for listening, Kokoro (Apache-2.0) for speaking, both as ONNX. No audio leaves the house.
21. **An API key belongs to one address.** If the address is changed in the settings, the old key is not sent along.
22. **No login.** Anyone in your home network who knows the address can open the app when it is started with `--lan`. **Review**: say so if you want a password.
23. **Portraits were made with a hosted image model** through your OpenRouter key ($0.39), one style and one prompt frame for everybody (`web/public/people/README.md`). The chess pieces are our own drawings.

## Process

24. **The key you pasted in the chat** is kept in a file outside the repository and is not written to commits or logs. It expires after 24 hours; delete it at OpenRouter if you want it gone sooner.
25. **Wake-up after the usage reset** uses this session's own scheduler, not GitHub. Scheduled GitHub workflows only run from `main`, and nothing here is pushed to `main`.
26. **Screenshots of other products in `references/`** are there because you asked for them, for study. **Review**: this repository is public. If you want to be on the safe side, delete `references/screenshots/chesscom`, `lichess` and `maia`; nothing depends on them.
