# The browser side

Svelte 5 and TypeScript, built with Vite into `web/dist`, which the Python server hands out.

```sh
npm install
npm run dev      # http://localhost:5173, talks to the server on 127.0.0.1:8011 (LUFT_SERVER=... for another one)
npm run check    # types
npm test         # the parts that can be tested without a browser
npm run build
```

Two pages work without a server: `#/mock` plays a whole scripted conversation at the desk (`#/mock?review` starts at a
chapter, the names are in `src/lib/mock.ts`), and `#/lab` has a button for every slide, mark, sound and ring.

## Where things are

| | |
|---|---|
| `src/lib/desk.svelte.ts` | what the browser knows: the server's last `state`, the words, the marks, the line being shown |
| `src/lib/player.ts` | plays what Maren says: cues, voice, and words in step with it |
| `src/board/` | the board. `glide.ts` moves the pieces, chessground takes the input, `strokes.ts` draws like a marker |
| `src/parts/` | the pieces the screens are made of |
| `src/screens/` | one file for each screen |
| `src/styles/tokens.css` | every colour, size and duration, for the morning and the evening light |

## A new screen

Write a component in `src/screens/` that takes the prop `desk`, and add one line to `src/screens/index.ts`. Start things
with `desk.act('start_game', { opponent: 'rosa' })`; the app goes to the desk by itself when a scene begins.

## Made by script

`node scripts/engrave.mjs` draws the isobars on the dark squares, `scripts/mock_positions.py` computes the positions of
the scripted conversation.
