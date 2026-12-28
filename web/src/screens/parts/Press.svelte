<!-- The main button. One per screen: it is where the amber is. -->
<script lang="ts">
  import type { Snippet } from 'svelte';
  let { onclick, disabled = false, children }: { onclick: () => void; disabled?: boolean; children: Snippet } = $props();
</script>

<button {onclick} {disabled}>{@render children()}</button>

<style>
  button {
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
  button:disabled {
    background: color-mix(in oklab, var(--line) 60%, transparent);
    color: var(--ink-2);
  }
</style>
