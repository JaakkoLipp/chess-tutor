<!-- The server did not answer: what is wrong, and what to do. -->
<script lang="ts">
  import Way from './Way.svelte';
  let { onagain }: { onagain: () => void } = $props();
</script>

<div role="alert">
  <p>Luft does not answer on this computer. Is it still running?</p>
  <Way onclick={onagain}>Try again</Way>
</div>

<style>
  div {
    display: grid;
    gap: 4px;
    justify-items: start;
    max-width: 24rem;
    padding-block: 12px;
  }
  p {
    font: 400 var(--t-5) / 1.35 var(--serif);
  }
</style>
