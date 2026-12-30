import { token } from './api';

export type ServerEvent = { type: string; [key: string]: any };

/** Reconnecting WebSocket. Returns a function that closes it. */
export function connect(onEvent: (e: ServerEvent) => void, onOnline: (up: boolean) => void) {
  let socket: WebSocket;
  let timer: number | undefined;
  let closed = false;
  const open = () => {
    socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
    socket.onopen = () => socket.send(token);
    socket.onmessage = (m) => {
      onOnline(true);
      onEvent(JSON.parse(m.data));
    };
    socket.onclose = () => {
      if (closed) return;
      onOnline(false);
      timer = window.setTimeout(open, 2000);
    };
  };
  open();
  return () => {
    closed = true;
    window.clearTimeout(timer);
    socket.close();
  };
}
