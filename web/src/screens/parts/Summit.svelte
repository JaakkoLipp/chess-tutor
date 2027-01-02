<!-- A number as a hill: the contour lines follow its shape, the way they follow a summit on a map. -->
<script lang="ts">
  let { n }: { n: number } = $props();
  const lines = [15, 32, 51, 72, 95, 120, 147, 176].map((far, i, all) => ({ far, grey: Math.round(255 * (1 - i / all.length) ** 0.8) })).reverse();
  const long = $derived(String(n).length > 1);
</script>

<svg viewBox="0 0 640 640" aria-hidden="true">
  <!-- Each line is a wide stroke with a slightly narrower hole cut into it, from the outside in. -->
  <mask id="summit" maskUnits="userSpaceOnUse" x="-120" y="-120" width="880" height="880">
    <g class={{ long }} stroke-linejoin="round" fill="none">
      {#each lines as l (l.far)}
        <text x="320" y={long ? 420 : 462} stroke="rgb({l.grey} {l.grey} {l.grey})" stroke-width={2 * l.far + 1.6}>{n}</text>
        <text x="320" y={long ? 420 : 462} stroke="#000" stroke-width={2 * l.far - 1.6}>{n}</text>
      {/each}
    </g>
  </mask>
  <rect x="-120" y="-120" width="880" height="880" mask="url(#summit)" />
  <text class={['top', { long }]} x="320" y={long ? 420 : 462}>{n}</text>
</svg>

<style>
  svg {
    width: 100%;
    height: 100%;
    overflow: visible;
  }
  text {
    font: 400 430px var(--serif);
    text-anchor: middle;
    letter-spacing: -0.04em;
    font-variant-numeric: lining-nums;
  }
  .long text,
  .top.long {
    font-size: 320px;
  }
  rect {
    fill: var(--contour, #7c979e);
  }
  .top {
    fill: var(--ink);
  }
</style>
