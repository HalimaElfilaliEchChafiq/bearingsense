import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { useReplay } from './replay';

class FakeSocket {
  static readonly OPEN = 1;
  static all: FakeSocket[] = [];
  readyState = 1;
  sent: string[] = [];
  onopen?: () => void;
  onclose?: () => void;
  onmessage?: (event: { data: string }) => void;
  readonly url: string;
  constructor(url: string) {
    this.url = url;
    FakeSocket.all.push(this);
  }
  send(text: string) {
    this.sent.push(text);
  }
  close() {
    this.readyState = 3;
  }
}
const newest = () => {
  const socket = FakeSocket.all.at(-1);
  if (!socket) throw new Error('no socket');
  return socket;
};
const frame = (window: number) => ({
  data: JSON.stringify({ window, playing: true, low: [0], high: [1] }),
});

beforeEach(() => {
  FakeSocket.all = [];
  vi.useFakeTimers();
  vi.stubGlobal('WebSocket', FakeSocket);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('shows the newest frame and ignores damaged ones', () => {
  const { result } = renderHook(() => useReplay('Bearing1_3', 5, 600));
  act(() => {
    newest().onopen?.();
    newest().onmessage?.(frame(6));
    newest().onmessage?.({ data: '{"window":"bad"}' });
    newest().onmessage?.(frame(7));
    vi.advanceTimersByTime(20);
  });
  expect(result.current.connection).toBe('live');
  expect(result.current.frame?.window).toBe(7);
});

it('sends commands and reconnects where it stopped', () => {
  const { result, unmount } = renderHook(() => useReplay('Bearing1_3', 5, 600));
  act(() => {
    newest().onmessage?.(frame(42));
    result.current.play();
    result.current.pause();
    result.current.seek(3);
    result.current.setSpeed(1200);
  });
  expect(newest().sent.map((text) => (JSON.parse(text) as { type: string }).type)).toEqual([
    'play',
    'pause',
    'seek',
    'speed',
  ]);
  act(() => {
    newest().onclose?.();
  });
  expect(result.current.connection).toBe('lost');
  act(() => {
    vi.advanceTimersByTime(1600);
  });
  expect(newest().url).toContain('start=42&speed=1200');
  unmount();
  expect(newest().readyState).toBe(3);
});
