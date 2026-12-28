<!--
  The game as a barometer would have written it: your chance to win, move by move. Maren's moments are rings on the
  line, the move she liked is a diamond. Point at it to see a move, press to go there.
-->
<script lang="ts">
  import type { PlayedMove, ReviewState } from '../lib/protocol';

  interface Props {
    review: ReviewState;
    moves: PlayedMove[];
    /** The position the game began with, when it was not the usual one. */
    start?: string | null;
    /** False while a moment is being talked about: then it only shows. */
    live: boolean;
    ongoto: (ply: number) => void;
  }
  let { review, moves, start, live, ongoto }: Props = $props();

  let [width, height] = $state([0, 0]) as [number, number];
  let hover = $state<number | null>(null);
  let held = false;

  const SIDE = 7; // room for a mark at either end
  const n = $derived(moves.length);
  /** Half moves that lie before this game, for games from a set position. */
  const before = $derived.by(() => {
    const [, turn, , , , full] = start?.split(' ') ?? [];
    return start ? 2 * (Number(full ?? 1) - 1) + (turn === 'b' ? 1 : 0) : 0;
  });

  const x = (ply: number) => SIDE + (n ? ply / n : 0) * (width - 2 * SIDE);
  const y = (win: number) => SIDE + (1 - win / 100) * (height - 2 * SIDE);
  /** What has been measured. Before the first and after the last of it the line runs on level, as a barograph does. */
  const known = $derived.by(() => {
    const list = review.curve.flatMap((win, ply) => (win === null || ply > n ? [] : [{ ply, win }]));
    if (list.length && list[0].ply > 0) list.unshift({ ply: 0, win: list[0].win });
    if (list.length && list[list.length - 1].ply < n) list.push({ ply: n, win: list[list.length - 1].win });
    return list;
  });

  /** Level at every point, so the line never shows a hill that was not there. */
  const line = $derived(
    known.reduce((d, p, i) => {
      if (!i) return `M${x(p.ply)} ${y(p.win)}`;
      const [a, b] = [x(known[i - 1].ply), x(p.ply)];
      const middle = (a + b) / 2;
      return `${d}C${middle} ${y(known[i - 1].win)} ${middle} ${y(p.win)} ${b} ${y(p.win)}`;
    }, ''),
  );
  const area = $derived(known.length ? `${line}V${y(50)}H${x(known[0].ply)}Z` : '');

  const win = (ply: number) => {
    const next = known.findIndex((p) => p.ply >= ply);
    if (next < 0) return known.at(-1)?.win ?? 50;
    const [a, b] = [known[Math.max(0, next - 1)], known[next]];
    return b.ply === a.ply ? b.win : a.win + ((b.win - a.win) * (ply - a.ply)) / (b.ply - a.ply);
  };
  /** A mark stands after the move it is about, where the line has already moved. */
  const after = (ply: number) => Math.min(n, ply - before + 1);

  function name(ply: number) {
    if (!ply || !moves[ply - 1]) return 'Start';
    const half = before + ply - 1;
    return `${Math.floor(half / 2) + 1}${half % 2 ? '…' : '.'} ${moves[ply - 1].san}`;
  }

  const at = (e: PointerEvent) => {
    const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
    return Math.max(0, Math.min(n, Math.round(((e.clientX - box.left - SIDE) / (box.width - 2 * SIDE)) * n)));
  };
  function go(ply: number) {
    if (live && ply !== review.ply) ongoto(ply);
  }
</script>

<div
  class={['curve', { live }]}
  role="slider"
  tabindex={live ? 0 : -1}
  aria-label="Your chances through the game"
  aria-disabled={!live}
  aria-valuemin={0}
  aria-valuemax={n}
  aria-valuenow={review.ply}
  aria-valuetext="{name(review.ply)}, your chance to win {Math.round(win(review.ply))} percent"
  bind:clientWidth={width}
  bind:clientHeight={height}
  onpointerdown={(e) => {
    if (!live) return;
    held = true;
    e.currentTarget.setPointerCapture(e.pointerId);
    go(at(e));
  }}
  onpointermove={(e) => {
    if (!live) return;
    hover = at(e);
    if (held) go(hover);
  }}
  onpointerup={() => (held = false)}
  onpointercancel={() => (held = false)}
  onpointerleave={() => (hover = null)}
>
  {#if width && known.length}
    <svg {width} {height} aria-hidden="true">
      <clipPath id="curve-above"><rect x="0" y="0" {width} height={y(50)} /></clipPath>
      <clipPath id="curve-below"><rect x="0" y={y(50)} {width} height={height - y(50)} /></clipPath>
      <path class="yours" d={area} clip-path="url(#curve-above)" />
      <path class="theirs" d={area} clip-path="url(#curve-below)" />
      <path class="even" d="M{SIDE} {y(50)}H{width - SIDE}" />
      <path class="line" d={line} />
      {#if hover !== null && hover !== review.ply}<path class="ghost" d="M{x(hover)} 0V{height}" />{/if}
      <path class="here" d="M{x(review.ply)} 0V{height}" />
      {#each review.moments as m (m.id)}<circle class={['moment', { solved: m.solved }]} cx={x(after(m.ply))} cy={y(win(after(m.ply)))} r="4.5" />{/each}
      {#if review.good !== null}<path class="good" d="M0-6L6 0L0 6L-6 0Z" transform="translate({x(after(review.good))} {y(win(after(review.good)))})" />{/if}
      <circle class="dot" cx={x(review.ply)} cy={y(win(review.ply))} r="4" />
    </svg>
    {#if hover !== null}<span class="name tabular" style:left="{Math.max(34, Math.min(width - 34, x(hover)))}px">{name(hover)}</span>{/if}
  {/if}
</div>

<style>
  .curve {
    position: relative;
    height: 100%;
    touch-action: none;
  }
  .live {
    cursor: pointer;
  }
  svg {
    position: absolute;
    inset: 0;
    overflow: visible;
  }
  path,
  circle {
    fill: none;
    stroke-width: 1.5;
    stroke-linejoin: round;
  }
  .line {
    stroke: var(--ink);
  }
  .yours {
    fill: color-mix(in oklab, var(--sky) 20%, transparent);
  }
  .theirs {
    fill: color-mix(in oklab, var(--ink-2) 17%, transparent);
  }
  .even {
    stroke: var(--line);
    stroke-width: 1;
  }
  .here {
    stroke: var(--sky);
    stroke-width: 1;
  }
  .ghost {
    stroke: var(--line);
    stroke-width: 1;
  }
  .dot {
    fill: var(--sky);
    stroke: var(--air);
  }
  .moment {
    fill: var(--air);
    stroke: var(--lamp-fill);
    stroke-width: 2.25;
  }
  .moment.solved {
    fill: var(--lamp-fill);
  }
  .good {
    fill: var(--good);
    stroke: var(--air);
  }
  .name {
    position: absolute;
    bottom: calc(100% + 1px);
    translate: -50% 0;
    padding: 0 6px;
    white-space: nowrap;
    font-size: var(--t-1);
    line-height: 17px;
    border-radius: 3px;
    background: var(--ink);
    color: var(--air);
    pointer-events: none;
  }
</style>
