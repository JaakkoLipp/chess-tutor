<!--
  Play: the club. One person large, as if they had just pulled up a chair. The others stand along a path that rises with
  their strength, and you stand on it too. Below: the visitors, and the games so far.
-->
<script lang="ts">
  import { fade } from 'svelte/transition';
  import { pieceVar, usePieces } from '../board/pieceset';
  import { ask, type ClubPerson, type Skill } from '../lib/api';
  import type { Desk } from '../lib/desk.svelte';
  import Face from '../parts/Face.svelte';
  import { smooth, type Point } from './parts/line';
  import Press from './parts/Press.svelte';
  import Spark from './parts/Spark.svelte';
  import { leaves, start } from './parts/start';
  import Trouble from './parts/Trouble.svelte';
  import Way from './parts/Way.svelte';
  import { cap, count, number, outcome, score } from './parts/words';

  let { desk }: { desk: Desk } = $props();
  usePieces();

  const people = ask('people');
  const map = ask('map');
  const games = ask('games');

  const level = $derived(people.data?.level ?? 0);
  const regulars = $derived(people.data?.regulars ?? []);
  const visitors = $derived(people.data?.visitors ?? []);
  const nearest = $derived([...regulars].sort((a, b) => Math.abs(a.rating - level) - Math.abs(b.rating - level))[0]);

  let chosen = $state(new URLSearchParams(location.hash.split('?')[1]).get('who') ?? '');
  const person = $derived([...regulars, ...visitors].find((p) => p.id === chosen) ?? nearest);

  /** A visitor comes to town while the thing they are good at is a weak spot of yours: your goal, or known and low. */
  const skills = $derived(map.data?.skills ?? []);
  const subject = (p: ClubPerson) => skills.find((s) => s.name === p.attacks);
  const isWeak = (s?: Skill) => !!s && (s.now || (s.sure > 0.3 && s.rating < level - 40));
  const town = $derived(
    visitors
      .filter((v) => isWeak(subject(v)))
      .sort((a, b) => Number(subject(b)!.now) - Number(subject(a)!.now) || subject(a)!.rating - subject(b)!.rating)
      .slice(0, 3),
  );
  const away = $derived(visitors.filter((v) => !town.includes(v)));

  function why(p: ClubPerson): string {
    const s = subject(p);
    if (!s) return '';
    const cost = s.games ? `it cost you something in ${count(s.games, 'game')}` : 'it is one of the low hills on your map';
    return s.now ? `That is your goal at the moment${s.games ? `, and ${cost}` : ''}.` : `${cap(cost)}.`;
  }

  const standing = $derived(!person ? '' : person.visitor ? (town.includes(person) ? 'In town' : 'By invitation') : person === nearest ? 'Closest to your level' : person.rating > level ? 'Stronger than you' : 'Not as strong as you');

  type Side = 'white' | 'black' | 'either';
  let side = $state<Side>('either');
  const sides: { value: Side; label: string; kings: ('white' | 'black')[] }[] = [
    { value: 'white', label: 'White', kings: ['white'] },
    { value: 'black', label: 'Black', kings: ['black'] },
    { value: 'either', label: 'Either', kings: ['white', 'black'] },
  ];

  const play = () => person && start(desk, 'start_game', { opponent: person.id, ...(side === 'either' ? {} : { color: side }) });

  // -- the path --------------------------------------------------------------------------------------------------------------

  const path = $derived.by(() => {
    if (!regulars.length) return null;
    const [low, high] = [regulars[0].rating, regulars.at(-1)!.rating];
    const y = (r: number) => 88 - ((Math.max(low - 60, Math.min(high + 60, r)) - low) / (high - low)) * 76;
    const at = regulars.map((_, i): number => ((i + 0.5) / regulars.length) * 100);
    const above = regulars.findIndex((p) => p.rating > level);
    const mine = above < 0 ? 99 : above === 0 ? 1.5 : (at[above - 1] + at[above]) / 2;
    const you: Point = [mine, y(level)];
    const stops = regulars.map((p, i): Point => [at[i], y(p.rating)]);
    const line = smooth([[-2, y(low) + 5] as Point, ...stops, you, [102, y(high) - 7] as Point].sort((p, q) => p[0] - q[0]));
    return { stops, you, line };
  });

  let row = $state<HTMLElement>();
  let top: HTMLElement;
  $effect(() => {
    // On a phone the path is wider than the page: begin where the chosen one stands.
    const el = row?.querySelector<HTMLElement>('[aria-pressed=true]');
    if (row && el) row.scrollTo({ left: el.offsetLeft - row.clientWidth / 2, behavior: 'instant' });
  });

  function walk(e: KeyboardEvent) {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    const buttons = [...(row?.querySelectorAll<HTMLElement>('button') ?? [])];
    const next = by && buttons[buttons.indexOf(document.activeElement as HTMLElement) + by];
    if (!next) return;
    e.preventDefault();
    next.focus();
    next.click();
  }

  function meet(id: string) {
    chosen = id;
    top.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  let all = $state(false);
  const list = $derived(all ? (games.data ?? []) : (games.data ?? []).slice(0, 10));
</script>

<section class="play" aria-label="Play" bind:this={top}>
  {#if people.failed}
    <Trouble onagain={() => people.load()} />
  {/if}

  <div class="stage">
    {#if person}
      {#key person.id}
        <div class="print"><Face id={person.id} name={person.name} /></div>
        <div class="who" in:fade={{ duration: 300 }}>
          <p class="small">{standing}</p>
          <h1>{person.name}</h1>
          <p class="job">{cap(person.job)}, <span class="tabular">{person.rating}</span></p>
          <p class="line">{person.line}</p>
          <p class="score">{score(person)}{#if person.visitor && subject(person)}{' '}Knows all about {subject(person)!.what}. You start from a level position where that matters.{/if}</p>
          <fieldset>
            <legend class="sr-only">Your colour</legend>
            {#each sides as s (s.value)}
              <label class={{ on: side === s.value }}>
                <input type="radio" name="side" value={s.value} bind:group={side} />
                <span class="kings">{#each s.kings as k (k)}<i class={k} style:background-image={pieceVar(k, 'king')}></i>{/each}</span>{s.label}
              </label>
            {/each}
          </fieldset>
          <Press onclick={play}>Play {person.name.replace(/^The /, 'the ')}</Press>
          {#if leaves(desk)}<p class="small kept">{leaves(desk)}</p>{/if}
        </div>
      {/key}
    {/if}
  </div>

  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <div class="path" role="group" aria-label="The regulars, from weakest to strongest" bind:this={row} onkeydown={walk}>
    {#if path}
      <div class="slope" in:fade={{ duration: 300 }}>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          {#each [0, 1, 2] as i (i)}<path d={path.line} style:translate="0 {i * 9}px" style:opacity={1 - i * 0.33} />{/each}
        </svg>
        <span class="you" style:left="{path.you[0]}%" style:top="{path.you[1]}%"><i></i>You</span>
        {#each regulars as p, i (p.id)}
          <button style:left="{path.stops[i][0]}%" style:top="{path.stops[i][1]}%" aria-pressed={p === person} aria-label="{p.name}, {p.rating}, {p.job}" onclick={() => (chosen = p.id)}>
            <span class="face"><Face id={p.id} name={p.name} /></span>
            <b>{p.name}</b><span class="tabular">{p.rating}</span>
          </button>
        {/each}
      </div>
    {/if}
  </div>

  {#if visitors.length && map.data}
    <div class="visitors" in:fade={{ duration: 300 }}>
      <div class="about">
        <h2>Visitors</h2>
        <p class="small">Each of them knows one thing better than anybody. They come to town when that thing is a weak spot of yours.</p>
      </div>
      <div>
        {#if town.length}
          <ul class="town">
            {#each town as v (v.id)}
              <li>
                <span class="face"><Face id={v.id} name={v.name} /></span>
                <div>
                  <h3>{v.name}</h3>
                  <p>Knows all about {subject(v)!.what}.</p>
                  <p class="small">{why(v)}</p>
                  <Way onclick={() => meet(v.id)}>Meet {v.name.replace(/^The /, 'the ')}</Way>
                </div>
              </li>
            {/each}
          </ul>
        {:else}
          <p class="none">Nobody is in town: nothing on your map is low enough yet, or not enough has been seen.</p>
        {/if}
        <p class="small rest">You can invite the others.</p>
        <ul class="away">
          {#each away as v (v.id)}
            <li><button onclick={() => meet(v.id)}><span class="face"><Face id={v.id} name={v.name} /></span><b>{v.name}</b><span>{v.attacks}</span></button></li>
          {/each}
        </ul>
      </div>
    </div>
  {/if}

  <div class="games">
    <h2>Games so far</h2>
    {#if games.data?.length}
      <ol in:fade={{ duration: 300 }}>
        {#each list as g (g.id)}
          <li>
            <span class="when">{cap(g.when)}</span>
            <span class="foe"><span class="face"><Face id={g.foe_id} name={g.foe} /></span>{g.foe}</span>
            <span class="how">{outcome(g)}</span>
            <span class="curve">{#if g.curve.length > 3}<Spark values={g.curve} from={0} to={100} even={50} />{/if}</span>
            <span class="open">{g.open ? `${cap(count(g.open, 'moment'))} to talk about` : g.moments ? 'All talked about' : ''}</span>
            {#if g.result}<Way label="Talk through the game against {g.foe}, {g.when}" onclick={() => start(desk, 'start_review', { game: g.id })}>{g.open ? 'Talk it through' : 'Look at it again'}</Way>
            {:else}<Way label="Go on with {g.foe}" onclick={() => start(desk, 'continue_game', { game: g.id })}>Go on</Way>{/if}
          </li>
        {/each}
      </ol>
      {#if games.data.length > list.length}<Way onclick={() => (all = true)}>All {number(games.data.length)} games</Way>{/if}
    {:else if games.data}
      <p class="none">None yet. The first one will leave its line here.</p>
    {/if}
  </div>
</section>

<style>
  .play {
    position: relative;
    --edge: clamp(20px, 6vw, 130px);
    max-width: 1560px;
    margin-inline: auto;
    padding: clamp(24px, 5vh, 64px) var(--edge) 90px;
  }
  .small {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  h2 {
    font: 400 var(--t-6) / 1.2 var(--serif);
    letter-spacing: -0.01em;
  }
  .none {
    color: var(--ink-2);
  }
  .face {
    display: block;
    overflow: hidden;
    border-radius: 50%;
  }

  /* -- the one you are looking at ---------------------------------------------------------------------------------------- */

  .stage {
    display: grid;
    grid-template-columns: minmax(0, 0.86fr) minmax(0, 1fr);
    gap: clamp(28px, 5vw, 96px);
    align-items: center;
    min-height: clamp(400px, 56vh, 620px);
  }
  .print {
    justify-self: end;
    width: min(100%, clamp(400px, 56vh, 620px));
    aspect-ratio: 1;
    border-radius: 3px;
    overflow: hidden;
  }
  /* By day the ink stands on the page itself; by lamplight it needs its paper. */
  :global([data-light='morning']) .print :global(.face) {
    background: none;
  }
  :global([data-light='morning']) .print :global(img) {
    mix-blend-mode: multiply;
    filter: brightness(1.14);
    /* They come out of the fog: no edge where the drawing ends. (On the picture itself; on a parent it would undo the blending.) */
    mask:
      linear-gradient(#000 74%, transparent 98%),
      linear-gradient(90deg, transparent, #000 9% 86%, transparent 99%);
    mask-composite: intersect;
  }
  :global([data-light='evening']) .print {
    border-radius: 50%;
  }
  .who {
    max-width: 30rem;
  }
  h1 {
    font: 400 clamp(2.9rem, 1.6rem + 3.6vw, 5.75rem) / 1 var(--serif);
    letter-spacing: -0.03em;
    margin: 4px 0 10px -0.04em;
  }
  .job {
    font-size: var(--t-4);
    color: var(--ink-2);
  }
  .line {
    margin: 18px 0 14px;
    font: 400 clamp(1.3rem, 1rem + 0.75vw, 1.8rem) / 1.3 var(--serif);
    text-wrap: pretty;
  }
  fieldset {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 22px 0 18px;
    padding: 0;
    border: 0;
  }
  label {
    display: flex;
    align-items: center;
    gap: 5px;
    height: 48px;
    padding: 0 16px 0 8px;
    border-radius: 9px;
    box-shadow: inset 0 0 0 1px var(--line);
    color: var(--ink-2);
    cursor: pointer;
    transition: box-shadow var(--quick), color var(--quick);
  }
  label:hover {
    color: var(--ink);
  }
  label.on {
    box-shadow: inset 0 0 0 2px var(--sky);
    color: var(--ink);
    font-weight: 550;
  }
  label:has(:focus-visible) {
    outline: 2px solid var(--sky);
    outline-offset: 3px;
  }
  input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }
  .kings {
    display: flex;
    margin-right: 4px;
    border-radius: 4px;
    overflow: hidden;
  }
  .kings i {
    width: 32px;
    height: 32px;
    background: var(--square-dark) center / 94% no-repeat;
  }
  .kings .black {
    background-color: var(--square-light);
  }
  .kept {
    padding-top: 10px;
  }

  /* -- the path ------------------------------------------------------------------------------------------------------------- */

  .path {
    margin: clamp(10px, 3vh, 34px) calc(-1 * var(--edge)) 0;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .slope {
    --face: clamp(60px, 5.6vw, 92px);
    position: relative;
    min-width: 860px;
    height: calc(var(--face) + 130px);
    margin: calc(var(--face) / 2) 0 92px;
  }
  .slope svg {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    overflow: visible;
  }
  .slope path {
    fill: none;
    stroke: var(--line);
    stroke-width: 1.25;
    vector-effect: non-scaling-stroke;
  }
  .slope button {
    position: absolute;
    display: grid;
    justify-items: center;
    width: 84px;
    translate: -50% calc(var(--face) / -2);
    line-height: 1.3;
  }
  .slope .face {
    width: var(--face);
    height: var(--face);
    margin-bottom: 8px;
    box-shadow: 0 0 0 4px var(--air);
    transition: box-shadow var(--calm);
  }
  .slope button:hover .face {
    box-shadow: 0 0 0 4px var(--air), 0 0 0 5.500px var(--ink-2);
  }
  .slope [aria-pressed='true'] .face {
    box-shadow: 0 0 0 4px var(--air), 0 0 0 6.500px var(--sky);
  }
  .slope button:focus-visible {
    border-radius: 12px;
  }
  .slope b {
    font-weight: 550;
  }
  .slope .tabular {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .you {
    position: absolute;
    display: grid;
    justify-items: center;
    width: 40px;
    margin: -6px 0 0 -20px;
    font-size: var(--t-2);
    font-weight: 600;
    color: var(--sky);
  }
  .you i {
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: var(--sky);
    box-shadow: 0 0 0 4px var(--air);
  }

  /* -- visitors ------------------------------------------------------------------------------------------------------------- */

  .visitors {
    display: grid;
    grid-template-columns: minmax(180px, 250px) minmax(0, 1fr);
    gap: clamp(24px, 4vw, 72px);
    padding-top: 34px;
    border-top: 1px solid var(--line);
  }
  .about .small {
    padding-top: 8px;
  }
  .town {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr));
    gap: 28px 24px;
  }
  .town li {
    display: grid;
    grid-template-columns: 80px minmax(0, 1fr);
    gap: 14px;
  }
  .town .face {
    width: 80px;
    height: 80px;
  }
  h3 {
    font: 400 var(--t-5) / 1.2 var(--serif);
    padding-bottom: 3px;
  }
  .rest {
    padding: 30px 0 10px;
  }
  .away {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
    column-gap: 34px;
  }
  .away button {
    display: grid;
    grid-template-columns: 40px 1fr;
    column-gap: 12px;
    align-items: center;
    width: 100%;
    padding: 9px 0;
    text-align: left;
    line-height: 1.3;
  }
  .away .face {
    grid-row: span 2;
    width: 40px;
    height: 40px;
  }
  .away b {
    align-self: end;
    font-weight: 550;
  }
  .away button > span:last-child {
    align-self: start;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .away button:hover b {
    text-decoration: underline 1px var(--lamp);
    text-underline-offset: 0.25em;
  }

  /* -- the ledger ------------------------------------------------------------------------------------------------------------ */

  .games {
    margin-top: 58px;
    padding-top: 34px;
    border-top: 1px solid var(--line);
  }
  ol {
    margin: 14px 0 8px;
  }
  ol li {
    display: grid;
    grid-template-columns: 8.5rem 9rem minmax(11rem, 1fr) minmax(90px, 150px) minmax(10.5rem, 0.8fr) 10rem;
    align-items: center;
    column-gap: 18px;
    min-height: 54px;
    border-bottom: 1px solid color-mix(in oklab, var(--line) 65%, transparent);
  }
  ol .face {
    width: 32px;
    height: 32px;
  }
  .foe {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 550;
  }
  .when,
  .how,
  .open {
    color: var(--ink-2);
    font-size: var(--t-2);
  }
  .curve {
    height: 30px;
    color: var(--ink);
  }

  @media (max-width: 1080px) {
    ol li {
      grid-template-columns: auto 1fr minmax(80px, 130px) auto;
      row-gap: 0;
      padding: 9px 0;
    }
    .when {
      grid-area: 2 / 1 / auto / span 2;
      padding-left: 42px;
    }
    .how {
      justify-self: start;
    }
    .open {
      grid-area: 2 / 3 / auto / span 2;
      justify-self: end;
    }
    .foe {
      grid-area: 1 / 1;
    }
    .curve {
      grid-area: 1 / 3;
    }
    ol li > :global(button) {
      grid-area: 1 / 4;
    }
  }
  @media (max-width: 760px) {
    .stage {
      grid-template-columns: minmax(0, 1fr);
      gap: 10px;
      min-height: 0;
    }
    .print {
      justify-self: start;
      width: min(62vw, 34vh, 280px);
      margin-left: -14px;
    }
    fieldset {
      gap: 6px;
    }
    label {
      gap: 3px;
      padding: 0 11px 0 7px;
    }
    .visitors {
      grid-template-columns: minmax(0, 1fr);
    }
    ol li {
      grid-template-columns: 1fr 96px;
      padding: 12px 0 6px;
    }
    .how {
      grid-area: 2 / 1;
      padding-left: 42px;
    }
    .when {
      grid-area: 3 / 1;
      display: flex;
      align-items: center;
    }
    .curve {
      grid-area: 1 / 2 / span 2 / auto;
    }
    .open {
      display: none;
    }
    ol li > :global(button) {
      grid-area: 3 / 2;
      justify-self: end;
    }
  }
</style>
