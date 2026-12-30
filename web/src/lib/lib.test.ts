import { describe, expect, it, vi } from 'vitest';
import { report, testBearing } from '@/stories/fixtures';
import { api, ApiError } from './api';
import { bearingName, clock, duration, percent } from './format';
import { explainMiss, reportSchema } from './report';
import { linear, quantile, ticks, timeTicks } from './scale';

describe('format', () => {
  it.each([
    [0, 'under 1 min'],
    [59 * 60, '59 min'],
    [3600, '1 h'],
    [3600 + 300, '1 h 05 min'],
  ])('writes %i seconds as %s', (seconds, text) => {
    expect(duration(seconds)).toBe(text);
  });
  it('writes clocks, names and shares', () => {
    expect(clock(12_010)).toBe('3:20:10');
    expect(clock(-5)).toBe('0:00:00');
    expect(bearingName('Bearing2_3')).toBe('Bearing 2-3');
    expect(percent(0.587)).toBe('59 %');
  });
});

describe('scale', () => {
  it('inverts itself', () => {
    const x = linear(0, 200, 60, 460);
    expect(x.invert(x(37))).toBeCloseTo(37);
  });
  it('keeps ticks round and inside the axis', () => {
    expect(ticks(23)).toEqual([0, 10, 20]);
    expect(ticks(0)).toEqual([0]);
    expect(timeTicks(7200).at(-1)).toBeLessThanOrEqual(7200);
  });
  it('takes quantiles of unsorted values', () => {
    expect(quantile([3, 1, 2], 0.5)).toBe(2);
    expect(quantile([], 0.5)).toBe(0);
  });
});

describe('report', () => {
  it('accepts real and synthetic reports and rejects a damaged one', () => {
    expect(reportSchema.parse(report()).test?.bearings).toHaveLength(2);
    expect(reportSchema.parse({ ...report(), origin: 'synthetic', test: {} }).test).toBeNull();
    expect(reportSchema.safeParse({ ...report(), test: { bearings: [] } }).success).toBe(false);
  });
  it('explains a miss from the measurements only', () => {
    expect(explainMiss(testBearing())).toMatch(/more time than there was.*no sign of wear/);
    expect(explainMiss(testBearing({ error_percent: 89, onset: 20 }))).toMatch(
      /too soon.*already been detected/,
    );
    expect(explainMiss(testBearing({ onset: null }))).toMatch(/ever detected/);
  });
});

describe('api', () => {
  const answer = (body: unknown, status = 200) =>
    vi.stubGlobal('fetch', () => Promise.resolve(new Response(JSON.stringify(body), { status })));

  it('passes on what the service says', async () => {
    answer({ detail: 'No evaluation report.' }, 404);
    await expect(api.report()).rejects.toEqual(new ApiError(404, 'No evaluation report.'));
    answer({ detail: [{ loc: ['window'] }] }, 422);
    await expect(api.fleet()).rejects.toThrow('refused the request');
  });
  it('says when the service is not running', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('failed')));
    await expect(api.health()).rejects.toThrow('did not answer');
  });
});
