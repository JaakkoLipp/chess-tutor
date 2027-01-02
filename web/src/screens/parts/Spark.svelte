<!-- A few numbers as one thin line. It stretches to the room it is given; a dot marks where it stands now. -->
<script lang="ts">
  import { smooth } from './line';

  interface Props {
    values: (number | null)[];
    /** The range, when it is not simply the lowest and the highest value. */
    from?: number;
    to?: number;
    /** A hairline at this value. */
    even?: number;
    dot?: boolean;
    label?: string;
  }
  let { values, from, to, even, dot = false, label }: Props = $props();

  const known = $derived(values.flatMap((v, i) => (v === null ? [] : [[i, v] as const])));
  const low = $derived(from ?? Math.min(...known.map((k) => k[1])) - 12);
  const high = $derived(to ?? Math.max(...known.map((k) => k[1])) + 12);
  const y = (v: number) => 100 - ((v - low) / (high - low || 1)) * 100;
  const points = $derived(known.map(([i, v]): [number, number] => [(i / Math.max(1, values.length - 1)) * 100, y(v)]));
</script>

<span class="spark" role={label ? 'img' : undefined} aria-label={label} aria-hidden={!label}>
  <svg viewBox="0 0 100 100" preserveAspectRatio="none">
    {#if even !== undefined}<path class="even" d="M0 {y(even)}H100" />{/if}
    <path d={smooth(points)} />
  </svg>
  {#if dot && points.length}<i style:left="{points.at(-1)![0]}%" style:top="{points.at(-1)![1]}%"></i>{/if}
</span>

<style>
  .spark {
    position: relative;
    display: block;
    width: 100%;
    height: 100%;
  }
  svg {
    width: 100%;
    height: 100%;
    overflow: visible;
  }
  path {
    fill: none;
    stroke: currentColor;
    stroke-width: 1.5;
    stroke-linejoin: round;
    stroke-linecap: round;
    vector-effect: non-scaling-stroke;
  }
  .even {
    stroke: var(--line);
    stroke-width: 1;
  }
  i {
    position: absolute;
    width: 7px;
    height: 7px;
    margin: -3.5px;
    border-radius: 50%;
    background: currentColor;
    box-shadow: 0 0 0 2px var(--air);
  }
</style>
