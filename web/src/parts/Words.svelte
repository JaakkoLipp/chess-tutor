<!-- The sentence that is being said. All of it is laid out from the start, so nothing moves while the words appear. -->
<script lang="ts">
  import type { Line } from '../lib/desk.svelte';
  import type { Square } from '../lib/protocol';

  interface Props {
    line: Line;
    /** Share of the sentence that has been said, 0 to 1. */
    shown: number;
    onpoint: (square: Square | null) => void;
  }
  let { line, shown, onpoint }: Props = $props();

  /** Words with their share of the sentence. Names of squares are set apart: they can be pointed at. */
  const words = $derived.by(() => {
    const list = line.text.split(/\s+/).filter(Boolean);
    const total = list.reduce((n, w) => n + w.length + 1, 0);
    let at = 0;
    return list.map((text) => {
      const start = at / total;
      at += text.length + 1;
      const [, before = '', square, after = ''] = text.match(/^(.*?)\b([a-h][1-8])\b(.*)$/) ?? [];
      return { text, start, before, square: square as Square | undefined, after };
    });
  });
</script>

<p class={line.who} aria-hidden="true">
  {#each words as w, i (i)}<span class={['word', { on: shown >= 1 || w.start < shown }]}
      >{#if w.square}{w.before}<button tabindex="-1" onpointerenter={() => onpoint(w.square!)} onpointerleave={() => onpoint(null)} onclick={() => onpoint(w.square!)}>{w.square}</button>{w.after}{:else}{w.text}{/if}</span
    >{' '}{/each}
</p>

<style>
  p {
    text-wrap: pretty;
  }
  /* Words come out of the fog. A square and its comma stay together. */
  .word {
    white-space: nowrap;
    opacity: 0;
    filter: blur(3px);
    transition:
      opacity 220ms ease-out,
      filter 220ms ease-out;
  }
  .word.on {
    opacity: 1;
    filter: none;
  }
  button {
    font: inherit;
    color: inherit;
    text-decoration: underline dotted 1.5px;
    text-decoration-color: var(--lamp);
    text-underline-offset: 0.2em;
    cursor: help;
  }
  .you button {
    text-decoration-color: var(--sky);
  }
</style>
