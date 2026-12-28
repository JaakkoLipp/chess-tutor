<!-- A designed "not here yet": the title, what will be here, and one way on. Replace it with the real screen. -->
<script lang="ts">
  import { go } from '../lib/router.svelte';
  let { title, text, action = 'Go to the desk', to = 'desk' }: { title: string; text: string; action?: string; to?: string } = $props();
</script>

<section class="soon">
  <h1>{title}</h1>
  <p>{text}</p>
  <button onclick={() => go(to)}>{action}</button>
</section>

<style>
  .soon {
    display: grid;
    align-content: center;
    justify-items: start;
    gap: 14px;
    min-height: 100dvh;
    max-width: 34rem;
    margin-inline: auto;
    padding: 40px 24px 110px;
  }
  h1 {
    font: 400 clamp(2.2rem, 1.6rem + 2vw, 3.2rem) / 1.08 var(--serif);
    letter-spacing: -0.015em;
  }
  p {
    font-size: var(--t-4);
    color: var(--ink-2);
  }
  button {
    margin-top: 8px;
    height: 44px;
    padding: 0 18px;
    border-radius: 8px;
    background: var(--lamp-fill);
    color: var(--on-lamp);
    font-weight: 550;
  }
</style>
