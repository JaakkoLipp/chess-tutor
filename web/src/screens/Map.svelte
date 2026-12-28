<!-- The map of what you can do: the land on the left, and beside it, in clear air, what it says. -->
<script lang="ts">
  import { MediaQuery } from 'svelte/reactivity';
  import { ask, type Skill } from '../lib/api';
  import type { Desk } from '../lib/desk.svelte';
  import { go } from '../lib/router.svelte';
  import { CLEAR } from './parts/fog';
  import Land from './parts/Land.svelte';
  import Press from './parts/Press.svelte';
  import Spark from './parts/Spark.svelte';
  import { leaves, start } from './parts/start';
  import Trouble from './parts/Trouble.svelte';
  import Way from './parts/Way.svelte';
  import { cap, count, number } from './parts/words';

  let { desk }: { desk: Desk } = $props();

  const map = ask('map');
  const people = ask('people');
  const data = $derived(map.data);
  const skills = $derived(data?.skills ?? []);
  /** Highest first, what is still in fog at the end. */
  const known = (s: { sure: number }) => s.sure >= CLEAR;
  const ranked = $derived([...skills].sort((a, b) => Number(known(b)) - Number(known(a)) || (known(a) ? b.rating - a.rating : b.sure - a.sure)));

  let chosen = $state<string | null>(null);
  let pointed = $state<string | null>(null);
  const skill = $derived(skills.find((s) => s.id === chosen) ?? null);
  const visitor = $derived(skill && people.data?.visitors.find((p) => p.attacks === skill.name));

  // -- what has cleared since the last visit ---------------------------------------------------------------------------------

  const KEY = 'luft.fog';
  const before: Record<string, number> = (() => {
    try {
      return JSON.parse(localStorage.getItem(KEY) ?? '{}');
    } catch {
      return {};
    }
  })();
  const cleared = $derived(skills.filter((s) => s.id in before && s.sure - before[s.id] > 0.04).map((s) => s.name));
  $effect(() => {
    if (!skills.length) return;
    try {
      localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(skills.map((s) => [s.id, s.sure]))));
    } catch {
      // Without storage the fog lifts from the beginning each time.
    }
  });

  // -- the page --------------------------------------------------------------------------------------------------------------

  const stacked = new MediaQuery('(max-width: 640px), (max-aspect-ratio: 1/1)');
  let side = $state(0);
  const inset = $derived(stacked.current ? { left: 4, right: 4, top: 26, bottom: 44 } : { left: 104, right: Math.max(300, side + 22), top: 34, bottom: 34 });

  let panel: HTMLElement;
  let head = $state<HTMLElement>();

  /** Choosing leads to the text beside the map, and closing it leads back to where you were. */
  function choose(id: string | null) {
    const [was, inside] = [chosen, panel.contains(document.activeElement)];
    chosen = id;
    requestAnimationFrame(() => {
      if (id) {
        head?.focus({ preventScroll: true });
        if (stacked.current) panel.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      } else if (was && inside) panel.querySelector<HTMLElement>(`[data-skill=${was}]`)?.focus({ preventScroll: true });
    });
  }

  const day = (at: string) => new Date(at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });

  function stands(s: Skill): string[] {
    if (!s.n) return ['Nothing has been seen of this yet. The fog lifts with the first positions and games.'];
    const tried = s.tried ? `${cap(count(s.tried, 'position'))} tried, ${s.right === s.tried ? 'all right' : s.right ? `${number(s.right)} right` : 'none right'}.` : 'No positions tried yet.';
    const cost = s.games ? `It cost you something in ${count(s.games, 'game')}.` : 'It has not cost you a game yet.';
    return known(s) ? [tried, cost] : [tried, cost, 'Still in fog: that is too little to put a height on it.'];
  }
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && chosen && choose(null)} />

<section class="map" aria-label="Your map">
  <div class="view">
    <Land {skills} {before} {inset} {chosen} {pointed} onchoose={choose} onpoint={(id) => (pointed = id)} />
  </div>

  <div class="side" bind:this={panel} bind:clientWidth={side}>
    {#if map.failed}
      <Trouble onagain={() => map.load()} />
    {:else if skill}
      <article class="one">
        <div class="back"><Way back onclick={() => choose(null)}>All skills</Way></div>
        <h1 tabindex="-1" bind:this={head}>{skill.name}</h1>
        <p class="what">{cap(skill.what)}.</p>
        {#if known(skill)}
          <div class="height">
            <p class="figure tabular">{skill.rating}</p>
            {#if skill.history.length > 1}
              <div class="course">
                <div class="line"><Spark values={skill.history} dot label="Its height over time, from {skill.history[0]} to {skill.rating}" /></div>
                <p class="small tabular">{skill.history[0]} when it was new</p>
              </div>
            {/if}
          </div>
        {/if}
        {#if skill.now}<p class="goal"><i></i>Your goal at the moment</p>{/if}
        {#each stands(skill) as line (line)}<p>{line}</p>{/each}
        <div class="habit"><p class="small">What helps</p><p>{skill.habit}</p></div>
        {#if skill.practice}<Press onclick={() => start(desk, 'start_cards', { skill: skill.id })}>Practise this</Press>{/if}
        {#if leaves(desk)}<p class="small">{leaves(desk)}</p>{/if}
        {#if visitor}<Way onclick={() => go(`play?who=${visitor.id}`)}>{visitor.name} tests exactly this</Way>{/if}
      </article>
    {:else if data}
      <header>
        <h1>Your level</h1>
        <p class="figure tabular"><small>about</small> {data.level}</p>
        <p class="small">{data.known ? `Give or take ${data.give}.` : 'A guess so far. It needs a few of your moves.'}</p>
        {#if data.levels.length > 2}
          <div class="moved">
            <div class="line"><Spark values={[...data.levels.map((l) => l.level), data.level]} dot label="Your level over time, from {data.levels[0].level} to {data.level}" /></div>
            <p class="small tabular"><span>{data.levels[0].level} on {day(data.levels[0].at)}</span><span>now</span></p>
          </div>
        {/if}
      </header>
      {#if skills.every((s) => !s.n)}<p class="cleared">Everything is still in fog. It lifts with the first lesson and the first games.</p>
      {:else if cleared.length}<p class="cleared">Clearer since you were last here: {cleared.length > 3 ? `${cleared.slice(0, 3).join(', ')} and more` : cleared.join(', ')}.</p>{/if}
      <ul aria-label="All skills">
        {#each ranked as s (s.id)}
          <li>
            <button data-skill={s.id} class={{ pointed: pointed === s.id }} onclick={() => choose(s.id)} onpointerenter={() => (pointed = s.id)} onpointerleave={() => (pointed = null)}>
              <span class="air" style:--sure={s.sure}></span>
              <span class="name">{s.name}</span>
              {#if s.now}<span class="now">your goal</span>{/if}
              <span class="tabular">{known(s) ? s.rating : 'in fog'}</span>
            </button>
          </li>
        {/each}
      </ul>
      <p class="small key">Height is how well it goes, a line for every 25 points. Fog is what Maren has not seen enough of.</p>
    {/if}
  </div>
</section>

<style>
  /* The land runs on under the rail and under the text; there it thins out into the page. */
  .map {
    --side: clamp(330px, 28vw, 470px);
    position: relative;
    height: 100dvh;
    margin-left: calc(-1 * var(--rail));
    overflow: hidden;
  }
  .view {
    position: absolute;
    inset: 0;
    mask: linear-gradient(90deg, transparent 20px, #000 170px calc(100% - var(--side) - 50px), rgb(0 0 0 / 0.5) calc(100% - var(--side) + 14px), transparent calc(100% - var(--side) + 84px));
  }
  .side {
    position: absolute;
    inset: 0 0 0 auto;
    display: flex;
    flex-direction: column;
    width: var(--side);
    padding: clamp(28px, 6vh, 64px) clamp(24px, 3vw, 56px) 28px 76px;
    overflow-y: auto;
    scrollbar-width: none;
  }
  h1 {
    font-size: var(--t-2);
    font-weight: 550;
    color: var(--ink-2);
    outline: none;
  }
  .figure {
    font: 400 clamp(3rem, 4.4vw, 4.5rem) / 1 var(--serif);
    letter-spacing: -0.03em;
    font-variant-numeric: lining-nums tabular-nums;
  }
  small {
    margin-right: 0.12em;
    font-size: 0.36em;
    letter-spacing: 0;
    color: var(--ink-2);
  }
  .small {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  header .figure {
    margin: 4px 0 6px;
  }
  .moved {
    margin-top: 16px;
    color: var(--sky);
  }
  .moved .line {
    height: 44px;
    margin-right: 6px;
  }
  .moved p {
    display: flex;
    justify-content: space-between;
    padding-top: 6px;
  }
  .cleared {
    margin-top: 18px;
    font: 400 var(--t-4) / 1.35 var(--serif);
  }

  ul {
    margin: clamp(16px, 3vh, 30px) 0 14px;
  }
  li button {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    min-height: clamp(30px, 3.9vh, 40px);
    border-top: 1px solid color-mix(in oklab, var(--line) 70%, transparent);
    text-align: left;
    transition: color var(--quick);
  }
  li:last-child button {
    border-bottom: 1px solid color-mix(in oklab, var(--line) 70%, transparent);
  }
  .name {
    flex: 1;
  }
  .now {
    font-size: var(--t-1);
    color: var(--lamp-text);
  }
  li .tabular {
    color: var(--ink-2);
    font-size: var(--t-2);
  }
  li button:hover,
  li button.pointed,
  li button:hover .tabular,
  li button.pointed .tabular {
    color: var(--sky);
  }
  /* A window onto the hill: clear when it is well known, misted when it is not. */
  .air {
    flex: none;
    width: 11px;
    height: 11px;
    border-radius: 50%;
    background: color-mix(in oklab, var(--ink-2) calc(var(--sure) * 100%), transparent);
    box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--ink-2) 45%, transparent);
  }
  .key {
    margin-top: auto;
  }

  .one {
    display: grid;
    justify-items: start;
    align-content: start;
    gap: 10px;
    animation: appear var(--scene);
  }
  .back {
    margin-bottom: clamp(8px, 3vh, 34px);
  }
  .one h1 {
    font: 400 clamp(2rem, 2.7vw, 2.9rem) / 1.05 var(--serif);
    letter-spacing: -0.02em;
    color: var(--ink);
  }
  .what {
    font: 400 var(--t-5) / 1.3 var(--serif);
    color: var(--ink-2);
    text-wrap: balance;
  }
  .height {
    display: flex;
    align-items: flex-end;
    gap: 22px;
    width: 100%;
    margin: 14px 0 8px;
  }
  .course {
    flex: 1;
    min-width: 0;
    color: var(--sky);
  }
  .course .line {
    height: 40px;
    margin-right: 6px;
  }
  .course p {
    padding-top: 5px;
  }
  .goal {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 550;
  }
  .goal i {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: var(--lamp-fill);
  }
  .habit {
    margin: 12px 0 14px;
    padding-top: 14px;
    border-top: 1px solid var(--line);
  }
  .habit p + p {
    margin-top: 3px;
    font: 400 var(--t-5) / 1.36 var(--serif);
    text-wrap: pretty;
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }

  @media (max-width: 640px), (max-aspect-ratio: 1/1) {
    .map {
      height: auto;
      overflow: visible;
    }
    .view {
      position: relative;
      inset: auto;
      height: min(64vh, 640px);
      mask: linear-gradient(#000 calc(100% - 60px), transparent);
    }
    .side {
      position: static;
      width: auto;
      max-width: 40rem;
      padding: 6px 20px calc(84px + env(safe-area-inset-bottom));
      margin-inline: auto;
    }
    li button {
      min-height: 44px;
    }
    .key {
      margin-top: 4px;
    }
    .back {
      margin-bottom: 0;
    }
  }
</style>
