import { useCallback, useEffect, useRef, useState } from 'react';
import { z } from 'zod';

const Frame = z.object({
  window: z.number().int().nonnegative(),
  playing: z.boolean(),
  low: z.array(z.number()),
  high: z.array(z.number()),
});
export type ReplayFrame = z.infer<typeof Frame>;
export type Connection = 'connecting' | 'live' | 'lost';

export interface Replay {
  frame: ReplayFrame | null;
  connection: Connection;
  play: () => void;
  pause: () => void;
  seek: (window: number) => void;
  setSpeed: (speed: number) => void;
}

const RETRY_MS = 1500;

/** Subscribes to the replay socket; the newest frame wins on every animation frame. */
export function useReplay(bearingId: string, start: number, speed: number): Replay {
  const socket = useRef<WebSocket | null>(null);
  const latest = useRef<ReplayFrame | null>(null);
  const position = useRef(start);
  const speedRef = useRef(speed);
  const [frame, setFrame] = useState<ReplayFrame | null>(null);
  const [connection, setConnection] = useState<Connection>('connecting');

  useEffect(() => {
    let closed = false;
    let retry = 0;
    let paint = 0;
    position.current = start;
    const connect = () => {
      const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const query = `start=${position.current}&speed=${speedRef.current}`;
      const next = new WebSocket(
        `${scheme}://${window.location.host}/api/replay/${encodeURIComponent(bearingId)}?${query}`,
      );
      socket.current = next;
      next.onopen = () => {
        setConnection('live');
      };
      next.onmessage = (event: MessageEvent<string>) => {
        const parsed = Frame.safeParse(JSON.parse(event.data));
        if (!parsed.success) return;
        latest.current = parsed.data;
        position.current = parsed.data.window;
        paint ||= requestAnimationFrame(() => {
          paint = 0;
          setFrame(latest.current);
        });
      };
      next.onclose = () => {
        if (closed) return;
        setConnection('lost');
        retry = window.setTimeout(connect, RETRY_MS);
      };
    };
    connect();
    return () => {
      closed = true;
      window.clearTimeout(retry);
      cancelAnimationFrame(paint);
      socket.current?.close();
    };
  }, [bearingId, start]);

  const send = useCallback((message: object) => {
    if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify(message));
  }, []);

  return {
    frame,
    connection,
    play: useCallback(() => {
      send({ type: 'play' });
    }, [send]),
    pause: useCallback(() => {
      send({ type: 'pause' });
    }, [send]),
    seek: useCallback(
      (value: number) => {
        send({ type: 'seek', value });
      },
      [send],
    ),
    setSpeed: useCallback(
      (value: number) => {
        speedRef.current = value;
        send({ type: 'speed', value });
      },
      [send],
    ),
  };
}
