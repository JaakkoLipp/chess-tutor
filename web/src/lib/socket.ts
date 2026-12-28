import type { Connect, ServerMessage } from './protocol';
import { typeset } from './typeset';

/** The WebSocket to our own server. Comes back by itself after a restart or a sleeping laptop, without a fuss. */
export const socket: Connect = (events) => {
  let ws: WebSocket;
  let tries = 0;
  let closed = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function open() {
    clearTimeout(timer);
    ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
    ws.onopen = () => {
      tries = 0;
      ws.send(JSON.stringify({ t: 'hello', zone: Intl.DateTimeFormat().resolvedOptions().timeZone }));
      events.online(true);
    };
    ws.onmessage = (e) => events.message(JSON.parse(e.data, typeset) as ServerMessage);
    ws.onclose = () => {
      if (closed) return;
      events.online(false);
      timer = setTimeout(open, Math.min(8000, 400 * 1.7 ** tries++));
    };
  }

  // Waking the laptop or opening the tab again should not have to wait for the next try.
  const wake = () => {
    if (!document.hidden && ws.readyState === WebSocket.CLOSED) open();
  };
  document.addEventListener('visibilitychange', wake);
  window.addEventListener('online', wake);
  open();

  return {
    send(msg) {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
    },
    close() {
      closed = true;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', wake);
      window.removeEventListener('online', wake);
      ws.close();
    },
  };
};
