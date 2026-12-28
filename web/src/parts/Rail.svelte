<!-- The way through the app: a slim rail on the left, a bar at the bottom on a phone. -->
<script lang="ts">
  import type { Desk } from '../lib/desk.svelte';
  import { route } from '../lib/router.svelte';
  import { screens } from '../screens';
  import Icon from './Icon.svelte';

  let { desk, at = route.path }: { desk: Desk; at?: string } = $props();

  const items = $derived(
    screens.flatMap((s) => {
      if (!s.rail) return [];
      // Positions and games inside a lesson belong to the lesson.
      const scene = desk.room?.lesson ? 'lesson' : desk.room?.scene;
      const running = !!scene && !!s.scenes?.includes(scene);
      return [{ ...s.rail, to: running ? 'desk' : s.path, here: at === s.path || (at === 'desk' && running) }];
    }),
  );
</script>

<nav class={['rail', { desk: at === 'desk' }]} aria-label="Main">
  <a class="name" href="#/" aria-label="Luft, home">Luft</a>
  <ul>
    {#each items as i (i.label)}
      <li><a href="#/{i.to}" class={{ here: i.here }} aria-current={i.here ? 'page' : undefined}><Icon name={i.icon} size={24} /><span>{i.label}</span></a></li>
    {/each}
  </ul>
</nav>

<style>
  .rail {
    position: fixed;
    inset: 0 auto 0 0;
    z-index: 30;
    display: flex;
    flex-direction: column;
    align-items: center;
    width: var(--rail);
    padding: 18px 0;
  }
  .name {
    font: 500 1.5rem / 1 var(--serif);
    letter-spacing: -0.02em;
    padding: 8px;
  }
  ul {
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin-block: auto;
  }
  li:last-child {
    margin-top: 0;
  }
  a {
    transition: color var(--quick);
  }
  li a {
    display: grid;
    justify-items: center;
    gap: 5px;
    width: 72px;
    padding: 9px 2px;
    color: var(--ink-2);
    font-size: 0.71875rem;
    line-height: 1.15;
    text-align: center;
    letter-spacing: 0.005em;
  }
  li a:hover,
  li a.here {
    color: var(--ink);
  }
  .here {
    font-weight: 600;
  }
  .here :global(svg) {
    stroke-width: 1.9;
  }

  /* A phone on its side has no height for words. */
  @media (max-height: 520px) and (min-aspect-ratio: 1/1) {
    .rail {
      padding: 6px 0;
    }
    .name {
      padding: 4px;
      font-size: 1.125rem;
    }
    ul {
      gap: 0;
    }
    li a {
      width: 48px;
      padding: 9px 0;
    }
    li a span {
      position: absolute;
      clip-path: inset(50%);
      width: 1px;
      overflow: hidden;
    }
  }

  /* On a phone it lies at the bottom, and on the desk it makes room for the board. */
  @media (max-width: 640px) {
    .rail {
      inset: auto 0 0 0;
      width: auto;
      padding: 0 4px env(safe-area-inset-bottom);
      background: color-mix(in oklab, var(--air) 94%, transparent);
      border-top: 1px solid var(--line);
    }
    .rail.desk,
    .name {
      display: none;
    }
    ul {
      flex-direction: row;
      width: 100%;
      max-width: 520px;
      gap: 0;
    }
    li {
      flex: 1;
      min-width: 0;
    }
    li a {
      width: auto;
      gap: 3px;
      padding: 8px 0 7px;
      font-size: 0.65625rem;
      letter-spacing: 0;
      white-space: nowrap;
    }
  }
</style>
