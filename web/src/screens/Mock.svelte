<!-- #/mock: the desk without a server, driven by the script in lib/mock.ts. `#/mock?line` starts at that chapter. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { Desk as DeskStore } from '../lib/desk.svelte';
  import { chapters, Script } from '../lib/mock';
  import Rail from '../parts/Rail.svelte';
  import Desk from './Desk.svelte';

  const desk = new DeskStore();
  const query = new URLSearchParams(location.hash.split('?')[1]);
  const script = new Script(desk, Number(query.get('speed')) || 1);
  const bare = query.has('bare'); // without the controls, for screenshots

  let at = $state(0);
  script.onchapter = (i) => (at = i);

  onMount(() => {
    desk.connect(script.connect);
    const first = chapters.findIndex((c) => query.has(c.name));
    void script.play(Math.max(0, first), !query.has('one'));
    return () => desk.disconnect();
  });
</script>

<Rail {desk} at="desk" />
<main><Desk {desk} /></main>
{#if !bare}
  <nav aria-label="Chapters of the recording">
    {#each chapters as c, i (c.name)}
      <button class={{ here: i === at }} title={c.title} aria-label={c.title} onclick={() => script.play(i)}></button>
    {/each}
  </nav>
{/if}

<style>
  main {
    margin-left: var(--rail);
  }
  nav {
    position: fixed;
    right: 10px;
    top: 50%;
    translate: 0 -50%;
    z-index: 40;
    display: grid;
  }
  button {
    width: 18px;
    height: 18px;
    background: radial-gradient(circle, var(--ink-2) 2.5px, transparent 3px);
    opacity: 0.5;
  }
  button:hover,
  .here {
    background: radial-gradient(circle, var(--ink) 4px, transparent 4.5px);
    opacity: 1;
  }
</style>
