<!-- What one side has taken, small and overlapping, and by how much it is ahead. -->
<script lang="ts">
  import { read } from '@lichess-org/chessground/fen';
  import type { Role } from '@lichess-org/chessground/types';
  import { pieceVar } from '../board/pieceset';
  import type { Color } from '../lib/protocol';

  let { fen, by }: { fen: string; by: Color } = $props();

  const FULL: [Role, number, number][] = [['pawn', 8, 1], ['knight', 2, 3], ['bishop', 2, 3], ['rook', 2, 5], ['queen', 1, 9]];
  const other = $derived(by === 'white' ? 'black' : 'white');
  const count = $derived.by(() => {
    const n = new Map<string, number>();
    for (const p of read(fen).values()) n.set(p.color + p.role, (n.get(p.color + p.role) ?? 0) + 1);
    return (c: Color, r: Role) => n.get(c + r) ?? 0;
  });
  const taken = $derived(FULL.map(([role, full]) => ({ role, n: Math.max(0, full - count(other, role)) })).filter((t) => t.n));
  const ahead = $derived(FULL.reduce((sum, [role, , value]) => sum + value * (count(by, role) - count(other, role)), 0));
  const words = $derived(taken.map((t) => `${t.n} ${t.role}${t.n > 1 ? 's' : ''}`).join(', '));
</script>

<span class="captured" role="img" aria-label={words ? `Taken: ${words}` : 'Nothing taken'}>
  {#each taken as t (t.role)}
    <span class="kind" style:--n={t.n}>
      {#each { length: t.n } as _, i (i)}<i style:background-image={pieceVar(other, t.role)}></i>{/each}
    </span>
  {/each}
  {#if ahead > 0}<b class="tabular">+{ahead}</b>{/if}
</span>

<style>
  .captured {
    display: flex;
    align-items: center;
    height: 22px;
  }
  .kind {
    display: flex;
    margin-right: 5px;
  }
  i {
    width: 20px;
    height: 20px;
    margin-right: -11px;
    background: center / contain no-repeat;
    animation: arrive var(--calm) var(--ease) backwards;
  }
  i:last-child {
    margin-right: 0;
  }
  b {
    font-weight: 500;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  @keyframes arrive {
    from {
      opacity: 0;
      translate: 0 -4px;
    }
  }
</style>
