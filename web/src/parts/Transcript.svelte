<!-- What was said before, smaller and calmer. The top fades into fog. -->
<script lang="ts">
  import type { Line } from '../lib/desk.svelte';
  let { lines, foe = '' }: { lines: Line[]; foe?: string } = $props();

  /** Lines of one message read as one paragraph. */
  const paragraphs = $derived.by(() => {
    const list: Line[] = [];
    for (const l of lines) {
      const before = list.at(-1);
      if (before && l.msg && before.msg === l.msg) list[list.length - 1] = { ...before, text: `${before.text} ${l.text}` };
      else list.push(l);
    }
    return list;
  });

  let box: HTMLElement;
  $effect(() => {
    void paragraphs;
    box.scrollTop = box.scrollHeight;
  });
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div class="transcript" bind:this={box} role="log" aria-live="off" aria-label="What was said before" tabindex="0">
  {#each paragraphs as p (p.id)}
    <p class={p.who}>{#if p.who === 'foe' && foe}<b>{foe}</b>{/if}{p.text}</p>
  {/each}
</div>

<style>
  .transcript {
    min-height: 0;
    overflow-y: auto;
    scrollbar-width: none;
    overscroll-behavior: contain;
    display: flex;
    flex-direction: column;
    gap: 11px;
    padding-top: 56px;
    mask: linear-gradient(transparent 8px, #000 84px);
  }
  .transcript:focus-visible {
    outline-offset: -2px;
  }
  p:first-child {
    margin-top: auto;
  }
  p {
    animation: settle var(--scene) var(--ease);
  }
  .maren {
    font: 400 var(--t-4) / 1.42 var(--serif);
    color: var(--ink-2);
  }
  .you {
    margin-left: 34px;
    color: var(--sky);
  }
  .foe {
    color: var(--ink-2);
    font-size: var(--t-2);
  }
  .foe b {
    margin-right: 6px;
    font-weight: 600;
  }
  /* A line that has just been the large one moves up into its place. */
  @keyframes settle {
    from {
      opacity: 0;
      translate: 0 18px;
    }
  }
</style>
