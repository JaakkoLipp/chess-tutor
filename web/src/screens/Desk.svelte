<!-- The desk: board, opponent, Maren. Shows what the store knows and hands every input back to it. -->
<script lang="ts">
  import Board from '../board/Board.svelte';
  import { untrack } from 'svelte';
  import { MediaQuery } from 'svelte/reactivity';
  import type { Desk } from '../lib/desk.svelte';
  import { light } from '../lib/light.svelte';
  import { prefs } from '../lib/prefs.svelte';
  import type { GameState, Mark } from '../lib/protocol';
  import Cards from '../parts/Cards.svelte';
  import Curve from '../parts/Curve.svelte';
  import Drawer from '../parts/Drawer.svelte';
  import Frame, { type Kind } from '../parts/Frame.svelte';
  import Icon from '../parts/Icon.svelte';
  import Maren from '../parts/Maren.svelte';
  import { before, nth, numbered } from '../lib/count';
  import Moves from '../parts/Moves.svelte';
  import Reply from '../parts/Reply.svelte';
  import Result from '../parts/Result.svelte';
  import Rings from '../parts/Rings.svelte';
  import Steps from '../parts/Steps.svelte';
  import Strip from '../parts/Strip.svelte';
  import Transcript from '../parts/Transcript.svelte';
  import Words from '../parts/Words.svelte';

  let { desk }: { desk: Desk } = $props();

  const room = $derived(desk.room);
  const board = $derived(desk.board);
  const game = $derived(room?.game ?? null);
  const you = $derived(game?.you ?? board?.orientation ?? 'white');
  const foe = $derived(you === 'white' ? 'black' : 'white');
  const toMove = $derived(board?.fen.split(' ')[1] === 'b' ? 'black' : 'white');
  const over = $derived(!!game?.result);
  const won = $derived(game?.result === 'won');
  const moment = $derived(room?.scene === 'moment' || room?.scene === 'explore');
  const review = $derived(room?.review ?? null);
  /** After the game the opponent's strip says how it went. */
  const person = $derived.by(() => {
    if (!game || !review) return game?.foe;
    const how = { drawn: 'A draw', won: 'You won', lost: `${game.foe.name} won`, stopped: 'Stopped here' }[game.result ?? 'stopped'];
    return { ...game.foe, line: game.reason ? `${how}. ${game.reason[0].toUpperCase()}${game.reason.slice(1)}.` : `${how}.` };
  });

  const frame = $derived.by((): { kind: Kind; label: string } => {
    if (!room || !board) return { kind: 'game', label: '' };
    const says = board.caption ?? '';
    if (board.frame === 'whatif') return { kind: 'whatif', label: says || 'What if' };
    if (board.frame === 'simple') return { kind: 'simple', label: says || 'The same idea, fewer pieces' };
    if (board.frame === 'puzzle') return { kind: 'puzzle', label: says };
    if (desk.looking !== null) return { kind: 'past', label: desk.looking < 0 ? 'Before the first move' : `After ${numbered(before(game?.start) + desk.looking)} ${game?.moves[desk.looking].san}` };
    if (room.scene === 'moment' && review) return { kind: 'moment', label: says || `Your move ${nth(before(game?.start) + review.ply - 1)}` };
    if (room.scene === 'moment') return { kind: 'moment', label: says || 'Maren stopped the game' };
    return { kind: 'game', label: '' };
  });

  // Threats and weak squares help the eye, but only after the student has looked alone for a while. They leave at the
  // first touch and the first word, and then the time begins again.
  const boardId = $derived(room?.board.id);
  const patience = $derived(room?.scene === 'game' && room.board.movable.color && room.overlays.strength > 0 ? (room.overlays.after ?? 0) : null);
  let touches = $state(0);
  let due = $state(false);
  $effect(() => {
    void [boardId, touches];
    due = false;
    if (patience === null || desk.speaking || desk.busy || desk.away) return;
    const timer = setTimeout(() => (due = true), patience);
    return () => clearTimeout(timer);
  });
  const overlay = $derived.by(() => {
    if (!due || !room) return undefined;
    const { threats, weak, strength } = room.overlays;
    return { marks: [...(weak.length ? [{ do: 'shade', squares: weak, tone: 'danger' } as Mark] : []), ...threats], strength };
  });

  const marks = $derived<Mark[]>(desk.pointed ? [...desk.marks, { do: 'ring', squares: [desk.pointed], tone: 'idea' }] : desk.marks);

  let portrait = $state<HTMLElement>();
  let sweeps = $state(0);
  // Only when it happens, not when an old game is looked at again.
  const cheer = $derived(won && !review);
  $effect(() => {
    if (cheer) untrack(() => sweeps++);
  });

  // The same question as in the styles below: Maren sits under the board, not beside it.
  const stacked = new MediaQuery('(max-width: 640px), (max-aspect-ratio: 1/1)');
  const phone = new MediaQuery('(max-width: 640px)');
  let reading = $state(false);

  function voice() {
    prefs.voice = !prefs.voice;
    prefs.save();
    if (!prefs.voice) desk.player.hush();
    desk.sendPrefs({ voice: prefs.voice });
  }

  /** Left and right walk through the game, up and down go to its ends, when the focus is not in a place that needs them. */
  function onkeydown(e: KeyboardEvent) {
    if (!game?.moves.length || e.target instanceof HTMLInputElement || e.metaKey || e.ctrlKey || e.altKey) return;
    if (room?.review && room.scene !== 'review') return;
    const at = desk.seen ?? game.moves.length - 1;
    const to = { ArrowLeft: at - 1, ArrowRight: at + 1, ArrowUp: -1, Home: -1, ArrowDown: game.moves.length, End: game.moves.length }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    desk.look(to);
  }

  let width = $state(0);
  let table = $state(0);
  let side = $state(0);
  let [desktop, play, near] = $state<(HTMLElement | undefined)[]>([]);
  let said = $state<HTMLElement>();
  /** Where the two pools of light stand while the game is stopped. */
  const x = $derived.by(() => {
    void [width, table, side];
    const middle = (el?: HTMLElement) => (desktop && el ? desktop.getBoundingClientRect().left + el.offsetLeft + el.offsetWidth / 2 : 0);
    return { table: middle(play), side: middle(near) };
  });
  /** There is room for the whole score sheet beside the board. */
  const roomy = $derived(!stacked.current && width - table - side > 320 && width > 1000);
</script>

<svelte:window {onkeydown} />

{#snippet home()}<a class="home" href="#/" aria-label="Home"><Icon name="back" size={24} /></a>{/snippet}
{#snippet ribbon(g: GameState)}<Moves brief moves={g.moves} start={g.start} looking={desk.seen} onlook={(i) => desk.look(i)} />{/snippet}

<section style:--table-x="{x.table}px" style:--side-x="{x.side}px" class={['desk', { moment, won, over: over && !review, quiet: desk.quiet }]} aria-label="The desk" bind:this={desktop} bind:clientWidth={width}>
  <div class="cloud"></div>
  <Rings
    around={portrait}
    voice={() => desk.player.level()}
    ear={() => desk.mic.level()}
    listening={desk.mic.state === 'listening'}
    thinking={desk.busy || desk.mic.state === 'writing'}
    nods={desk.nods + desk.scribbles}
    {sweeps}
    light={light.now + moment}
    keepClear={said}
  />

  {#if roomy && game}
    <aside class="moves"><Moves moves={game.moves} start={game.start} looking={desk.seen} onlook={(i) => desk.look(i)} /></aside>
  {/if}

  <div class="play" bind:this={play} bind:clientWidth={table} inert={desk.quiet}>
    <div class="top aside">
      {#if phone.current}{@render home()}{/if}
      {#if game && person && board}
        <Strip color={foe} fen={board.fen} foe={person} said={desk.foeLine} turn={!over && toMove === foe}>
          {#if room?.lesson}<Steps brief lesson={room.lesson} />
          {:else if review && !roomy && !phone.current}{@render ribbon(game)}{/if}
        </Strip>
      {:else if room?.lesson}
        <Steps lesson={room.lesson} />
      {:else if room?.cards}
        <Cards cards={room.cards} />
      {/if}
    </div>

    <Frame kind={frame.kind} label={frame.label}>
      <Board {board} {marks} {overlay} bind:mine={desk.mine} onmove={(uci, ms) => desk.move(uci, ms)} onrefused={(from, to) => desk.refused(from, to)} ontouch={() => (touches++, desk.touched())} onlanded={(what, inMs) => desk.landed(what, inMs)} />
    </Frame>

    <div class={['bottom', { aside: !review }]}>
      {#if review && game}
        <Curve {review} moves={game.moves} start={game.start} live={room?.scene === 'review'} ongoto={(ply) => desk.look(ply - 1)} />
      {:else if board && (game || room?.cards)}
        <Strip color={you} fen={board.fen} turn={!over && toMove === you} bare={!game}>
          {#if game && !roomy && game.moves.length}{@render ribbon(game)}{/if}
          {#if room?.lesson && room.cards && !game}<Cards brief cards={room.cards} />{/if}
        </Strip>
      {:else}
        <span></span>
      {/if}
      {#if stacked.current}<Drawer {desk} />{/if}
    </div>
  </div>

  <div class={['side', { reading }]} bind:this={near} bind:clientWidth={side}>
    {#if desk.quiet && room?.lesson}
      <div class="course">{#if phone.current}{@render home()}{/if}<Steps lesson={room.lesson} /></div>
    {/if}
    <div class="portrait">
      <Maren mood={desk.mood} scribbles={desk.scribbles} voice={prefs.voice} onvoice={voice} bind:el={portrait} />
      {#if desk.noted}<p class="noted aside" title="Maren wrote this down for after the game"><Icon name="pencil" size={17} /><span class="tabular">{desk.noted}</span></p>{/if}
    </div>
    <div class="said">
      <div class="text" bind:this={said}>
        {#if (!stacked.current || desk.quiet) && desk.past.length}
          <button class="more" aria-expanded={reading} onclick={() => (reading = !reading)}>{reading ? 'Less' : 'Earlier'}</button>
          <Transcript lines={reading ? desk.past : desk.past.filter((l) => l.id >= desk.since)} foe={game?.foe.name} headed={reading} />
        {/if}
        <div class={['now', { old: desk.old, long: (desk.now?.text.length ?? 0) > 125 }]}>
          {#if desk.now}{#key desk.now.id}<Words line={desk.now} shown={desk.shown} onpoint={(s) => (desk.pointed = s)} />{/key}
          {:else if room?.scene === 'lobby' && !desk.past.length}<Words line={{ id: 0, who: 'maren', text: 'The board is free. What would you like to do?' }} shown={1} onpoint={() => {}} />{/if}
        </div>
      </div>
    </div>
    <div class="answer">
      {#if game && over && room?.scene === 'game' && game.result !== 'stopped'}<Result {game} />{/if}
      <Reply {desk} />
    </div>
  </div>

  <p class="sr-only" aria-live="polite">{desk.aloud}</p>
</section>

<style>
  .desk {
    --strip: 48px;
    --gap: 24px;
    --pad: clamp(8px, 1.6vh, 24px);
    --side: clamp(320px, 29vw, 500px);
    --board: round(down, min(100dvh - 2 * (var(--pad) + var(--strip) + var(--gap)), 100vw - var(--rail) - var(--side) - 84px), 8px);
    --words: clamp(1.4rem, 1.02rem + 0.62vw, 1.8rem);
    --past: clamp(100px, 17vh, 210px);
    position: relative;
    display: flex;
    justify-content: center;
    --gutter: clamp(28px, 4.6vw, 88px);
    gap: var(--gutter);
    height: 100dvh;
    padding: var(--pad) clamp(14px, 2vw, 40px);
    overflow: hidden;
  }

  /* -- the light -------------------------------------------------------------------------------------------------- */

  .cloud {
    position: fixed;
    inset: 0;
    background:
      radial-gradient(calc(var(--board) * 0.86) calc(var(--board) * 0.8) at var(--table-x) 50%, var(--pool) 40%, transparent),
      radial-gradient(calc(var(--side) * 0.86) 68vh at var(--side-x) 52%, var(--pool) 30%, transparent),
      var(--shade);
    opacity: 0;
    transition: opacity 700ms ease;
  }
  .moment .cloud {
    opacity: 1;
  }
  .aside,
  .moves,
  :global(.rail) {
    transition: opacity 500ms ease;
  }
  .moment .aside:not(:focus-within),
  .moment .moves:not(:focus-within),
  :global(body:has(.desk.moment) .rail:not(:focus-within)) {
    opacity: 0.42;
  }
  /* Whoever reaches for something gets it back. A finger has no hover: it would stick. */
  @media (hover: hover) {
    .moment .aside:hover,
    .moment .moves:hover,
    :global(body:has(.desk.moment) .rail:hover) {
      opacity: 1 !important;
    }
  }

  /* -- the board and its two strips --------------------------------------------------------------------------------- */

  .play {
    position: relative;
    flex: none;
    align-self: center;
    width: var(--board);
  }
  .top,
  .bottom {
    display: flex;
    align-items: center;
    height: var(--strip);
  }
  .top {
    margin-bottom: var(--gap);
  }
  .bottom {
    margin-top: var(--gap);
  }
  .top > :global(:not(a)),
  .bottom > :global(:first-child),
  .course > :global(:last-child) {
    flex: 1;
    min-width: 0;
  }
  .home {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    margin-left: -12px;
    color: var(--ink-2);
  }
  .play :global(.board) {
    box-shadow:
      0 1px 2px rgb(var(--shadow) / 0.16),
      0 22px 44px -26px rgb(var(--shadow) / 0.5);
    border-radius: 3px;
  }
  .moves {
    position: relative;
    flex: none;
    width: 168px;
    align-self: center;
    height: calc(var(--board) + 2px);
  }

  /* -- Maren's side: she takes the room that is left, her words have a fixed place ------------------------------------ */

  .side {
    position: relative;
    flex: none;
    width: var(--side);
    display: flex;
    flex-direction: column;
    min-height: 0;
  }
  .portrait {
    --portrait: clamp(96px, 44cqh, 200px);
    position: relative;
    flex: 1 1 0;
    min-height: 0;
    display: grid;
    place-items: center;
    container-type: size;
  }
  .noted {
    position: absolute;
    top: 6px;
    right: 0;
    display: flex;
    align-items: center;
    gap: 5px;
    padding: 4px 8px;
    border-radius: 12px;
    background: var(--air);
    color: var(--lamp-text);
    font-size: var(--t-2);
    font-weight: 600;
  }
  .said {
    flex: none;
    height: calc(var(--past) + 5 * var(--words));
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
  }
  .text {
    position: relative;
    display: flex;
    flex-direction: column;
    min-height: 0;
  }
  .now {
    flex: none;
    min-height: 5em;
    padding: 0.7em 0 0.4em;
    font: 400 var(--words) / 1.3 var(--serif);
    letter-spacing: -0.006em;
  }
  .now.long {
    font-size: calc(var(--words) * 0.86);
  }
  .now :global(p) {
    transition: color 700ms;
  }
  .now.old :global(p) {
    color: var(--ink-2);
  }
  .now :global(.you) {
    font: 400 var(--t-5) / 1.4 var(--sans);
    letter-spacing: 0;
    color: var(--sky);
    padding-left: 34px;
  }
  .answer {
    flex: none;
  }
  .answer > :global(.result) {
    margin-bottom: 14px;
  }

  /* The whole conversation: Maren moves up and makes room for it. */
  .more {
    position: absolute;
    top: 6px;
    right: 0;
    z-index: 1;
    height: 28px;
    padding: 0 6px;
    font-size: var(--t-2);
    color: var(--ink-2);
    opacity: 0;
    transition: opacity var(--quick), color var(--quick);
  }
  .said:hover .more,
  .more:focus-visible,
  .reading .more {
    opacity: 1;
  }
  .more:hover {
    color: var(--ink);
  }
  .portrait,
  .said {
    transition: flex var(--scene) var(--ease-both);
  }
  .reading .portrait {
    flex: 0 0 130px;
  }
  .reading .said {
    flex: 1 1 0;
    min-height: 0;
    height: auto;
  }

  /* -- a lesson while it is only talk: the board steps back, Maren comes to the middle of the room ---------------------- */

  .play {
    transition: opacity 500ms ease, translate 650ms var(--ease-both), visibility 0s;
  }
  .side {
    transition: translate 650ms var(--ease-both);
  }
  .course {
    display: flex;
    flex: none;
    align-items: center;
    height: var(--strip);
    animation: appear 600ms 200ms backwards;
  }
  .quiet {
    --words: clamp(1.5rem, 1.1rem + 0.85vw, 2.125rem);
  }
  .quiet .play {
    opacity: 0;
    visibility: hidden;
    translate: -4% 0;
    transition-delay: 0s, 0s, 500ms;
  }
  .quiet .side {
    --wide: min(600px, 100vw - var(--rail) - 2 * var(--gutter));
    width: var(--wide);
    margin-inline: calc((var(--side) - var(--wide)) / 2);
    translate: calc((var(--board) + var(--gutter)) / -2) 0;
  }
  .quiet .portrait {
    --portrait: clamp(110px, 54cqh, 250px);
  }
  .quiet .now {
    text-wrap: balance;
  }
  .quiet > :global(.rings) {
    mask-image: linear-gradient(transparent calc(var(--pad) + var(--strip) - 8px), #000 calc(var(--pad) + var(--strip) + 70px)); /* the head of the lesson stands in clear air */
  }
  .quiet .answer :global(.choices[data-count='1']) {
    justify-content: center;
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }

  /* -- upright screens: Maren under the board ------------------------------------------------------------------------ */

  @media (max-width: 640px), (max-aspect-ratio: 1/1) {
    .desk {
      --board: round(down, min(100vw - var(--rail) - 48px, 100dvh - 2 * var(--pad) - 2 * var(--strip) - 2 * var(--gap) - 300px), 8px);
      flex-direction: column;
      align-items: center;
      gap: 14px;
    }
    .side {
      --portrait: 132px;
      flex: 1;
      width: var(--board);
      display: grid;
      grid-template: 'face words' 1fr 'face answer' auto / 168px minmax(0, 1fr);
      column-gap: 26px;
    }
    .portrait {
      grid-area: face;
      container-type: normal;
      height: auto;
      align-self: stretch;
      --portrait: inherit;
    }
    .said {
      grid-area: words;
      height: auto;
      min-height: 0;
      justify-content: center;
    }
    .now {
      min-height: 0;
      padding: 0;
    }
    .answer {
      grid-area: answer;
    }
  }

  /* -- phones: board from edge to edge, her sentence under it like a subtitle, the talk button at the thumb ----------- */

  @media (max-width: 640px) {
    .desk {
      --strip: 42px;
      --gap: 16px;
      --board: 100vw;
      --words: clamp(1.125rem, 0.9rem + 1.1vw, 1.3125rem);
      /* With the keyboard open there is less height than board: the board leaves at the top, what you type stays. */
      justify-content: flex-end;
      gap: 0;
      padding: max(6px, env(safe-area-inset-top)) 0 calc(12px + env(safe-area-inset-bottom));
    }
    .top,
    .bottom {
      padding-inline: 14px;
    }
    .bottom {
      height: 44px;
      margin-top: 2px;
    }
    .play :global(.board),
    .play :global(cg-board) {
      border-radius: 0;
      box-shadow: none;
    }
    .side {
      --portrait: 60px;
      flex: 1 0 auto;
      width: 100%;
      grid-template: 'face words' 1fr 'answer answer' auto / 60px minmax(0, 1fr);
      column-gap: 18px;
      padding-inline: 14px;
    }
    .portrait {
      align-items: start;
      padding-top: 12px;
    }
    .said {
      justify-content: flex-start;
      padding: 10px 0 12px;
    }
    .now {
      min-height: 3.9em;
    }
    .now :global(.you) {
      padding-left: 0;
      font-size: 1.0625rem;
    }
    /* A badge on the rim of her picture. */
    .noted {
      top: calc(12px + var(--portrait) - 18px);
      right: auto;
      left: calc(var(--portrait) - 24px);
      gap: 2px;
      padding: 1px 6px 1px 3px;
      font-size: var(--t-1);
    }
  }
  /* A tall phone has room for a larger Maren and larger words. */
  @media (max-width: 640px) and (min-height: 800px) {
    .desk:not(.quiet) {
      --words: 1.375rem;
    }
    .desk:not(.quiet) .side {
      --portrait: 78px;
      grid-template-columns: 78px minmax(0, 1fr);
      column-gap: 16px;
    }
  }
  /* A small phone gives the board up a little before it gives up the words. */
  @media (max-width: 640px) and (max-height: 740px) {
    .desk {
      --board: min(100vw, 100dvh - 306px);
      --gap: 14px;
      align-items: center;
    }
    .desk.over {
      --board: min(100vw, 100dvh - 378px);
    }
    .play {
      width: 100%;
    }
    .play > :global(.frame) {
      width: var(--board);
      margin-inline: auto;
    }
    .bottom {
      height: 38px;
    }
    .said {
      padding-bottom: 8px;
    }
    .answer :global(.talk) {
      width: 56px;
      height: 56px;
    }
  }

  /* Only talk, on an upright screen: there is no board to make room for. */
  @media (max-width: 640px), (max-aspect-ratio: 1/1) {
    .quiet .play {
      display: none;
    }
    .quiet .side {
      display: flex;
      flex: 1;
      width: min(100%, 600px);
      margin: 0;
      translate: none;
    }
    .quiet .portrait {
      --portrait: clamp(96px, 40cqh, 220px);
      container-type: size;
      padding: 0;
      align-items: center;
    }
    .quiet .said {
      flex: none;
      height: calc(var(--past) + 5 * var(--words));
      justify-content: flex-end;
    }
    .quiet .now {
      min-height: 5em;
      padding: 0.7em 0 0.4em;
    }
  }

  /* -- a phone on its side: only the board and Maren ------------------------------------------------------------------- */

  @media (max-height: 520px) and (min-aspect-ratio: 1/1) {
    .desk {
      --side: auto;
      --board: round(down, 100dvh - 44px, 8px);
      --words: 1.1875rem;
      --past: 0px;
      gap: 24px;
      padding: 10px max(14px, env(safe-area-inset-right)) 10px max(14px, env(safe-area-inset-left));
    }
    .top,
    .bottom {
      display: none;
    }
    .side {
      --portrait: 60px;
      flex: 1;
      display: grid;
      grid-template: 'face words' 1fr 'answer answer' auto / 60px minmax(0, 1fr);
      column-gap: 18px;
    }
    .portrait {
      grid-area: face;
      container-type: normal;
      align-items: start;
      padding-top: 8px;
      --portrait: inherit;
    }
    .said {
      grid-area: words;
      height: auto;
      min-height: 0;
      justify-content: flex-start;
    }
    .said :global(.transcript),
    .more {
      display: none;
    }
    .now {
      padding-top: 6px;
    }
    .answer {
      grid-area: answer;
    }
  }
</style>
