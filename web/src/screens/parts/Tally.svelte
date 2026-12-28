<!-- Counting the way it is done with a pencil: four strokes and one across. -->
<script lang="ts">
  import { random } from '../../lib/seeded';
  let { n, label }: { n: number; label: string } = $props();

  const MOST = 30;
  const strokes = $derived.by(() => {
    const next = random(n * 7 + 3);
    const shake = (by: number) => (next() - 0.5) * by;
    return Array.from({ length: Math.min(n, MOST) }, (_, i) => {
      const [group, k] = [Math.floor(i / 5) * 38, i % 5];
      if (k === 4) return `M${group - 1 + shake(3)} ${17 + shake(3)}Q${group + 14} ${11 + shake(3)} ${group + 29 + shake(3)} ${6 + shake(3)}`;
      const x = group + 4 + k * 7;
      return `M${x + shake(2)} ${2 + shake(3)}Q${x + shake(3)} 12 ${x - 1 + shake(2)} ${21 + shake(3)}`;
    });
  });
  const width = $derived(Math.ceil(Math.min(n, MOST) / 5) * 38);
</script>

<span role="img" aria-label={label}>
  <svg {width} height="24" viewBox="0 0 {width} 24" aria-hidden="true">{#each strokes as d, i (i)}<path {d} />{/each}</svg>
  {#if n > MOST}<b class="tabular">{n}</b>{/if}
</span>

<style>
  span {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    color: var(--lamp);
  }
  svg {
    overflow: visible;
  }
  path {
    fill: none;
    stroke: currentColor;
    stroke-width: 1.9;
    stroke-linecap: round;
  }
</style>
