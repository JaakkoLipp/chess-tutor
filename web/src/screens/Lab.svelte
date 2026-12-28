<!-- #/lab: every part of the foundation on one page, without a server. For us, not for the student. -->
<script lang="ts">
  import Board, { type Shown } from '../board/Board.svelte';
  import type { Landing } from '../board/glide';
  import { checked } from '../board/moves';
  import { read } from '@lichess-org/chessground/fen';
  import type { Color, Mark, Mood, Square, Tone } from '../lib/protocol';
  import { Mic } from '../lib/mic.svelte';
  import { light } from '../lib/light.svelte';
  import { prefs } from '../lib/prefs.svelte';
  import * as sounds from '../lib/sounds';
  import Maren from '../parts/Maren.svelte';
  import Rings from '../parts/Rings.svelte';

  /** Pairs of positions: one step there, one step back. */
  const steps: [string, string, string, string?][] = [
    ['Move', 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', 'rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b KQkq - 1 1', 'g1f3'],
    ['Long move', '4k3/8/8/8/8/8/8/Q3K3 w - - 0 1', '4k2Q/8/8/8/8/8/8/4K3 b - - 1 1', 'a1h8'],
    ['Capture', '4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1', '4k3/8/8/3P4/8/8/8/4K3 b - - 0 1', 'e4d5'],
    ['Castle short', 'r3k2r/pppqpppp/2n2n2/3p4/3P4/2N2N2/PPPQPPPP/R3K2R w KQkq - 0 1', 'r3k2r/pppqpppp/2n2n2/3p4/3P4/2N2N2/PPPQPPPP/R4RK1 b kq - 1 1', 'e1g1'],
    ['Castle long', 'r3k2r/pppqpppp/2n2n2/3p4/3P4/2N2N2/PPPQPPPP/R3K2R w KQkq - 0 1', 'r3k2r/pppqpppp/2n2n2/3p4/3P4/2N2N2/PPPQPPPP/2KR3R b kq - 1 1', 'e1c1'],
    ['En passant', '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', '4k3/8/3P4/8/8/8/8/4K3 b - - 0 1', 'e5d6'],
    ['Promotion', '7k/P7/8/8/8/8/8/4K3 w - - 0 1', 'Q6k/8/8/8/8/8/8/4K3 b - - 0 1', 'a7a8'],
    ['Other position', 'r2qkbnr/ppp1pppp/8/3p1b2/1n1P4/2P1PN2/PP2BPPP/RNBQK2R b KQkq - 0 5', '6k1/5ppp/8/8/1n6/8/5PPP/R3K3 b - - 0 1'],
  ];

  let on = $state(0);
  let there = $state(false);
  let view = $state<Color>('white');
  let id = $state(1);
  const freeMoves: Shown['movable'] = { color: 'white', dests: { b7: ['b8', 'a8', 'c8'], e1: ['e2', 'd1', 'd2', 'f1', 'f2', 'g1'], g2: ['g3', 'g4'], h1: ['g1', 'f1'], d4: ['b3', 'b5', 'c2', 'c6', 'e2', 'e6', 'f3', 'f5'] } };
  let free = $state(false);

  const board = $derived.by((): Shown => {
    if (free) return { id, fen: 'r1b1k3/1P4p1/2p2p2/8/3N4/8/6P1/4K2R w K - 0 1', orientation: view, last: ['f7', 'f6'], movable: freeMoves, frame: 'game' };
    const [, a, b, uci] = steps[on];
    const fen = there ? b : a;
    const last = there && uci ? ([uci.slice(0, 2), uci.slice(2, 4)] as Square[]) : null;
    return { id, fen, orientation: view, last, check: checked(read(fen), fen.split(' ')[1] === 'w' ? 'white' : 'black'), movable: { color: null, dests: {} }, frame: 'game', scene: !uci };
  });

  let marks = $state.raw<Mark[]>([]);
  let mine = $state.raw<Mark[]>([]);
  const tones: Tone[] = ['idea', 'danger', 'good', 'you'];
  const sets: [string, (t: Tone) => Mark[]][] = [
    ['Knight', (t) => [{ do: 'arrow', from: 'b4', to: 'c2', tone: t }, { do: 'arrow', from: 'g1', to: 'e2', tone: t }, { do: 'arrow', from: 'g5', to: 'f7', tone: t }, { do: 'arrow', from: 'd4', to: 'f5', tone: t }]],
    ['Lines', (t) => [{ do: 'arrow', from: 'f5', to: 'c2', tone: t }, { do: 'arrow', from: 'a1', to: 'a7', tone: t }, { do: 'arrow', from: 'h8', to: 'e8', tone: t }, { do: 'arrow', from: 'e2', to: 'e3', tone: t }, { do: 'arrow', from: 'h1', to: 'd5', tone: t }]],
    ['Rings', (t) => [{ do: 'ring', squares: ['e1', 'a1', 'd5', 'g7'], tone: t }]],
    ['Hatching', (t) => [{ do: 'shade', squares: ['f3', 'g3', 'h3', 'c6', 'd6'], tone: t }]],
  ];
  const mix: Mark[] = [
    { do: 'arrow', from: 'b4', to: 'c2', tone: 'danger' },
    { do: 'ring', squares: ['e1', 'a1'], tone: 'danger' },
    { do: 'arrow', from: 'd1', to: 'c2', tone: 'good' },
    { do: 'ring', squares: ['f5'], tone: 'idea' },
    { do: 'arrow', from: 'g1', to: 'f3', tone: 'you' },
    { do: 'shade', squares: ['c2', 'd3'], tone: 'danger' },
  ];

  let log = $state('');
  function moved(uci: string, ms: number) {
    log = `${uci} after ${(ms / 1000).toFixed(1)} s`;
    setTimeout(() => id++, 900); // slides back, as after a take-back
  }
  function landed(what: Landing, inMs: number) {
    if (what !== 'scene') sounds[what](inMs);
  }

  const mic = new Mic((text) => (log = text));
  let portrait = $state<HTMLElement>();
  let talking = $state(false);
  let begun = 0;
  const voice = () => {
    if (!talking) return 0;
    const t = (performance.now() - begun) / 1000;
    return Math.abs(Math.sin(t * 11) * Math.sin(t * 2.7)) * (Math.sin(t * 0.9) > -0.6 ? 1 : 0);
  };
  const moods: Mood[] = ['calm', 'leaning', 'thinking', 'listening', 'amused', 'concerned'];
  let mood = $state<Mood>('calm');
  let nods = $state(0);
  let sweeps = $state(0);
  let scribbles = $state(0);
</script>

<section class="lab">
  <Rings around={portrait} {voice} ear={() => mic.level()} listening={mic.state === 'listening'} thinking={mood === 'thinking'} {nods} {sweeps} light={light.now} />
  <div class="board"><Board {board} {marks} bind:mine onmove={moved} onlanded={landed} /></div>

  <div class="controls">
    <div class="face"><Maren {mood} {scribbles} bind:el={portrait} voice={prefs.voice} onvoice={() => (prefs.voice = !prefs.voice)} /></div>
    <h2>Slides</h2>
    <p>
      {#each steps as [name], i (name)}
        <button
          onclick={() => {
            free = false;
            if (on === i) there = !there;
            else {
              on = i;
              there = false;
              setTimeout(() => (there = true), 700);
            }
          }}>{name}</button>
      {/each}
      <button onclick={() => (view = view === 'white' ? 'black' : 'white')}>Flip</button>
      <button onclick={() => ((free = true), id++)}>Move by hand</button>
    </p>
    <h2>Marks</h2>
    {#each tones as t (t)}
      <p>{#each sets as [name, make] (name)}<button onclick={() => (marks = make(t))}>{name}, {t}</button>{/each}</p>
    {/each}
    <p><button onclick={() => (marks = mix)}>All together</button><button onclick={() => (marks = [])}>Clear</button></p>
    <h2>Sounds</h2>
    <p>{#each ['move', 'capture', 'check', 'stopped', 'pencil', 'page'] as const as s (s)}<button onclick={() => sounds[s](0)}>{s}</button>{/each}</p>
    <h2>Rings and portrait</h2>
    <p>
      <button onclick={() => ((talking = !talking), (begun = performance.now()))}>{talking ? 'Quiet' : 'Maren speaks'}</button>
      <button onclick={() => (mic.state === 'listening' ? mic.stop() : mic.start(true))}>{mic.state === 'listening' ? 'Stop' : 'You speak'}</button>
      <button onclick={() => nods++}>Nod</button><button onclick={() => scribbles++}>Scribble</button><button onclick={() => sweeps++}>Win</button>
      {#each moods as m (m)}<button class={{ on: m === mood }} onclick={() => (mood = m)}>{m}</button>{/each}
    </p>
    <p>{#each ['auto', 'morning', 'evening'] as const as l (l)}<button class={{ on: prefs.light === l }} onclick={() => ((prefs.light = l), prefs.save())}>{l}</button>{/each}</p>
    <output>{mic.problem || log || mic.state}</output>
  </div>
</section>

<style>
  .lab {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    gap: 40px;
    min-height: 100dvh;
    padding: 28px;
  }
  .board {
    width: min(88vh, 100%);
    flex: none;
  }
  .controls {
    position: relative;
    flex: 1 1 320px;
  }
  .face {
    display: grid;
    place-items: center;
    height: 210px;
  }
  h2 {
    margin: 14px 0 6px;
    font-size: var(--t-2);
    font-weight: 600;
    color: var(--ink-2);
  }
  p {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 6px;
  }
  button {
    height: 30px;
    padding: 0 10px;
    border-radius: 6px;
    background: var(--sheet);
    box-shadow: inset 0 0 0 1px var(--line);
    font-size: var(--t-2);
  }
  .on {
    box-shadow: inset 0 0 0 1.5px var(--ink);
  }
  output {
    display: block;
    min-height: 24px;
    margin-top: 12px;
  }
</style>
