<!--
  Notebook: two ruled pages with everything Maren has written down about you. Your words are in your ink, her counting is in hers.
  A note can be crossed out; it stays legible for a few seconds, and then it is gone.
-->
<script lang="ts">
  import { fade, slide } from 'svelte/transition';
  import { ask, call, type Note } from '../lib/api';
  import type { Desk } from '../lib/desk.svelte';
  import { tidy } from '../lib/typeset';
  import { start } from './parts/start';
  import Tally from './parts/Tally.svelte';
  import Trouble from './parts/Trouble.svelte';
  import Way from './parts/Way.svelte';
  import { cap, number, within } from './parts/words';

  let { desk }: { desk: Desk } = $props();

  const book = ask('notebook');
  const data = $derived(book.data);
  const notes = (kind: Note['kind']) => (data?.notes ?? []).filter((n) => n.kind === kind);
  const told = $derived((data?.mistakes ?? []).filter((m) => m.words));
  const empty = $derived(!!data && !data.notes.length && !data.errors.length && !told.length);

  const PAGES: { kind: Note['kind']; title: string }[] = [
    { kind: 'goal', title: 'What you want' },
    { kind: 'about', title: 'What you told her about yourself' },
    { kind: 'takeaway', title: 'What you took home' },
  ];

  // -- how it goes wrong, in plain words ----------------------------------------------------------------------------------------

  const FAMILIES: Record<string, string> = {
    missed_threat: 'Not asking what the other side wants',
    wrong_calculation: 'Losing the thread of a line',
    bad_plan: 'Moving without a plan',
    rushed_move: 'Moving too soon',
  };
  const ERRORS: Record<string, string> = {
    saw_only_own_attack: 'You were busy with your own idea.',
    ignored_last_move: 'You did not ask what their last move had changed.',
    moved_the_guard: 'You moved a piece that was guarding something.',
    missed_far_piece: 'The piece that hit you stood far away.',
    answered_wrong_threat: 'You defended, but against the wrong thing.',
    stopped_early: 'You stopped one move too early.',
    assumed_reply: 'You counted on one reply and got another.',
    miscounted_exchange: 'The count of who takes what was off.',
    lost_track_of_board: 'You lost track of where the pieces stood.',
    missed_in_between: 'There was something better in between.',
    one_move_threat: 'You made a threat, and nothing else.',
    attacked_alone: 'You attacked with too few pieces.',
    traded_without_reason: 'You traded without a reason.',
    no_aim: 'The move had no real job to do.',
    weakened_own_king: 'The move opened up your own king.',
    automatic_recapture: 'You took back without looking for anything else.',
    grabbed_material: 'You took something because it was free.',
    first_idea_only: 'You played the first move that came up.',
    relaxed_when_winning: 'You were ahead and stopped looking so closely.',
    rushed_after_setback: 'Your head was still on the move before.',
  };
  const families = $derived(
    Object.keys(FAMILIES)
      .map((id) => {
        const finer = (data?.errors ?? []).filter((e) => e.family === id);
        return { id, n: finer.reduce((sum, e) => sum + e.n, 0), finer: finer.filter((e) => e.error && ERRORS[e.error]) };
      })
      .filter((f) => f.n)
      .sort((a, b) => b.n - a.n),
  );

  // -- crossing out -------------------------------------------------------------------------------------------------------------

  const GRACE = 5000; // ms in which something crossed out can still be taken back
  type Line = `notebook/${number}` | `moments/${number}`; // where the server deletes it
  let crossed = $state<Partial<Record<Line, ReturnType<typeof setTimeout>>>>({});
  let trouble = $state('');

  async function forget(line: Line) {
    try {
      await call('DELETE', line);
      const [where, id] = line.split('/');
      const others = <T extends { id: number }>(all: T[]) => all.filter((x) => x.id !== Number(id));
      if (book.data) book.put(where === 'moments' ? { ...book.data, mistakes: others(book.data.mistakes) } : { ...book.data, notes: others(book.data.notes) });
    } catch {
      trouble = 'That could not be deleted. Is Luft still running?';
    }
    delete crossed[line];
  }
  function cross(line: Line) {
    trouble = '';
    if (line in crossed) {
      clearTimeout(crossed[line]);
      delete crossed[line];
    } else crossed[line] = setTimeout(() => forget(line), GRACE);
  }
  // Leaving the page does not change your mind.
  $effect(() => () => {
    for (const [line, timer] of Object.entries(crossed)) {
      clearTimeout(timer);
      void forget(line as Line);
    }
  });

  let all = $state(false);
</script>

{#snippet eraser(line: Line, text: string)}
  <button class="eraser" onclick={() => cross(line)} aria-label="{line in crossed ? 'Keep' : 'Cross out'}: {text}">{line in crossed ? 'Keep it' : 'Cross out'}</button>
{/snippet}

<section class="notebook" aria-label="Notebook">
  <header>
    <h1>Notebook</h1>
    {#if trouble}<p class="trouble" role="alert">{trouble}</p>{/if}
    <p>Everything Maren has written down about you is on these pages. What you cross out is deleted for good.</p>
  </header>

  {#if book.failed}
    <Trouble onagain={() => book.load()} />
  {:else}
    <div class={['book', { empty }]}>
      <div class="page">
        {#if empty}
          <p class="nothing">Nothing yet. She writes something down when you tell her what you want, when a lesson ends, and when a moment in a game is worth keeping.</p>
        {:else if data}
          {#each PAGES as p (p.kind)}
            {#if notes(p.kind).length}
              <h2>{p.title}</h2>
              <ul>
                {#each notes(p.kind) as n (n.id)}
                  <li class={{ crossed: `notebook/${n.id}` in crossed }} out:slide={{ duration: 240 }}>
                    <span class="when">{cap(n.when)}</span>
                    <p class="yours"><span>{tidy(n.text)}</span></p>
                    {@render eraser(`notebook/${n.id}`, n.text)}
                  </li>
                {/each}
              </ul>
            {/if}
          {/each}
        {/if}
      </div>

      <div class="page">
        {#if families.length}
          <h2>Where it goes wrong</h2>
          <ul class="counted">
            {#each families as f (f.id)}
              <li>
                <p class="family">{FAMILIES[f.id]}<Tally n={f.n} label={f.n === 1 ? 'once' : `${number(f.n)} times`} /></p>
                {#each f.finer as e (e.error)}<p class="finer">{ERRORS[e.error!]}{#if e.n > 1}<span class="times">{e.n === 2 ? 'Twice' : `${cap(number(e.n))} times`}</span>{/if}</p>{/each}
              </li>
            {/each}
          </ul>
        {/if}
        {#if told.length}
          <h2>Moments, in your words</h2>
          <ul class="told">
            {#each all ? told : told.slice(0, 6) as m (m.id)}
              <li class={{ crossed: `moments/${m.id}` in crossed }} in:fade={{ duration: 200 }} out:slide={{ duration: 240 }}>
                <p class="family">{cap(m.when)}{#if m.foe}, against {within(m.foe)}{/if}, {m.what}.</p>
                <p class="yours"><span>{tidy(m.words)}</span></p>
                <p class="ways">
                  {#if m.game}<Way label="Talk about the game against {within(m.foe)}, {m.when}" onclick={() => start(desk, 'start_review', { game: m.game })}>Open the game</Way>{/if}
                  {@render eraser(`moments/${m.id}`, m.words)}
                </p>
              </li>
            {/each}
          </ul>
          {#if !all && told.length > 6}<Way onclick={() => (all = true)}>All {number(told.length)} moments</Way>{/if}
        {/if}
      </div>
    </div>
  {/if}
</section>

<style>
  .notebook {
    position: relative;
    --row: 32px;
    max-width: 1420px;
    margin-inline: auto;
    padding: clamp(28px, 6vh, 72px) clamp(12px, 4.5vw, 90px) 96px;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px 28px;
    padding: 0 8px 22px;
  }
  h1 {
    font: 400 clamp(2.1rem, 1.6rem + 1.4vw, 3rem) / 1.1 var(--serif);
    letter-spacing: -0.02em;
  }
  header p {
    color: var(--ink-2);
  }

  /* Every line of text sits on a ruled line, so all heights here are whole rows. */
  .book {
    display: grid;
    grid-template-columns: 1fr 1fr;
    min-height: calc(var(--row) * 19);
    border-radius: 4px;
    background: var(--sheet);
    box-shadow:
      0 1px 2px rgb(var(--shadow) / 0.14),
      0 26px 50px -34px rgb(var(--shadow) / 0.5);
  }
  .page {
    padding: var(--row) clamp(20px, 2.6vw, 44px) calc(var(--row) * 2);
    background: repeating-linear-gradient(transparent 0 calc(var(--row) - 1px), color-mix(in oklab, var(--line) 50%, transparent) calc(var(--row) - 1px) var(--row));
    line-height: var(--row);
  }
  /* The fold in the middle. */
  .page:first-child {
    border-right: 1px solid var(--line);
    background-image:
      linear-gradient(90deg, transparent calc(100% - 46px), rgb(var(--shadow) / 0.07)),
      repeating-linear-gradient(transparent 0 calc(var(--row) - 1px), color-mix(in oklab, var(--line) 50%, transparent) calc(var(--row) - 1px) var(--row));
  }
  h2 {
    height: calc(2 * var(--row));
    padding-top: var(--row);
    font-size: var(--t-2);
    font-weight: 600;
    color: var(--ink-2);
  }
  .page > h2:first-child {
    height: var(--row);
    padding-top: 0;
  }
  .yours {
    font: italic 400 1.25rem / var(--row) var(--serif);
    color: var(--sky);
  }
  .page:first-child li {
    position: relative;
    display: grid;
    grid-template-columns: 6.5rem minmax(0, 1fr) 4.75rem;
    column-gap: 10px;
  }
  .when {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .eraser {
    justify-self: end;
    align-self: start;
    height: var(--row);
    font-size: var(--t-2);
    line-height: var(--row);
    color: var(--ink-2);
    opacity: 0;
    transition: opacity var(--quick), color var(--quick);
  }
  li:hover .eraser,
  .eraser:focus-visible,
  .crossed .eraser {
    opacity: 1;
  }
  .eraser:hover {
    color: var(--ink);
    text-decoration: underline 1px;
    text-underline-offset: 0.25em;
  }
  .yours span {
    background: linear-gradient(var(--ink-2), var(--ink-2)) 0 58% / 0 1.5px no-repeat;
    transition: background-size 420ms var(--ease-both), color var(--calm);
  }
  .crossed .yours span {
    background-size: 100% 1.5px;
    color: var(--ink-2);
  }
  .trouble {
    color: var(--danger-text);
  }

  .family {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    column-gap: 16px;
    font: 400 1.1875rem / var(--row) var(--serif);
  }
  .finer {
    padding-left: 18px;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .told li {
    padding-bottom: var(--row);
  }
  .told .yours {
    padding-left: 18px;
  }
  .times {
    margin-left: 0.8em;
  }
  .ways {
    display: flex;
    column-gap: 26px;
    padding-left: 18px;
  }
  .ways :global(button) {
    min-height: var(--row);
    height: var(--row);
    font-size: var(--t-2);
  }
  .nothing {
    max-width: 30rem;
    font: 400 1.25rem / var(--row) var(--serif);
    color: var(--ink-2);
  }

  @media (hover: none) {
    .eraser {
      opacity: 1;
    }
  }
  @media (max-width: 1000px) {
    .book {
      grid-template-columns: minmax(0, 1fr);
    }
    .page:first-child {
      border-right: 0;
      padding-bottom: var(--row);
      background-image: repeating-linear-gradient(transparent 0 calc(var(--row) - 1px), color-mix(in oklab, var(--line) 50%, transparent) calc(var(--row) - 1px) var(--row));
    }
    .page + .page {
      padding-top: 0;
    }
  }
  @media (max-width: 640px) {
    .page:first-child li {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    .page:first-child .yours {
      grid-area: 2 / 1 / auto / span 2;
    }
  }
</style>
