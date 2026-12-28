<!--
  Home. You come in, and somebody is expecting you. She sits at the top left, her lines run across the whole page, and
  below her words is one thing to do now. Everything else is small. On the first visit there is nothing else at all.
-->
<script lang="ts">
  import { fade } from 'svelte/transition';
  import { ask, type Offer } from '../lib/api';
  import type { Desk } from '../lib/desk.svelte';
  import { light } from '../lib/light.svelte';
  import { prefs } from '../lib/prefs.svelte';
  import { go } from '../lib/router.svelte';
  import Maren from '../parts/Maren.svelte';
  import Rings from '../parts/Rings.svelte';
  import Words from '../parts/Words.svelte';
  import Answer from './parts/Answer.svelte';
  import Barograph from './parts/Barograph.svelte';
  import { door } from './parts/door.svelte';
  import Press from './parts/Press.svelte';
  import { busy, start } from './parts/start';
  import Trouble from './parts/Trouble.svelte';
  import Way from './parts/Way.svelte';
  import { cap, outcome, progress } from './parts/words';

  let { desk }: { desk: Desk } = $props();

  const today = ask('today');
  const status = ask('status');
  const data = $derived(today.data);
  const first = $derived(!!data && !data.lessons && !data.last && data.offers[0]?.kind === 'lesson');

  // A game may still be looked through when you come home: ask again whenever the room changes.
  $effect(() => {
    if (desk.room?.scene) void today.load();
  });

  /** Something is still going on at the desk. Then that is the one thing to offer. */
  const open = $derived.by(() => {
    if (!busy(desk)) return null;
    const { scene, game, lesson } = desk.room!;
    if (lesson) return { title: `${lesson.title} is not over yet.`, line: lesson.goal };
    if (scene === 'review' && game) return { title: `You were talking about your game with ${game.foe.name}.`, line: 'It is still on the board.' };
    if (game) return { title: `Your game with ${game.foe.name} is still on the board.`, line: game.result ? 'It is over; the board is as you left it.' : `Move ${Math.floor(game.moves.length / 2) + 1}.` };
    return { title: 'Your positions are still on the board.', line: 'You can go on where you stopped.' };
  });

  const main = $derived(data?.offers[0]);
  const rest = $derived(data?.offers.slice(open ? 0 : 1) ?? []);
  const begin = (o: Offer) => start(desk, o.act, o.args);

  // -- her words ---------------------------------------------------------------------------------------------------------------

  const now = $derived(open ? null : (door.lines.at(-1) ?? null));
  const said = $derived(now?.who === 'maren' ? door.lines.filter((l) => l.msg && l.msg === now.msg && l !== now) : []);
  /** What you said, when she is answering it. */
  const yours = $derived(now?.who === 'maren' ? door.lines[door.lines.indexOf(now) - said.length - 1] : undefined);
  const shown = $derived(now && now.id === desk.now?.id ? desk.shown : 1);
  /** Nothing from her, and nothing on its way: then the offer itself is the large sentence. */
  const headline = $derived(open?.title ?? (!now && !desk.thinking && main ? `${main.title}.` : ''));

  let portrait = $state<HTMLElement>();
  let words = $state<HTMLElement>();

  function voice() {
    prefs.voice = !prefs.voice;
    prefs.save();
    if (!prefs.voice) desk.player.hush();
    desk.sendPrefs({ voice: prefs.voice });
  }

  // -- the last game -----------------------------------------------------------------------------------------------------------

  const last = $derived(data?.last ?? null);
  const id = $derived(last?.id);
  const detail = $derived(id ? ask(`games/${id}`) : null);

  const time = new Date();
  const hour = time.getHours();
  const date = `${time.toLocaleDateString('en-GB', { weekday: 'long' })} ${hour < 5 ? 'night' : hour < 12 ? 'morning' : hour < 18 ? 'afternoon' : 'evening'}`;
</script>

<section class={['home', { first }]} aria-label="Home">
  <Rings
    around={portrait}
    voice={() => desk.player.level()}
    ear={() => desk.mic.level()}
    listening={desk.mic.state === 'listening'}
    thinking={desk.thinking || desk.mic.state === 'writing'}
    nods={desk.nods + desk.scribbles}
    light={light.now}
    keepClear={words}
  />

  <p class="date">{date}</p>
  <div class="maren"><Maren mood={open ? 'calm' : desk.mood} scribbles={desk.scribbles} voice={prefs.voice} onvoice={voice} bind:el={portrait} /></div>

  <div class="hers">
    <div class="words" bind:this={words}>
      {#if headline}
        <h1 in:fade={{ duration: 400 }}>{headline}</h1>
      {:else if now}
        {#if yours?.who === 'you'}<p class="yours">{yours.text}</p>{/if}
        {#each said as l (l.id)}<p aria-hidden="true">{l.text}</p>{/each}
        {#key now.id}<div class={now.who}><Words line={now} {shown} onpoint={() => {}} /></div>{/key}
        <p class="sr-only">{[...said, now].map((l) => l.text).join(' ')}</p>
      {/if}
    </div>
  </div>

  <div class="now">
    {#if today.failed}
      <Trouble onagain={() => today.load()} />
    {:else if open}
      <div class="offer" in:fade={{ duration: 240 }}>
        <p>{open.line}</p>
        <Press onclick={() => go('desk')}>Back to the board</Press>
      </div>
    {:else if main}
      <div class="offer" in:fade={{ duration: 240 }}>
        {#if !headline}<h2>{main.title}</h2>{/if}
        <p>{main.line}</p>
        <div class="row">
          <Press onclick={() => begin(main)}>{main.button}</Press>
          {#if first}<Way onclick={() => go('play')}>or just play a game</Way>{/if}
        </div>
      </div>
    {/if}

    {#if data}
      <div class="rest" in:fade={{ duration: 240, delay: 80 }}>
        {#if !first}
          {#each rest as o (o.kind)}
            <button class="other" onclick={() => begin(o)}>
              <b>{o.title}</b><span>{o.line}</span><i>{o.button}</i>
            </button>
          {/each}
        {/if}
        {#if !open}<Answer {desk} hint={first ? 'Or answer her' : 'Or tell her what you would like to do'} />{/if}
        {#if status.data && !status.data.llm.ready}
          <p class="small model">Maren speaks in prepared sentences until she has a language model. <a href="#/settings">Set one up</a></p>
        {/if}
      </div>
    {/if}
  </div>

  {#if data && !first && (data.takeaway || data.homework)}
    <aside in:fade={{ duration: 400, delay: 160 }}>
      {#if data.takeaway}
        <figure>
          <blockquote>{data.takeaway.text}</blockquote>
          <figcaption class="small">What you took home from {data.takeaway.source}</figcaption>
        </figure>
      {/if}
      {#if data.homework}
        <div class="homework">
          <p class="small">Homework</p>
          <p>{data.homework.text}</p>
          <p class="small done">
            {#if data.homework.kind === 'positions'}<span class="marks" aria-hidden="true">{#each { length: data.homework.target }, i}<i class={{ on: i < data.homework.done }}></i>{/each}</span>{/if}
            {progress(data.homework)}
          </p>
        </div>
      {/if}
    </aside>
  {/if}

  {#if last && !first}
    <div class="last" in:fade={{ duration: 400, delay: 160 }}>
      <div class="title">
        <h2>{cap(last.when)}, against {last.foe}</h2>
        <p class="small">{outcome(last)}</p>
        <Way onclick={() => start(desk, 'start_review', { game: last.id })}>Talk it through</Way>
      </div>
      <div class="chart"><Barograph curve={last.curve} moments={detail?.data?.moments ?? []} foe={last.foe} onopen={() => start(desk, 'start_review', { game: last.id })} /></div>
    </div>
  {/if}

  <p class="sr-only" aria-live="polite">{desk.aloud}</p>
</section>

<style>
  .home {
    --portrait: clamp(112px, 20vh, 220px);
    --text: clamp(1.75rem, 1.12rem + 2vw, 4rem);
    --edge: clamp(20px, 7vw, 150px);
    position: relative;
    display: grid;
    grid-template-columns: minmax(0, 1fr) clamp(220px, 21vw, 340px);
    grid-template-rows: auto auto 1fr auto;
    column-gap: clamp(32px, 5vw, 110px);
    min-height: 100dvh;
    padding: clamp(28px, 6.5vh, 90px) var(--edge) 0;
  }
  .home > :global(:not(.rings)) {
    position: relative;
  }
  .small {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .date {
    grid-area: 1 / 2;
    justify-self: end;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .maren {
    grid-area: 1 / 1;
    justify-self: start;
  }

  /* -- what she says: four lines have their place, a longer text grows upwards into the lines round her ----------------- */

  .hers {
    grid-area: 2 / 1 / auto / span 2;
    display: flex;
    align-items: flex-end;
    height: calc(4.5 * var(--text));
    max-width: calc(22 * var(--text));
    font: 400 var(--text) / 1.14 var(--serif);
    letter-spacing: -0.018em;
  }
  .words {
    width: 100%;
  }
  .words :global(p),
  h1 {
    font: inherit;
    text-wrap: balance;
  }
  .hers .yours {
    padding-bottom: 0.5em;
    font: 400 var(--t-5) / 1.35 var(--sans);
    letter-spacing: 0;
    color: var(--sky);
  }
  .you {
    color: var(--sky);
    font: 400 0.62em / 1.3 var(--sans);
    letter-spacing: -0.005em;
  }

  /* -- the one thing to do now ------------------------------------------------------------------------------------------ */

  .now {
    grid-area: 3 / 1;
    max-width: 38rem;
    padding-top: clamp(22px, 4vh, 44px);
  }
  .offer h2 {
    font-size: var(--t-4);
    font-weight: 600;
  }
  .offer p {
    max-width: 30rem;
    font-size: var(--t-4);
    color: var(--ink-2);
  }
  .offer :global(button) {
    margin-top: 16px;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    column-gap: 26px;
  }
  .rest {
    margin-top: clamp(18px, 3.4vh, 34px);
  }
  .other {
    display: flex;
    align-items: baseline;
    gap: 12px;
    width: 100%;
    padding: 13px 0 14px;
    border-bottom: 1px solid var(--line);
    text-align: left;
  }
  .other b {
    flex: none;
    font-weight: 600;
  }
  .other span {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    color: var(--ink-2);
  }
  .other i {
    flex: none;
    font-style: normal;
    font-weight: 550;
    text-decoration: underline 1px var(--lamp);
    text-underline-offset: 0.3em;
  }
  .other:hover b,
  .other:hover i {
    color: var(--lamp-text);
  }
  .model {
    padding-top: 12px;
  }
  .model a {
    color: var(--ink);
    text-decoration: underline 1px var(--lamp);
    text-underline-offset: 0.25em;
  }

  /* -- in the margin ------------------------------------------------------------------------------------------------------ */

  aside {
    grid-area: 3 / 2;
    align-self: end;
    display: grid;
    gap: 26px;
    padding-bottom: 6px;
  }
  blockquote {
    margin: 0;
    font: italic 400 1.4375rem / 1.28 var(--serif);
    letter-spacing: -0.005em;
    color: var(--sky);
    text-wrap: pretty;
  }
  figcaption {
    padding-top: 8px;
  }
  .homework {
    padding-top: 14px;
    border-top: 1px solid var(--line);
  }
  .homework p + p {
    padding-top: 3px;
  }
  .done {
    display: flex;
    align-items: center;
    gap: 9px;
  }
  .marks {
    display: flex;
    gap: 5px;
  }
  .marks i {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    box-shadow: inset 0 0 0 1.5px var(--sky);
  }
  .marks .on {
    background: var(--sky);
  }

  /* -- the last game, on paper that runs from the rail to the edge of the page --------------------------------------------- */

  .last {
    grid-area: 4 / 1 / auto / span 2;
    margin: clamp(26px, 5vh, 60px) calc(-1 * var(--edge)) 0;
    padding: 0 clamp(16px, 2.4vw, 48px) 34px var(--edge);
  }
  .title {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    column-gap: 16px;
    padding-bottom: 8px;
  }
  .last h2 {
    font: 400 var(--t-5) / 1.3 var(--serif);
  }
  .title :global(button) {
    margin-left: auto;
  }
  .chart {
    height: clamp(120px, 19vh, 220px);
  }

  /* -- the first visit: only her -------------------------------------------------------------------------------------------- */

  .first {
    --portrait: clamp(136px, 27vh, 300px);
    --text: clamp(1.95rem, 1.2rem + 2.6vw, 4.75rem);
    grid-template-rows: auto auto auto;
    align-content: center;
    padding-block: clamp(28px, 5vh, 70px);
  }
  .first .date {
    position: absolute;
    top: clamp(28px, 6.5vh, 90px);
    right: var(--edge);
  }
  .first .hers {
    height: calc(3.6 * var(--text));
  }
  .first .rest {
    max-width: 26rem;
    margin-top: clamp(20px, 4vh, 44px);
  }

  @media (max-width: 1000px) {
    .home {
      grid-template-columns: minmax(0, 1fr);
      grid-template-rows: auto;
    }
    .date {
      grid-area: 1 / 1;
    }
    .hers {
      grid-area: auto;
    }
    .now,
    .last {
      grid-area: auto;
    }
    aside {
      grid-area: auto;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      max-width: 44rem;
      padding-top: 40px;
    }
  }
  @media (max-width: 640px) {
    .home {
      --portrait: 112px;
      padding: 22px 20px calc(70px + env(safe-area-inset-bottom));
    }
    .hers {
      height: calc(7 * var(--text));
    }
    .first {
      --portrait: 148px;
    }
    .first .hers {
      height: calc(5.8 * var(--text));
    }
    .first .date {
      top: 22px;
    }
    .other {
      flex-wrap: wrap;
      column-gap: 10px;
      row-gap: 1px;
    }
    .other span {
      order: 3;
      flex-basis: 100%;
      white-space: normal;
    }
    .other b {
      flex: 1;
    }
    .last {
      padding-right: 20px;
    }
    .chart {
      height: 150px;
    }
  }
</style>
