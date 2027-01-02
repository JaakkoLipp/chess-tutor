<!--
  The board. It shows whatever `board` says and reports the student's moves; it never decides anything about chess.
  Chessground does the input, glide.ts the movement, Marks.svelte the drawing, Grid.svelte the keyboard.
-->
<script lang="ts">
  import { Chessground } from '@lichess-org/chessground';
  import type { Api } from '@lichess-org/chessground/api';
  import { read } from '@lichess-org/chessground/fen';
  import type { Key, Role } from '@lichess-org/chessground/types';
  import { onMount } from 'svelte';
  import type { BoardState, Color, Mark, Square } from '../lib/protocol';
  import './board.css';
  import { glider, type Glider, type Landing } from './glide';
  import Grid from './Grid.svelte';
  import Marks from './Marks.svelte';
  import { isPromotion, PROMOTIONS } from './moves';
  import { usePieces } from './pieceset';
  import Promotion from './Promotion.svelte';

  /** `scene`: glide there as to another position, not as a move. */
  export type Shown = BoardState & { scene?: boolean };

  interface Props {
    board: Shown | null;
    marks?: Mark[];
    /** Threats and weak squares, faded by the student's level. */
    overlay?: { marks: Mark[]; strength: number };
    /** The student's own arrows and rings. */
    mine?: Mark[];
    onmove?: (uci: string, ms: number) => void;
    /** They dropped one of their pieces on a square where it may not go. */
    onrefused?: (from: Square, to: Square) => void;
    ontouch?: () => void;
    onlanded?: (what: Landing, inMs: number) => void;
  }
  let { board, marks = [], overlay, mine = $bindable([]), onmove, onrefused, ontouch, onlanded }: Props = $props();

  usePieces();

  let box: HTMLElement;
  let ground: HTMLElement;
  let width = $state(0);
  let cg = $state.raw<Api>();
  let glide: Glider;
  let promoting = $state.raw<{ from: Square; to: Square; color: Color } | null>(null);
  let drawing = $state.raw<Mark | null>(null);

  const view = $derived(board?.orientation ?? 'white');
  const all = $derived([...marks, ...mine]);
  const pieces = $derived(new Set(read(board?.fen ?? '').keys()) as Set<Square>);

  // -- thinking time: from the moment the student can move, not counting time spent in another tab -------------------

  let since = 0;
  let turn = -1;
  let left = 0;
  function onvisibilitychange() {
    if (document.hidden) left = performance.now();
    else since += performance.now() - left;
  }

  // -- chessground ---------------------------------------------------------------------------------------------------

  onMount(() => {
    const api = Chessground(ground, {
      fen: '8/8/8/8/8/8/8/8',
      orientation: view,
      ranksPosition: 'right',
      disableContextMenu: true,
      jsHover: true, // shows the target square under a finger
      addDimensionsCssVarsTo: box,
      animation: { enabled: false }, // glide.ts moves the pieces
      premovable: { enabled: false }, // look at the reply first
      movable: { free: false, events: { after: played } },
      drawable: { visible: false, onChange: (shapes) => (mine = shapes.map((s) => sketch(s.orig, s.dest))) },
    });
    glide = glider(api, {
      landed: (what, inMs) => onlanded?.(what, inMs),
      drawn: () => {
        const c = api.state.drawable.current;
        drawing = c?.mouseSq ? sketch(c.orig, c.dest) : null;
      },
    });
    cg = api;
    return () => {
      glide.destroy();
      api.destroy();
    };
  });

  const sketch = (from: Key, to?: Key): Mark =>
    to ? { do: 'arrow', from: from as Square, to: to as Square, tone: 'you' } : { do: 'ring', squares: [from as Square], tone: 'you' };

  $effect(() => {
    if (cg && board) show(cg, board);
  });

  let shown = '';
  function show(api: Api, b: Shown) {
    promoting = null;
    if (b.id !== turn && b.movable.color) {
      turn = b.id;
      since = performance.now();
    }
    if (b.fen !== shown) mine = [];
    shown = b.fen;
    const toMove = b.fen.split(' ')[1] === 'b' ? 'black' : 'white';
    const turned = api.state.orientation !== b.orientation;
    glide.through(
      () =>
        api.set({
          fen: b.fen,
          orientation: b.orientation,
          turnColor: toMove, // chessground marks the king of this colour
          check: !!b.check,
          lastMove: (b.last ?? undefined) as Key[] | undefined,
          movable: { color: b.movable.color ?? undefined, dests: destsOf(b) },
        }),
      b.scene || turned,
    );
  }

  /** Castling also works by dropping the king on its rook, as on Lichess. */
  function destsOf(b: BoardState): Map<Key, Key[]> {
    const dests = new Map(Object.entries(b.movable.dests) as [Key, Key[]][]);
    const pieces = read(b.fen);
    for (const king of ['e1', 'e8'] as Key[]) {
      const to = dests.get(king);
      if (!to || pieces.get(king)?.role !== 'king') continue;
      const rooks = [['g', 'h'], ['c', 'a']].filter(([side]) => to.includes((side + king[1]) as Key)).map(([, rook]) => (rook + king[1]) as Key);
      dests.set(king, [...to, ...rooks]);
    }
    return dests;
  }

  function played(from: Key, to: Key) {
    if (!cg || !board) return;
    if (!board.movable.dests[from as Square]?.includes(to as Square)) to = ((to[0] === 'h' ? 'g' : 'c') + to[1]) as Key; // king on rook
    const piece = cg.state.pieces.get(to);
    if (isPromotion(piece, to)) promoting = { from: from as Square, to: to as Square, color: piece!.color };
    else report(from + to);
  }

  function promote(role: Role, letter: string) {
    if (!promoting) return;
    const { from, to, color } = promoting;
    promoting = null;
    cg?.setPieces(new Map([[to, { role, color }]]));
    report(from + to + letter);
  }

  let lifted: Square | null = null;
  function lift(e: PointerEvent) {
    ontouch?.();
    const at = e.button === 0 ? (cg?.getKeyAtDomPos([e.clientX, e.clientY]) as Square | undefined) : undefined;
    const piece = at && cg?.state.pieces.get(at as Key);
    lifted = piece && board?.movable.color === piece.color ? at : null;
  }

  function drop(e: PointerEvent) {
    const [from, to] = [lifted, cg?.getKeyAtDomPos([e.clientX, e.clientY]) as Square | undefined];
    lifted = null;
    if (from && to && from !== to && board && !destsOf(board).get(from as Key)?.includes(to as Key)) onrefused?.(from, to);
  }

  function report(uci: string) {
    onmove?.(uci, Math.max(0, Math.round(performance.now() - since)));
  }

  // -- keyboard ------------------------------------------------------------------------------------------------------

  function pick(square: Square): Square | undefined {
    ontouch?.();
    cg?.selectSquare(square);
    return cg?.state.selected as Square | undefined;
  }

  function play(uci: string) {
    if (!cg) return;
    ontouch?.();
    const [from, to] = [uci.slice(0, 2) as Key, uci.slice(2, 4) as Key];
    const color = cg.state.pieces.get(from)!.color;
    cg.move(from, to);
    const role = PROMOTIONS.find((p) => p.letter === uci[4])?.role;
    if (role) cg.setPieces(new Map([[to, { role, color }]]));
    report(uci);
  }

  /** The column and row of a square as seen. */
  const spot = (s: Square) => {
    const [x, y] = [s.charCodeAt(0) - 97, 56 - s.charCodeAt(1)];
    return view === 'white' ? { x, y } : { x: 7 - x, y: 7 - y };
  };
</script>

<svelte:document {onvisibilitychange} onpointerup={drop} />

<div class={['board', { waiting: !board }]} bind:this={box} bind:clientWidth={width} style:--square="calc(var(---cg-width, {width}px) / 8)">
  <div class="squares"><div class="engraving"></div></div>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="ground" aria-hidden="true" bind:this={ground} onpointerdown={lift}></div>
  {#if overlay}
    <Marks marks={overlay.marks} strength={overlay.strength} {view} layer="below" quiet />
    <Marks marks={overlay.marks} strength={overlay.strength} {view} {pieces} layer="above" quiet />
  {/if}
  <Marks marks={all} {view} layer="below" />
  <Marks marks={all} {view} {pieces} layer="above" />
  {#if drawing}<Marks marks={[drawing]} {view} {pieces} layer={drawing.do === 'arrow' ? 'above' : 'below'} still />{/if}
  {#if board}<Grid {board} onpick={pick} onplay={play} oncancel={() => cg?.selectSquare(null)} />{/if}
  {#if promoting}
    <Promotion color={promoting.color} at={spot(promoting.to)} onpick={promote} oncancel={() => cg && board && show(cg, board)} />
  {/if}
</div>

<style>
  .board {
    /* Chessground makes its squares whole pixels wide. Everything that lies on the board takes that size, or the marks slip off the squares. */
    --fit: var(---cg-width, 100%);
    position: relative;
    width: 100%;
    aspect-ratio: 1;
    isolation: isolate;
  }
  .ground {
    position: absolute;
    inset: 0;
  }
  .squares {
    transition: opacity var(--scene);
  }
  .waiting .squares {
    opacity: 0.45;
  }
</style>
