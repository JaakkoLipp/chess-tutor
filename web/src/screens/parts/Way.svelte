<!-- A quiet way on: words and a thin arrow. -->
<script lang="ts">
  import type { Snippet } from 'svelte';
  let { onclick, back = false, label, children }: { onclick: () => void; back?: boolean; label?: string; children: Snippet } = $props();
</script>

<button class={{ back }} {onclick} aria-label={label}>
  <span>{@render children()}</span>
  <svg viewBox="0 0 22 12" width="22" height="12" aria-hidden="true"><path d="M1 6h19M15.5 1.5 20 6l-4.5 4.5" /></svg>
</button>

<style>
  button {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    min-height: 40px;
    font-weight: 550;
    white-space: nowrap;
  }
  .back {
    flex-direction: row-reverse;
  }
  .back svg {
    rotate: 180deg;
  }
  svg {
    flex: none;
    fill: none;
    stroke: var(--lamp);
    stroke-width: 1.5;
    stroke-linecap: round;
    stroke-linejoin: round;
    transition: translate var(--calm) var(--ease);
  }
  span {
    text-decoration: underline 1px transparent;
    text-underline-offset: 0.25em;
    transition: text-decoration-color var(--quick);
  }
  button:hover span {
    text-decoration-color: currentColor;
  }
  button:hover svg {
    translate: 3px 0;
  }
  .back:hover svg {
    translate: -3px 0;
  }
</style>
