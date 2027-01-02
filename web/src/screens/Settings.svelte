<!-- Settings: a plain list. What it is on the left, what you want on the right, and what it means in half a line. -->
<script lang="ts">
  import { fade } from 'svelte/transition';
  import { ask, call, forget, type Settings, type Speech } from '../lib/api';
  import type { Desk } from '../lib/desk.svelte';
  import { prefs, type Light } from '../lib/prefs.svelte';
  import Choice from './parts/Choice.svelte';
  import Trouble from './parts/Trouble.svelte';
  import { count } from './parts/words';

  let { desk }: { desk: Desk } = $props();

  const settings = ask('settings');
  const status = ask('status');
  const data = $derived(settings.data);
  const llm = $derived(status.data?.llm);

  let saved = $state('');
  let failed = $state('');
  let timer: ReturnType<typeof setTimeout> | undefined;
  $effect(() => () => clearTimeout(timer));

  /** Keep something on the server, and say so next to it for a moment. */
  async function keep(what: string, change: Omit<Partial<Settings>, 'llm'> & { llm?: { api: string; model: string; key?: string } }) {
    try {
      settings.put(await call<Settings>('PUT', 'settings', change));
      [saved, failed] = [what, ''];
      clearTimeout(timer);
      timer = setTimeout(() => (saved = ''), 1800);
    } catch {
      [saved, failed] = ['', what];
    }
  }

  function voice(on: boolean) {
    prefs.voice = on;
    prefs.save();
    if (!on) desk.player.hush();
    void keep('voice', { voice: on });
  }

  const LIGHTS: { value: Light; label: string }[] = [
    { value: 'auto', label: 'By the clock' },
    { value: 'morning', label: 'Morning' },
    { value: 'evening', label: 'Evening' },
  ];

  // -- the language model ---------------------------------------------------------------------------------------------------------

  let form = $state({ api: '', model: '', key: '' });
  let filled = false;
  $effect(() => {
    if (!data || filled) return;
    filled = true;
    form = { api: data.llm.api, model: data.llm.model, key: '' };
  });
  const moved = $derived(!!data && form.api.trim() !== data.llm.api && !form.key);
  const stands = $derived.by(() => {
    if (!llm) return '';
    if (!llm.ready) return 'No key yet. Until there is one, Maren understands less of what you say.';
    if (llm.trouble) return llm.trouble;
    return llm.calls ? `It works: ${count(llm.calls, 'answer')} since Luft was started${llm.cost >= 0.01 ? `, for about $${llm.cost.toFixed(2)}` : ''}.` : 'A key is saved. It has not been used since Luft was started.';
  });

  async function connect(e: SubmitEvent) {
    e.preventDefault();
    await keep('llm', { llm: { api: form.api, model: form.model, ...(form.key && { key: form.key }) } });
    form.key = '';
    void status.load();
  }

  // -- her voice and yours -------------------------------------------------------------------------------------------------------

  const speech = $derived(status.data?.voice);
  /** What there is to say about it when it works, and otherwise what is wrong. */
  const about = (side: Speech | undefined, fine: string) => (side?.loading ? 'Still loading. It takes a few seconds after the start.' : side && !side.ready ? `${side.why} Until then you can read and type.` : fine);
  $effect(() => {
    if (!speech?.speak.loading && !speech?.listen.loading) return;
    const again = setTimeout(() => void status.load(), 2000);
    return () => clearTimeout(again);
  });

  // -- your data ------------------------------------------------------------------------------------------------------------------

  let erasing = $state<'' | 'sure?' | 'now' | 'failed'>('');

  async function erase() {
    erasing = 'now';
    try {
      await call('DELETE', 'everything');
      forget();
      location.hash = '#/';
    } catch {
      erasing = 'failed';
    }
  }
</script>

{#snippet mark(what: string)}
  {#if saved === what}<span class="saved" role="status" transition:fade={{ duration: 160 }}>Saved</span>{/if}
  {#if failed === what}<span class="failed" role="alert">Not saved. Is Luft still running?</span>{/if}
{/snippet}

{#snippet toggle(label: string, on: boolean, change: (on: boolean) => void)}
  <button class="switch" role="switch" aria-checked={on} aria-label={label} onclick={() => change(!on)}><i></i><span>{on ? 'On' : 'Off'}</span></button>
{/snippet}

<section class="settings" aria-label="Settings">
  <h1>Settings</h1>
  {#if settings.failed}
    <Trouble onagain={() => settings.load()} />
  {:else}
    <div class="group">
      <h2>You and the room</h2>
      <div class="row">
        <div><label for="name">Your name</label><p>What Maren calls you. {@render mark('name')}</p></div>
        <input id="name" value={data?.name ?? ''} maxlength="40" autocomplete="given-name" placeholder="She has not been told" onchange={(e) => keep('name', { name: e.currentTarget.value.trim() })} />
      </div>
      <div class="row">
        <div><b>Light</b><p>By the clock: morning from seven to six, the lamp for the rest of the day.</p></div>
        <div class="lights" role="radiogroup" aria-label="Light">
          {#each LIGHTS as l (l.value)}
            <label class={['light', l.value]}>
              <input type="radio" name="light" value={l.value} checked={prefs.light === l.value} onchange={() => { prefs.light = l.value; prefs.save(); }} />
              <svg viewBox="0 0 96 60" aria-hidden="true">
                <rect width="96" height="60" />
                <path class="dusk" d="M96 0V60H0z" />
                <g>{#each [14, 22, 31, 41, 52, 64, 77] as r (r)}<circle cx="24" cy="20" {r} />{/each}</g>
                <circle class="sun" cx="24" cy="20" r="7" />
              </svg>
              <span>{l.label}</span>
            </label>
          {/each}
        </div>
      </div>
      <div class="row">
        <div><b>Sounds</b><p>Wood for the pieces, a pencil when she makes a note.</p></div>
        {@render toggle('Sounds', prefs.sounds, (on) => { prefs.sounds = on; prefs.save(); })}
      </div>
      <div class="row">
        <div><label for="volume">Volume</label><p>For everything you hear.</p></div>
        <div class="range"><input id="volume" type="range" min="0" max="1" step="0.05" bind:value={prefs.volume} onchange={() => prefs.save()} style:--at={prefs.volume} /><span class="tabular">{Math.round(prefs.volume * 100)}</span></div>
      </div>
    </div>

    <div class="group">
      <h2>Maren</h2>
      <div class="row">
        <div><b>Her voice</b><p>{about(speech?.speak, 'When it is off, you read what she says.')} {@render mark('voice')}</p></div>
        {@render toggle('Her voice', prefs.voice, voice)}
      </div>
      <div class="row">
        <div><label for="pace">Her pace</label><p>How quickly she speaks. {@render mark('pace')}</p></div>
        <div class="range">
          <input id="pace" type="range" min="0.7" max="1.3" step="0.05" value={data?.pace ?? 1} oninput={(e) => e.currentTarget.style.setProperty('--at', String((Number(e.currentTarget.value) - 0.7) / 0.6))} onchange={(e) => keep('pace', { pace: Number(e.currentTarget.value) })} style:--at={((data?.pace ?? 1) - 0.7) / 0.6} />
          <span class="ends"><i>Slower</i><i>Faster</i></span>
        </div>
      </div>
      <div class="row">
        <div><b>Your voice</b><p>{about(speech?.listen, 'It is turned into text on this computer. The recording is not kept.')}</p></div>
        <p class="how">Hold <kbd>Space</kbd> while you talk. Or tap the microphone, talk, and just stop: a pause is enough.</p>
      </div>
      <div class="row">
        <div><b>Interruptions</b><p>How often she may stop a game to talk about a move. {@render mark('interrupts')}</p></div>
        <Choice
          name="interrupts"
          legend="How often Maren may interrupt"
          value={data?.interrupts ?? 'some'}
          options={[
            { value: 'none', label: 'Never', text: 'She keeps it for after the game.' },
            { value: 'few', label: 'Rarely', text: 'Once a game at most.' },
            { value: 'some', label: 'Sometimes', text: 'Three times a game at most.' },
            { value: 'many', label: 'Often', text: 'Six times a game at most.' },
          ]}
          onpick={(interrupts) => keep('interrupts', { interrupts })}
        />
      </div>
      <div class="row">
        <div><b>Threats on the board</b><p>Faint marks for what is under attack. {@render mark('overlays')}</p></div>
        <Choice
          name="overlays"
          legend="Threats on the board"
          value={data?.overlays ?? 'auto'}
          options={[
            { value: 'auto', label: 'Fading', text: 'Less and less, as you begin to see them yourself.' },
            { value: 'on', label: 'Always', text: 'In every game.' },
            { value: 'off', label: 'Never', text: 'You look for yourself.' },
          ]}
          onpick={(overlays) => keep('overlays', { overlays })}
        />
      </div>
    </div>

    <div class="group">
      <h2>Her words</h2>
      <form onsubmit={connect}>
        <p class="lead">Maren uses a language model to understand you, and to find some of her words. For that, what the two of you say goes to the address below, with facts about the position and the notes she is about to mention. The chess analysis, her voice and the notebook itself stay on this computer.</p>
        <p class={['state', { bad: llm && (!llm.ready || llm.trouble) }]} role="status">{stands}</p>
        <label for="api">Address</label><input id="api" type="url" bind:value={form.api} spellcheck="false" autocomplete="off" required />
        <label for="model">Model</label><input id="model" bind:value={form.model} spellcheck="false" autocomplete="off" required />
        <label for="key">Key</label>
        <div>
          <input id="key" type="password" bind:value={form.key} autocomplete="off" placeholder={data?.llm.has_key ? 'A key is saved. Type to replace it.' : ''} />
          {#if moved}<p class="hint">A key belongs to one address. The saved one is not sent to a new address.</p>{/if}
        </div>
        <div class="save"><button>Save</button> {@render mark('llm')}</div>
      </form>
    </div>

    <div class="group">
      <h2>What she knows</h2>
      <div class="row">
        <div><b>Keep a copy</b><p>Every game, lesson, note and conversation, in one file. The key is not in it.</p></div>
        <div class="acts"><a href="/api/copy" download>Save a copy</a></div>
      </div>
      <div class="row">
        <div><b>Start again</b><p>Maren forgets you: your name, your games, your mistakes, your notes and all you have said. The other settings stay.</p></div>
        <div class="acts" aria-live="polite">
          {#if erasing === ''}
            <button onclick={() => (erasing = 'sure?')}>Erase everything</button>
          {:else}
            <p>{erasing === 'failed' ? 'That did not work. Is Luft still running?' : 'This cannot be undone.'}</p>
            <button class="danger" disabled={erasing === 'now'} onclick={erase}>{erasing === 'now' ? 'Erasing' : 'Yes, erase it'}</button>
            <button onclick={() => (erasing = '')}>Keep it</button>
          {/if}
        </div>
      </div>
    </div>
  {/if}
</section>

<style>
  .settings {
    position: relative;
    max-width: 1120px;
    margin-inline: auto;
    padding: clamp(28px, 7vh, 84px) clamp(20px, 6vw, 90px) 110px;
  }
  h1 {
    font: 400 clamp(2.1rem, 1.6rem + 1.4vw, 3rem) / 1.1 var(--serif);
    letter-spacing: -0.02em;
  }
  .group {
    display: grid;
    grid-template-columns: minmax(120px, 0.34fr) minmax(0, 1fr);
    column-gap: clamp(24px, 4vw, 64px);
    margin-top: clamp(28px, 5vh, 48px);
    border-top: 1px solid var(--ink-2);
  }
  h2 {
    grid-row: 1 / span 9;
    padding-top: 18px;
    font: 400 var(--t-5) / 1.25 var(--serif);
  }
  .row {
    display: grid;
    grid-column: 2;
    grid-template-columns: minmax(0, 0.8fr) minmax(0, 1fr);
    column-gap: 32px;
    align-items: start;
    padding: 18px 0;
  }
  .row + .row {
    border-top: 1px solid color-mix(in oklab, var(--line) 75%, transparent);
  }
  .row > div > b,
  .row > div > label {
    font-weight: 600;
  }
  .how {
    max-width: 44ch;
    color: var(--ink-2);
    font-size: var(--t-2);
    line-height: 1.5;
  }
  .how kbd {
    padding: 0.1em 0.5em;
    border: 1px solid var(--line);
    border-radius: 5px;
    color: var(--ink);
    font: 600 0.92em var(--sans);
  }
  .row > div > p {
    font-size: var(--t-2);
    color: var(--ink-2);
    text-wrap: pretty;
  }
  .saved {
    margin-left: 4px;
    font-weight: 600;
    color: var(--good);
  }
  .failed {
    font-weight: 600;
    color: var(--danger-text);
  }

  input:not([type='range'], [type='radio']) {
    width: 100%;
    height: 44px;
    padding: 0;
    border: 0;
    border-bottom: 1px solid color-mix(in oklab, var(--ink-2) 60%, transparent);
    border-radius: 0;
    background: none;
    font-size: 1rem;
    caret-color: var(--sky);
  }
  input:not([type='range'], [type='radio']):focus-visible {
    outline: none;
    border-color: var(--sky);
    box-shadow: 0 1px 0 var(--sky);
  }
  input::placeholder {
    color: var(--ink-2);
    opacity: 1;
  }

  /* -- light ---------------------------------------------------------------------------------------------------------------------- */

  .lights {
    display: flex;
    gap: 14px;
  }
  .light {
    flex: 1;
    max-width: 128px;
    cursor: pointer;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .light input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }
  .light svg {
    width: 100%;
    border-radius: 5px;
    box-shadow: 0 0 0 1px var(--line);
    transition: box-shadow var(--quick);
  }
  .light span {
    display: block;
    padding-top: 8px;
  }
  .light :checked + svg {
    box-shadow: 0 0 0 2px var(--air), 0 0 0 4px var(--sky);
  }
  .light :focus-visible + svg {
    outline: 2px solid var(--sky);
    outline-offset: 7px;
  }
  .light :checked ~ span {
    color: var(--ink);
    font-weight: 600;
  }
  /* Pictures of the two lights: they keep their colours whatever the light in the room is. */
  .light rect {
    fill: #e8edee;
  }
  .light g {
    fill: none;
    stroke: #b4c4c9;
  }
  .light .sun {
    fill: #e39a2d;
  }
  .light .dusk {
    fill: none;
  }
  .evening rect,
  .auto .dusk {
    fill: #0e1b21;
  }
  .evening g {
    stroke: #35505b;
  }
  .auto g {
    stroke: #6f8890;
  }

  /* -- switches and sliders ---------------------------------------------------------------------------------------------------------- */

  .switch {
    display: flex;
    align-items: center;
    gap: 12px;
    height: 44px;
    justify-self: start;
  }
  .switch i {
    position: relative;
    width: 44px;
    height: 26px;
    border-radius: 13px;
    background: color-mix(in oklab, var(--ink-2) 45%, transparent);
    transition: background-color var(--calm);
  }
  .switch i::after {
    content: '';
    position: absolute;
    inset: 3px auto auto 3px;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--sheet);
    transition: translate var(--calm) var(--ease);
  }
  .switch[aria-checked='true'] i {
    background: var(--sky);
  }
  .switch[aria-checked='true'] i::after {
    translate: 18px 0;
  }
  .switch:focus-visible {
    border-radius: 14px;
  }
  .range {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0 16px;
    min-height: 44px;
  }
  [type='range'] {
    flex: 1;
    height: 32px;
    margin: 0;
    background: linear-gradient(90deg, var(--sky) calc(var(--at) * 100%), color-mix(in oklab, var(--ink-2) 40%, transparent) 0) center / 100% 2px no-repeat;
    appearance: none;
    cursor: pointer;
  }
  [type='range']::-webkit-slider-thumb {
    width: 20px;
    height: 20px;
    border: 0;
    border-radius: 50%;
    background: var(--sky);
    box-shadow: 0 0 0 4px var(--air);
    appearance: none;
  }
  [type='range']::-moz-range-thumb {
    width: 20px;
    height: 20px;
    border: 0;
    border-radius: 50%;
    background: var(--sky);
    box-shadow: 0 0 0 4px var(--air);
  }
  .range > span {
    width: 28px;
    text-align: right;
    color: var(--ink-2);
    font-size: var(--t-2);
  }
  .range .ends {
    display: flex;
    justify-content: space-between;
    width: 100%;
  }
  .ends i {
    font-style: normal;
  }

  /* -- the language model ---------------------------------------------------------------------------------------------------------------- */

  form {
    grid-column: 2;
    display: grid;
    grid-template-columns: 96px minmax(0, 1fr);
    align-items: baseline;
    gap: 8px 20px;
    padding-top: 18px;
  }
  .lead,
  .state {
    grid-column: 1 / -1;
    max-width: 38rem;
    text-wrap: pretty;
  }
  .state {
    min-height: 1.45em;
    padding: 4px 0 8px;
    color: var(--ink-2);
  }
  .state.bad {
    color: var(--danger-text);
  }
  form > label {
    font-weight: 600;
  }
  .hint {
    padding-top: 6px;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .save {
    grid-column: 2;
    display: flex;
    align-items: center;
    gap: 14px;
    padding-top: 12px;
  }
  .save button {
    height: 44px;
    padding: 0 22px;
    border-radius: 8px;
    background: var(--ink);
    color: var(--air);
    font-weight: 600;
  }
  .save button:hover {
    background: color-mix(in oklab, var(--ink) 86%, var(--air));
  }

  /* -- your data ---------------------------------------------------------------------------------------------------------------------- */

  .acts {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 12px;
  }
  .acts p {
    flex-basis: 100%;
    color: var(--ink);
  }
  .acts a,
  .acts button {
    display: inline-flex;
    align-items: center;
    height: 44px;
    padding: 0 18px;
    border-radius: 8px;
    box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--ink-2) 55%, transparent);
    color: var(--ink);
    font-weight: 600;
    text-decoration: none;
  }
  .acts a:hover,
  .acts button:hover {
    box-shadow: inset 0 0 0 1px var(--ink);
  }
  .acts .danger {
    box-shadow: inset 0 0 0 1px var(--danger-text);
    color: var(--danger-text);
  }

  @media (max-width: 820px) {
    .group {
      grid-template-columns: minmax(0, 1fr);
    }
    h2 {
      grid-row: auto;
      padding-bottom: 6px;
    }
    .row,
    form {
      grid-column: 1;
    }
  }
  @media (max-width: 640px) {
    .row {
      grid-template-columns: minmax(0, 1fr);
      row-gap: 10px;
    }
    form {
      grid-template-columns: minmax(0, 1fr);
    }
    .save {
      grid-column: 1;
    }
  }
</style>
