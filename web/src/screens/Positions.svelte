<!--
  Positions: moments from your own games. The ones that wait lie on the table, the others are on their way back along a
  line of days. What is in them is never said here, not even that something is.
-->
<script lang="ts">
  import { fade } from 'svelte/transition';
  import { ask, type Card } from '../lib/api';
  import type { Desk } from '../lib/desk.svelte';
  import Homework from './parts/Homework.svelte';
  import Press from './parts/Press.svelte';
  import { leaves, start } from './parts/start';
  import Still from './parts/Still.svelte';
  import Trouble from './parts/Trouble.svelte';
  import { cap, count, number } from './parts/words';

  let { desk }: { desk: Desk } = $props();

  const positions = ask('positions');
  const data = $derived(positions.data);
  const of = (state: Card['state']) => (data?.cards ?? []).filter((c) => c.state === state);
  const waiting = $derived(of('waiting'));
  const learned = $derived(of('learned'));
  /** The ones that come back, day by day; the server sends them in order. */
  const days = $derived.by(() => {
    const out: { due: string; cards: Card[] }[] = [];
    for (const c of of('coming')) {
      const day = out.find((d) => d.due === c.due);
      if (day) day.cards.push(c);
      else out.push({ due: c.due, cards: [c] });
    }
    return out;
  });

  const SHOWN = 12;
  const from = (c: Card) => [c.foe, c.when].filter(Boolean).join(', ');
  const say = (c: Card) => `Position from your game with ${from(c)}. ${cap(c.you)} to move.`;

  const head = $derived.by(() => {
    if (!data) return '';
    if (waiting.length) return `${cap(count(waiting.length, 'position'))} ${waiting.length === 1 ? 'is' : 'are'} waiting.`;
    return data.cards.length ? 'Nothing is waiting today.' : 'No positions yet.';
  });
  const text = $derived.by(() => {
    if (!data) return '';
    if (waiting.length) return 'All of them are from your own games. What is in them, you find out at the board.';
    if (days.length) return `The next ${days[0].cards.length === 1 ? 'one comes' : 'ones come'} back ${days[0].due}. Until then you can practise a subject.`;
    return data.cards.length ? 'You have learned all of them. New ones come from your next games.' : 'After a game, the moments that mattered come back here: after a day, a week and a month. Until then you can practise a subject.';
  });
</script>

<section class="positions" aria-label="Positions">
  <div class="lead">
    {#if positions.failed}
      <Trouble onagain={() => positions.load()} />
    {:else if data}
      <div in:fade={{ duration: 240 }}>
        <h1>{head}</h1>
        <p class="text">{text}</p>
        {#if waiting.length}<Press onclick={() => start(desk, 'start_cards')}>{waiting.length === 1 ? 'Look at it' : 'Look at them'}</Press>{/if}
        {#if leaves(desk)}<p class="small kept">{leaves(desk)}</p>{/if}
        {#if data.homework?.kind === 'positions'}<div class="homework"><Homework task={data.homework} /></div>{/if}
      </div>
    {/if}
  </div>

  <div class="table">
    {#if waiting.length}
      <ul class="waiting" in:fade={{ duration: 300 }}>
        {#each waiting.slice(0, SHOWN) as c (c.id)}
          <li><Still fen={c.fen} side={c.you} label={say(c)} /><p class="small" aria-hidden="true"><b>{c.foe}</b> {c.when}</p></li>
        {/each}
      </ul>
      {#if waiting.length > SHOWN}<p class="small">And {number(waiting.length - SHOWN)} more.</p>{/if}
    {:else if !data}
      <ul class="waiting" aria-hidden="true">{#each { length: 6 }, i (i)}<li><span class="ghost" style:opacity={1 - i * 0.15}></span></li>{/each}</ul>
    {/if}
  </div>

  {#if days.length || learned.length}
    <div class="coming" in:fade={{ duration: 300 }}>
      <h2>Coming back</h2>
      <ol>
        {#each days as d (d.due)}
          <li>
            <p class="day">{cap(d.due.replace(/^on /, ''))}</p>
            <div class="pile">{#each d.cards.slice(0, 3) as c (c.id)}<div><Still fen={c.fen} side={c.you} label={say(c)} /></div>{/each}</div>
            {#if d.cards.length > 1}<p class="small">{cap(count(d.cards.length, 'position'))}</p>{/if}
          </li>
        {/each}
        {#if learned.length}
          <li class="learned">
            <p class="day">Learned</p>
            <div class="pile">{#each learned.slice(0, 4) as c (c.id)}<div><Still fen={c.fen} side={c.you} label={say(c)} /></div>{/each}</div>
            <p class="small">{cap(count(learned.length, 'position'))}, solved after a day, a week and a month.</p>
          </li>
        {/if}
      </ol>
    </div>
  {/if}

  {#if data}
    <div class="themes" in:fade={{ duration: 300 }}>
      <div>
        <h2>Practise a subject</h2>
        <p class="small">Fresh positions, not from your games. Now and then there is one with nothing in it.</p>
      </div>
      <ul>
        {#each data.themes as t (t.id)}
          <li><button onclick={() => start(desk, 'start_cards', { skill: t.id })} aria-label="Practise: {t.what}"><span>{cap(t.what)}</span><i>{t.name}</i></button></li>
        {/each}
      </ul>
    </div>
  {/if}
</section>

<style>
  .positions {
    position: relative;
    display: grid;
    grid-template-columns: minmax(250px, 0.62fr) minmax(0, 1fr);
    gap: clamp(28px, 5vw, 96px);
    max-width: 1560px;
    margin-inline: auto;
    padding: clamp(32px, 9vh, 110px) clamp(20px, 6vw, 130px) 96px;
  }
  .small {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  h1 {
    font: 400 clamp(2.2rem, 1.3rem + 2.4vw, 4rem) / 1.06 var(--serif);
    letter-spacing: -0.025em;
    text-wrap: balance;
  }
  h2 {
    font: 400 var(--t-6) / 1.2 var(--serif);
    letter-spacing: -0.01em;
  }
  .text {
    max-width: 24rem;
    margin: 16px 0 24px;
    font-size: var(--t-4);
    color: var(--ink-2);
    text-wrap: pretty;
  }
  .kept {
    max-width: 22rem;
    padding-top: 10px;
  }
  .homework {
    max-width: 21rem;
    margin-top: 34px;
    padding-top: 14px;
    border-top: 1px solid var(--line);
  }

  .waiting {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(150px, 29vw), 1fr));
    gap: 22px 20px;
  }
  .waiting p {
    padding-top: 7px;
    line-height: 1.3;
  }
  .waiting b {
    font-weight: 600;
    color: var(--ink);
  }
  .table > p {
    padding-top: 18px;
  }
  .ghost {
    display: block;
    aspect-ratio: 1;
    border-radius: 2px;
    box-shadow: inset 0 0 0 1px var(--line);
  }

  /* The days to come, on one line. */
  .coming,
  .themes {
    grid-column: 1 / -1;
  }
  .coming ol {
    display: flex;
    gap: 34px;
    margin-top: 20px;
    padding-bottom: 8px;
    border-top: 1px solid var(--line);
    overflow-x: auto;
    scrollbar-width: none;
  }
  .coming li {
    flex: none;
    position: relative;
    max-width: 340px;
    padding-top: 14px;
  }
  .coming li::before {
    content: '';
    position: absolute;
    top: -1px;
    left: 0;
    width: 1px;
    height: 9px;
    background: var(--ink-2);
  }
  .day {
    padding-bottom: 9px;
    font-weight: 550;
  }
  .pile {
    display: flex;
    gap: 7px;
    padding-bottom: 8px;
    opacity: 0.66;
  }
  .pile > div {
    flex: none;
    width: 84px;
  }
  .learned .pile {
    opacity: 0.42;
  }

  .themes {
    display: grid;
    grid-template-columns: subgrid;
    padding-top: 34px;
    border-top: 1px solid var(--line);
  }
  .themes .small {
    max-width: 19rem;
    padding-top: 8px;
  }
  .themes button {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    column-gap: 20px;
    width: 100%;
    padding: 10px 0 11px;
    border-bottom: 1px solid color-mix(in oklab, var(--line) 65%, transparent);
    text-align: left;
  }
  .themes li:first-child button {
    padding-top: 2px;
  }
  .themes span {
    font: 400 var(--t-5) / 1.3 var(--serif);
    text-decoration: underline 1px transparent;
    text-underline-offset: 0.22em;
    transition: text-decoration-color var(--quick);
  }
  .themes button:hover span {
    text-decoration-color: var(--lamp);
  }
  .themes i {
    font-style: normal;
    font-size: var(--t-2);
    color: var(--ink-2);
  }

  @media (max-width: 900px) {
    .positions {
    position: relative;
      grid-template-columns: minmax(0, 1fr);
      padding-top: 30px;
    }
    .coming ol {
      margin-inline: -20px;
      padding-inline: 20px;
    }
    .themes {
      gap: 18px;
    }
  }

  @media (min-width: 760px) {
    .coming ol {
      flex-wrap: wrap; /* every day is in sight, the later ones go on in a second row */
      gap: 26px 0;
      overflow-x: visible;
      border-top: 0;
    }
    .coming li {
      flex: 1 0 auto;
      max-width: none;
      padding-right: 34px;
      border-top: 1px solid var(--line);
    }
  }
</style>
