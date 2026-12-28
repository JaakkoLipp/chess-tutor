<!--
  The board for the keyboard and for screen readers: an invisible 8x8 grid over the drawn one.
  Arrow keys walk, Enter picks up and puts down, and a move can also be typed ("Nf3", Enter).
-->
<script lang="ts">
  import { read } from '@lichess-org/chessground/fen';
  import type { Key } from '@lichess-org/chessground/types';
  import type { BoardState, Square } from '../lib/protocol';
  import { readMove, sayPiece } from './moves';

  interface Props {
    board: BoardState;
    /** Pick up or put down here. Returns the square that is picked up now, if any. */
    onpick: (square: Square) => Square | undefined;
    onplay: (uci: string) => void;
    oncancel: () => void;
  }
  let { board, onpick, onplay, oncancel }: Props = $props();

  let grid: HTMLElement;
  let at = $state<Square>('e2');
  let picked = $state<Square>();
  let typed = $state('');
  let note = $state('');

  const pieces = $derived(read(board.fen));
  const rows = $derived.by(() => {
    const [files, ranks] = board.orientation === 'white' ? ['abcdefgh', '87654321'] : ['hgfedcba', '12345678'];
    return [...ranks].map((r) => [...files].map((f) => (f + r) as Square));
  });
  const flat = $derived(rows.flat());
  const targets = $derived(new Set(picked ? board.movable.dests[picked] : []));

  $effect(() => {
    void board.id;
    picked = undefined;
  });

  function describe(s: Square) {
    const what = `${s}, ${sayPiece(pieces.get(s as Key))}`;
    return s === picked ? `${what}, picked up` : targets.has(s) ? `${what}, possible` : what;
  }

  function walk(d: number) {
    const i = flat.indexOf(at);
    if ((d === 1 && i % 8 === 7) || (d === -1 && i % 8 === 0) || i + d < 0 || i + d > 63) return;
    at = flat[i + d];
    grid.querySelector<HTMLElement>(`[data-square=${at}]`)?.focus({ preventScroll: true });
  }

  function enter() {
    if (!typed) {
      const before = picked;
      picked = onpick(at);
      note = picked || before ? '' : `Nothing to move on ${at}.`;
      return;
    }
    const found = readMove(typed, pieces, board.movable.dests);
    if (found.length === 1) onplay(found[0]);
    else if (found.length) note = `More than one piece can do that. Say which, for example ${typed[0]}${found[0][0]}${typed.slice(1)}.`;
    else note = `${typed} is not possible here.`;
    typed = '';
  }

  const STEPS: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -8, ArrowDown: 8 };

  function onkeydown(e: KeyboardEvent) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key in STEPS) walk(STEPS[e.key]);
    else if (e.key === 'Enter') enter();
    else if (e.key === 'Backspace' && typed) typed = typed.slice(0, -1);
    else if (e.key === 'Escape') {
      typed = '';
      picked = undefined;
      oncancel();
    } else if (/^[a-hkqrnox1-80=-]$/i.test(e.key)) typed = (typed + e.key).slice(0, 7);
    else return;
    e.preventDefault();
    e.stopPropagation();
  }
</script>

<!-- svelte-ignore a11y_interactive_supports_focus -->
<div class="grid" role="grid" aria-label="Chess board. Arrow keys walk, Enter picks up and puts down. Or type a move like Nf3 and press Enter." bind:this={grid} {onkeydown}>
  {#each rows as row, r (r)}
    <div class="row" role="row">
      {#each row as s (s)}
        <div role="gridcell" tabindex={s === at ? 0 : -1} data-square={s} aria-label={describe(s)} aria-selected={s === picked} onfocus={() => (at = s)}></div>
      {/each}
    </div>
  {/each}
</div>
{#if typed}<output>{typed}</output>{/if}
<p class="sr-only" aria-live="assertive">{note}</p>

<style>
  .grid {
    position: absolute;
    inset: 0 auto auto 0;
    width: var(--fit, 100%);
    height: var(--fit, 100%);
    z-index: 10;
    display: grid;
    grid-template-rows: repeat(8, 1fr);
    pointer-events: none;
  }
  .row {
    display: grid;
    grid-template-columns: repeat(8, 1fr);
  }
  [role='gridcell'] {
    border-radius: 3px;
  }
  [role='gridcell']:focus-visible {
    outline: 3px solid var(--mark-you);
    outline-offset: -3px;
    box-shadow: inset 0 0 0 5px var(--square-light);
  }
  output {
    position: absolute;
    left: 50%;
    bottom: 12px;
    translate: -50% 0;
    z-index: 12;
    padding: 6px 14px;
    border-radius: 6px;
    background: var(--ink);
    color: var(--air);
    font-size: var(--t-5);
  }
</style>
