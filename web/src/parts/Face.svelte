<!-- A portrait from public/people, or a printed initial while there is none. -->
<script lang="ts">
  import { fade } from 'svelte/transition';

  let { id, name, mood = '' }: { id: string; name: string; mood?: string } = $props();

  // The build lists the pictures that exist (vite.config.ts), so that a missing one is never asked for.
  const has = (file: string) => __FACES__.includes(file);
  const file = $derived(mood && has(`${id}-${mood}`) ? `${id}-${mood}` : has(id) ? id : null);

  /** The old picture stays until the new one covers it. Two half-faded pictures would show the wall behind them. */
  const stay = (_: Element) => ({ duration: 260, css: () => '' });
</script>

<span class="face">
  {#if file}
    {#key file}<img src="/people/{file}.webp" alt="" draggable="false" in:fade={{ duration: 240 }} out:stay />{/key}
  {:else}
    <svg viewBox="0 0 100 100" aria-hidden="true">
      <g>
        <path d="M-6 84C18 60 30 72 50 66s34-26 60-20" />
        <path d="M-6 96C22 72 34 84 56 77s30-24 54-19" />
        <path d="M-6 70C16 48 28 58 46 53s36-28 62-24" />
        <path d="M-6 54C14 34 26 44 42 40s38-30 66-28" />
        <path d="M-6 38C12 20 24 30 38 27s40-32 68-32" />
      </g>
      <text x="50" y="69" text-anchor="middle">{name.replace(/^The /, '')[0]}</text>
    </svg>
  {/if}
</span>

<style>
  .face {
    display: grid;
    width: 100%;
    height: 100%;
    overflow: hidden;
    border-radius: inherit;
    background: #1f3f49;
  }
  .face:has(img) {
    background: #f1ebdf;
  }
  .face > * {
    grid-area: 1 / 1;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  g {
    fill: none;
    stroke: #e39a2d;
    stroke-opacity: 0.42;
    stroke-width: 1.4;
  }
  text {
    font: 500 56px var(--serif);
    fill: #f6f3e9;
  }
</style>
