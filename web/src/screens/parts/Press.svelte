<!-- The main button. One per screen: it is where the amber is. -->
<script lang="ts">
  import type { Snippet } from 'svelte';
  /** `onclick` returns true when the answer is still to come (see start.ts): she finishes her sentence first. */
  let { onclick, disabled = false, children }: { onclick: () => unknown; disabled?: boolean; children: Snippet } = $props();

  let heard = $state(false);
  let timer: ReturnType<typeof setTimeout> | undefined;
  function press() {
    if (heard) return;
    heard = onclick() === true;
    // The page is left long before that. If it is not, the wish got lost and can be made again.
    if (heard) timer = setTimeout(() => (heard = false), 15_000);
  }
  $effect(() => () => clearTimeout(timer));
</script>

<button onclick={press} {disabled} aria-busy={heard}><span>{@render children()}</span>{#if heard}<i>One moment</i>{/if}</button>

<style>
  button {
    position: relative;
    height: 52px;
    padding: 0 26px;
    border-radius: 9px;
    background: var(--lamp-fill);
    color: var(--on-lamp);
    font-size: var(--t-4);
    font-weight: 600;
    letter-spacing: -0.005em;
    white-space: nowrap;
    transition: background-color var(--quick);
  }
  button:hover {
    background: color-mix(in oklab, var(--lamp-fill) 88%, var(--ink));
  }
  button:active {
    background: color-mix(in oklab, var(--lamp-fill) 78%, var(--ink));
  }
  /* Heard, but only shown when it takes long enough to be noticed. The button keeps its size. */
  button[aria-busy='true'] {
    animation: dim var(--quick) 0.3s forwards;
    cursor: default;
  }
  button[aria-busy='true'] span {
    animation: leave var(--quick) 0.3s forwards;
  }
  i {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    font-style: normal;
    opacity: 0;
    animation: come var(--quick) 0.4s forwards;
  }
  @keyframes dim {
    to {
      background: color-mix(in oklab, var(--lamp-fill) 74%, transparent);
    }
  }
  @keyframes leave {
    to {
      opacity: 0;
    }
  }
  @keyframes come {
    to {
      opacity: 1;
    }
  }
  button:disabled {
    background: color-mix(in oklab, var(--line) 60%, transparent);
    color: var(--ink-2);
  }
</style>
