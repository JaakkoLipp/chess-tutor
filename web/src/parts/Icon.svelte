<!-- Our own icons: one pen, 24 units, rounded ends. -->
<script lang="ts" module>
  export const icons = {
    window: 'M5 20V9.5C5 6.5 7.7 4 12 4s7 2.5 7 5.5V20M3.5 20h17M12 4v16M5 12.5h14',
    pawn: 'M12 4.2a2.9 2.9 0 0 1 1.7 5.3c1 .3 1.8 1 1.8 1.7h-1.9c.2 2.7 1.1 4.3 2.9 5.9H7.5c1.8-1.6 2.7-3.2 2.9-5.9H8.5c0-.7.8-1.4 1.8-1.7A2.9 2.9 0 0 1 12 4.2zM6.5 20h11',
    lamp: 'M8 20h8M12 20v-8.5M12 11.5 8.2 8.4M6 11.2 12.4 4c2.8.4 4.7 2.4 5.1 5.1L10.2 14M6 11.2l4.2 2.8',
    squares: 'M4.5 4.5h15v15h-15zM12 4.5v15M4.5 12h15M6.5 9.8l3.3-3.3M14.2 17.5l3.3-3.3',
    contours: 'M4.2 13.5c-.5-4.5 3-8.7 7.7-8.9 4.6-.2 7.9 2.6 8 6.5.1 4.8-3.6 8.3-8.3 8.4-4 .1-7-2-7.4-6zM7.9 13.200c-.2-2.7 1.7-4.9 4.3-5 2.5-.1 4.2 1.5 4.2 3.6 0 2.5-2 4.3-4.5 4.3-2.2 0-3.9-1-4-2.900zM11.4 12.200c.1-.7.6-1.1 1.2-1',
    notebook: 'M7 3.800h10.500c.8 0 1.5.7 1.5 1.500v13.400c0 .8-.7 1.5-1.5 1.500H7zM7 3.800v16.400M4.8 7.500H7M4.8 12H7M4.8 16.500H7M10.3 8.500h5.200M10.3 12h3.6',
    dials: 'M4 7.500h9M17.5 7.500H20M4 16.500h2.500M11 16.500h9M15.3 9.700a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.400zM8.7 18.700a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.400z',
    mic: 'M12 3.500a2.8 2.8 0 0 1 2.8 2.800v5a2.8 2.8 0 0 1-5.6 0v-5A2.8 2.8 0 0 1 12 3.500zM6.3 11a5.7 5.7 0 0 0 11.4 0M12 16.700v3.600M9 20.300h6',
    stop: 'M8 8h8v8H8z',
    send: 'M4.5 12h14M13 6.2 18.8 12 13 17.8',
    sound: 'M4.5 9.700v4.600h3l4 3.400V6.300l-4 3.400zM15 9.200a4 4 0 0 1 0 5.600M17.6 6.800a7.4 7.4 0 0 1 0 10.4',
    mute: 'M4.5 9.700v4.600h3l4 3.400V6.300l-4 3.400zM15.5 9.700l4.6 4.600M20.1 9.700l-4.6 4.6',
    pencil: 'M5 19l1-4L15.8 5.200a1.7 1.7 0 0 1 2.4 0l.6.600a1.7 1.7 0 0 1 0 2.400L9 18zM13.8 7.200l3 3',
    menu: 'M4.5 7.500h15M4.5 12h15M4.5 16.500h15',
    close: 'M6.5 6.500l11 11M17.5 6.500l-11 11',
    back: 'M14.5 6l-6 6 6 6',
    first: 'M17 6l-6 6 6 6M8 6v12',
    prev: 'M14.5 6l-6 6 6 6',
    next: 'M9.5 6l6 6-6 6',
    last: 'M7 6l6 6-6 6M16 6v12',
    tick: 'M5.5 12.500l4.2 4.200L18.5 7.5',
    flip: 'M7 4.500v13M7 17.500l-3-3M7 17.500l3-3M17 19.500v-13M17 6.500l-3 3M17 6.500l3 3',
  } as const;
  export type IconName = keyof typeof icons;
</script>

<script lang="ts">
  let { name, size = 24 }: { name: IconName; size?: number } = $props();
</script>

<svg viewBox="0 0 24 24" width={size} height={size} aria-hidden="true"><path d={icons[name]} /></svg>

<style>
  svg {
    flex: none;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.5;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
</style>
