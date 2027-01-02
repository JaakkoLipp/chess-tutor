<!--
  Lesson: an invitation, set like the first page of a chapter. The number is a hill with its contour lines. Below it
  the lessons that were, each with the sentence you took home.
-->
<script lang="ts">
  import { fade } from 'svelte/transition';
  import { ask } from '../lib/api';
  import type { Desk } from '../lib/desk.svelte';
  import { go } from '../lib/router.svelte';
  import { tidy } from '../lib/typeset';
  import Homework from './parts/Homework.svelte';
  import Press from './parts/Press.svelte';
  import { busy, leaves, start } from './parts/start';
  import Summit from './parts/Summit.svelte';
  import Trouble from './parts/Trouble.svelte';
  import Way from './parts/Way.svelte';
  import { cap, number } from './parts/words';

  let { desk }: { desk: Desk } = $props();

  const lessons = ask('lessons');
  const data = $derived(lessons.data);
  const goal = $derived(data?.goal);
  const task = $derived(data?.homework);
  const open = $derived(busy(desk) && !!desk.room?.lesson);

  const FIRST = [
    ['Hello', 'What brings you here, in a sentence or two.'],
    ['Eight positions', 'Easy ones first. In two of them there is nothing to find.'],
    ['A short game', 'Ten moves each, against somebody from the club.'],
    ['What I saw', 'Your level, two things to work on, and a plan.'],
  ];

  const tried = (steps: { right: boolean }[]) => `${cap(number(steps.filter((s) => s.right).length))} of ${number(steps.length)} at the first try`;
</script>

<section class="lesson" aria-label="Lesson">
  {#if lessons.failed}
    <Trouble onagain={() => lessons.load()} />
  {:else if data}
    <div class="today" in:fade={{ duration: 300 }}>
      <div class="number"><Summit n={data.number} /></div>
      <div class="text">
        <p class="label">Lesson {number(data.number)}{#if goal}, about ten minutes{:else}, about fifteen minutes{/if}</p>
        {#if goal}
          <h1>Today is about {goal.what}.</h1>
          <p class="why">{goal.why}{#if goal.again}{' '}It is the same subject as last time, on purpose.{/if}</p>
        {:else}
          <h1>The first lesson is for getting to know each other.</h1>
          <ol class="first">
            {#each FIRST as [what, about], i (what)}<li><i class="tabular">{i + 1}</i><b>{what === 'What I saw' ? 'What Maren saw' : what}</b><span>{about}</span></li>{/each}
          </ol>
        {/if}
        {#if open}<Press onclick={() => go('desk')}>Back to the lesson</Press>
        {:else}<Press onclick={() => start(desk, 'start_lesson')}>Start the lesson</Press>{/if}
        {#if !open && leaves(desk)}<p class="small kept">{leaves(desk)}</p>{/if}
        {#if task}
          <div class="homework">
            <Homework {task} />
            {#if task.done < task.target}
              {#if task.kind === 'positions'}<Way onclick={() => start(desk, 'start_cards')}>Do it now</Way>
              {:else if task.foe}<Way onclick={() => start(desk, 'start_game', { opponent: task.foe })}>Play it now</Way>{/if}
            {/if}
          </div>
        {/if}
      </div>
    </div>

    {#if data.past.length}
      <div class="past" in:fade={{ duration: 300, delay: 80 }}>
        <h2>What came before</h2>
        <ol>
          {#each data.past as l (l.number)}
            <li>
              <p class="when">{cap(l.when)}</p>
              <div>
                <p class="label">Lesson {number(l.number)}{#if l.goal}: {l.goal}{/if}</p>
                {#if l.takeaway}<p class={['takeaway', { yours: l.own_words }]}>{tidy(l.takeaway)}</p>{/if}
                <p class="small how">
                  {#if l.steps.length}
                    <span class="marks" aria-hidden="true">{#each l.steps as s, i (i)}<i class={{ on: s.right }}></i>{/each}</span>
                    <span>{tried(l.steps)}{l.homework?.checked ? `. Homework: ${l.homework.done >= l.homework.target ? 'done' : l.homework.done ? `${number(l.homework.done)} of ${number(l.homework.target)}` : 'not done'}` : ''}.</span>
                  {/if}
                </p>
              </div>
            </li>
          {/each}
        </ol>
      </div>
    {/if}
  {/if}
</section>

<style>
  .lesson {
    position: relative;
    max-width: 1500px;
    min-height: 100dvh;
    margin-inline: auto;
    padding: 0 clamp(20px, 6vw, 130px) 100px;
    overflow-x: clip; /* the outer lines of the number may leave the page */
  }
  .small {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .today {
    position: relative;
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 0.82fr);
    align-items: center;
    min-height: min(100dvh, 940px);
  }
  .number {
    --contour: color-mix(in oklab, var(--ink-2) 62%, var(--air));
    grid-area: 1 / 2;
    width: 128%;
    margin-left: -6%;
    pointer-events: none;
  }
  .text {
    position: relative;
    grid-area: 1 / 1;
    padding-block: 40px;
  }
  .label {
    font-weight: 550;
  }
  h1 {
    margin: 14px 0 20px -0.03em;
    font: 400 clamp(2.3rem, 1.3rem + 2.9vw, 4.75rem) / 1.05 var(--serif);
    letter-spacing: -0.027em;
    text-wrap: balance;
  }
  .why {
    max-width: 30rem;
    margin-bottom: 28px;
    font-size: var(--t-4);
    color: var(--ink-2);
  }
  .first {
    margin: 8px 0 30px;
    max-width: 34rem;
  }
  .first li {
    display: grid;
    grid-template-columns: 26px 1fr;
    padding: 9px 0;
    border-bottom: 1px solid color-mix(in oklab, var(--line) 70%, transparent);
  }
  .first i {
    font: 400 1.0625rem / 1.35 var(--serif);
    color: var(--ink-2);
  }
  .first b {
    font-weight: 600;
  }
  .first span {
    grid-column: 2;
    color: var(--ink-2);
  }
  .kept {
    padding-top: 10px;
  }
  .homework {
    max-width: 25rem;
    margin-top: clamp(28px, 6vh, 60px);
    padding-top: 14px;
    border-top: 1px solid var(--line);
  }

  /* -- the lessons that were, on a line ----------------------------------------------------------------------------------- */

  .past {
    padding-top: 34px;
    border-top: 1px solid var(--line);
  }
  h2 {
    font: 400 var(--t-6) / 1.2 var(--serif);
    letter-spacing: -0.01em;
  }
  .past ol {
    margin-top: 26px;
  }
  .past li {
    display: grid;
    grid-template-columns: minmax(110px, 200px) minmax(0, 1fr);
  }
  .when {
    font-size: var(--t-2);
    line-height: 1.6;
    color: var(--ink-2);
  }
  .past li > div {
    position: relative;
    padding: 0 0 38px clamp(24px, 3vw, 44px);
    border-left: 1px solid var(--line);
  }
  .past li:last-child > div {
    border-color: transparent;
  }
  .past li > div::before {
    content: '';
    position: absolute;
    top: 6px;
    left: -5.5px;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    border: 1.5px solid var(--ink-2);
    background: var(--air);
  }
  .takeaway {
    max-width: 36rem;
    margin: 7px 0 9px;
    font: 400 1.5rem / 1.3 var(--serif);
    text-wrap: pretty;
  }
  .yours {
    font-style: italic;
    color: var(--sky);
  }
  .how {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .marks {
    display: flex;
    gap: 5px;
  }
  .marks i {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    box-shadow: inset 0 0 0 1.5px var(--ink-2);
  }
  .marks .on {
    background: var(--ink-2);
  }

  @media (max-width: 900px) {
    .today {
      grid-template-columns: minmax(0, 1fr);
      align-content: start;
      min-height: 0;
      padding-bottom: 40px;
    }
    .number {
      grid-area: auto;
      width: min(92vw, 440px);
      margin: -26px 0 -84px auto;
      translate: 12% 0;
    }
    .text {
      grid-area: auto;
      padding-top: 0;
    }
    .past li {
      grid-template-columns: minmax(0, 1fr);
    }
    .when {
      padding-left: 24px;
      border-left: 1px solid var(--line);
    }
    .past li > div::before {
      top: -16px;
    }
  }
</style>
