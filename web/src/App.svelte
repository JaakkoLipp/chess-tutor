<script lang="ts">
  import { desk } from './lib/desk.svelte';
  import { light } from './lib/light.svelte';
  import { untrack } from 'svelte';
  import { go, route } from './lib/router.svelte';
  import { socket } from './lib/socket';
  import Rail from './parts/Rail.svelte';
  import { screens } from './screens';

  light.follow();

  const screen = $derived(screens.find((s) => s.path === route.path) ?? screens[0]);
  const alone = $derived(route.path === 'mock' || route.path === 'lab'); // these two work without a server

  $effect(() => {
    if (!alone) desk.connect(socket);
  });

  // Whoever starts something is led to the desk, and home again when it is over. So a screen only has to say
  // `desk.act(...)`. "Something" is a scene with its game: a moment inside a game is still the same thing.
  const what = $derived.by(() => {
    const room = desk.room;
    if (!room || room.scene === 'lobby') return room ? 'lobby' : null;
    return `${room.scene === 'moment' || room.scene === 'explore' ? 'game' : room.scene} ${room.game?.id ?? ''}`;
  });
  let before: string | null = null;
  $effect(() => {
    const now = what;
    if (!now || alone) return;
    if (before && before !== now) {
      if (now !== 'lobby') go('desk');
      else if (untrack(() => route.path) === 'desk') go('');
    }
    before = now;
  });
</script>

<div class="app">
  {#if route.path === 'mock'}
    {#await import('./screens/Mock.svelte') then { default: Mock }}<Mock />{/await}
  {:else if route.path === 'lab'}
    {#await import('./screens/Lab.svelte') then { default: Lab }}<Lab />{/await}
  {:else}
    <Rail {desk} />
    <main><screen.view {desk} {...screen.props} /></main>
  {/if}
</div>

<style>
  .app {
    --rail: 80px;
  }
  .app::before {
    content: '';
    position: fixed;
    inset: 0;
    background: var(--light);
  }
  main {
    margin-left: var(--rail);
  }
  @media (max-width: 640px) {
    .app {
      --rail: 0px;
    }
  }
  @media (max-height: 520px) and (min-aspect-ratio: 1/1) {
    .app {
      --rail: 52px;
    }
  }
</style>
