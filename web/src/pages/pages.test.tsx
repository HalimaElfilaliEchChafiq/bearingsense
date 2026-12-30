import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apart, layout, ranges, tagLanes } from '@/charts/sheet';
import { api } from '@/lib/api';
import { report, row, timeline } from '@/stories/fixtures';
import { decodeSpectra, driversAt } from './Asset';
import { fallen, headline, sortRows } from './Fleet';
import { Lab, worstBearing } from './Lab';

const show = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Lab />
    </QueryClientProvider>,
  );

describe('fleet order', () => {
  const rows = [
    row({ bearing_id: 'A', stage: 'healthy', low_s: 10 }),
    row({ bearing_id: 'B', stage: 'critical', low_s: 900 }),
    row({ bearing_id: 'C', stage: 'critical', low_s: 60 }),
  ];
  it('puts the most urgent first', () => {
    expect(sortRows(rows, 'urgency', false).map((r) => r.bearing_id)).toEqual(['C', 'B', 'A']);
    expect(sortRows(rows, 'name', true).map((r) => r.bearing_id)).toEqual(['C', 'B', 'A']);
  });
  it('summarises only what exists', () => {
    expect(headline(rows)).toBe('2 to plan now, 1 without wear');
  });
});

describe('asset helpers', () => {
  it('never shows a sign computed after the pen', () => {
    const line = timeline();
    expect(driversAt(line, 9)[0]?.sign).toBe('Sign 1');
    expect(driversAt(line, 39)[0]?.sign).toBe('Sign 7');
    expect(driversAt({ ...line, drivers: [] }, 3)).toEqual([]);
  });
  it('decodes bytes and stacks the strips without overlap', () => {
    expect([...decodeSpectra(btoa('\u0000\u00ff'))]).toEqual([0, 255]);
    const box = layout(1000, 800);
    expect(box.spectrum.top + box.spectrum.height).toBeLessThan(box.health.top);
    expect(box.health.top + box.health.height).toBeLessThan(box.life.top);
  });
  it('never gives away the end of the test', () => {
    const line = timeline();
    const cut = (values: readonly number[]) => values.slice(0, 11);
    const shorter = {
      ...line,
      level_ratio: cut(line.level_ratio),
      threshold: cut(line.threshold),
      life_s: cut(line.life_s),
    };
    expect(ranges(line, 10, false)).toEqual(ranges(shorter, 10, false));
    expect(ranges(line, 39, false).total).toBeGreaterThan(39 * line.period_s);
  });
  it('keeps the event tags apart, inside the sheet', () => {
    expect(tagLanes(100, 90, 300, 40, 60, 1000)).toEqual([100, 300]);
    for (const [first, second] of [
      [200, 210],
      [62, 64],
      [960, 990],
    ] as const) {
      const [a, b] = tagLanes(first, 90, second, 40, 60, 1000);
      expect(a).toBeGreaterThanOrEqual(60);
      expect(b).toBeGreaterThanOrEqual(a + 90);
      expect(b + 40).toBeLessThanOrEqual(1000);
    }
  });
  it('separates labels that would overlap', () => {
    expect(apart(10, 50)).toEqual([10, 50]);
    const [a, b] = apart(20, 22);
    expect(b - a).toBe(16);
    const [c, d] = apart(22, 20);
    expect(c - d).toBe(16);
  });
  it('mentions a fall in vibration only when it is clear', () => {
    expect(fallen(row({ stage: 'critical', trend: [1, 3], level_ratio: 0.7 }))).toBe(true);
    expect(fallen(row({ stage: 'critical', trend: [1, 1.1], level_ratio: 1 }))).toBe(false);
    expect(fallen(row({ stage: 'healthy', trend: [1, 3], level_ratio: 0.7 }))).toBe(false);
  });
});

describe('model lab', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('opens on the worst bearing and explains the chosen one', async () => {
    vi.spyOn(api, 'report').mockResolvedValue(report());
    show();
    expect(await screen.findByRole('status')).toHaveTextContent('Bearing 2-7 had 10 min left');
    await userEvent.click(screen.getByRole('button', { name: 'Bearing 1-6' }));
    expect(screen.getByRole('status')).toHaveTextContent('Bearing 1-6 had 24 min left');
  });

  it('draws each sign in proportion', async () => {
    vi.spyOn(api, 'report').mockResolvedValue(report());
    show();
    const section = await screen.findByRole('region', { name: 'Signs the model relies on' });
    const bars = within(section)
      .getAllByRole('listitem')
      .map((item) => item.querySelector<HTMLElement>('[aria-hidden] > span')?.style.width);
    expect(bars).toEqual(['60%', '30%']);
  });

  it('marks an error that goes beyond the axis', async () => {
    vi.spyOn(api, 'report').mockResolvedValue(report());
    const { container } = show();
    await screen.findByRole('status');
    expect(container.querySelectorAll('[data-cut="true"]')).toHaveLength(1);
  });

  it('says so when the bearings are synthetic', async () => {
    vi.spyOn(api, 'report').mockResolvedValue({ ...report(), origin: 'synthetic', test: null });
    show();
    expect(await screen.findByText('These bearings are synthetic')).toBeVisible();
    expect(screen.queryByText('Official challenge score')).toBeNull();
  });

  it('offers a retry after a failure', async () => {
    const call = vi.spyOn(api, 'report').mockRejectedValue(new Error('x'));
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'Try again' }));
    expect(call).toHaveBeenCalledTimes(2);
  });

  it('finds the largest error in either direction', () => {
    const { test } = report();
    if (!test) throw new Error('fixture without results');
    expect(worstBearing(test)).toBe('Bearing2_7');
    expect(worstBearing({ ...test, bearings: [] })).toBe('');
  });
});
