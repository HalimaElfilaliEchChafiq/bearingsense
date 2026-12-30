import type { FleetRow, Timeline } from '@/lib/api';
import type { Report, TestBearing } from '@/lib/report';

export const row = (changes: Partial<FleetRow> = {}): FleetRow => ({
  bearing_id: 'Bearing1_3',
  condition_id: 1,
  speed_rpm: 1800,
  load_n: 4000,
  now: 1801,
  length: 2374,
  stage: 'degrading',
  life_s: 2717,
  low_s: 231,
  high_s: 8617,
  level_ratio: 3.9,
  trend: [1, 1, 1.1, 1.4, 2.2, 3.9],
  drivers: [
    { sign: 'Vibration level', direction: 'shorter', share: 0.41 },
    { sign: 'Running time', direction: 'longer', share: 0.22 },
    { sign: 'Impulses', direction: 'shorter', share: 0.12 },
  ],
  last_event: { window: 1499, kind: 'wear', text: 'Wear detected' },
  ...changes,
});

export function timeline(length = 40): Timeline {
  const steps = Array.from({ length }, (_, i) => i);
  const life = steps.map((i) => (length - 1 - i) * 10);
  return {
    bearing_id: 'Bearing1_3',
    condition_id: 1,
    speed_rpm: 1800,
    load_n: 4000,
    period_s: 10,
    level_ratio: steps.map((i) => 1 + i / 20),
    indicator: steps.map((i) => Math.log(1 + i / 20)),
    threshold: steps.map(() => 0.3),
    kurtosis: steps.map(() => 0),
    rms_g: steps.map(() => 0.5),
    life_s: life,
    low_s: life.map((v) => v / 2),
    high_s: life.map((v) => v * 2),
    stage: steps.map((i) => (i < 20 ? 'healthy' : i < 30 ? 'degrading' : 'critical')),
    drivers: Array.from({ length: 8 }, (_, i) => [
      { sign: `Sign ${i}`, direction: 'shorter', share: 0.5 },
    ]),
    driver_stride: 5,
    onset: 20,
    alert: 30,
    actual_s: life,
  };
}

export const testBearing = (changes: Partial<TestBearing> = {}): TestBearing => ({
  bearing_id: 'Bearing2_7',
  actual_s: 580,
  predicted_s: 7396,
  low_s: 5131,
  high_s: 120070,
  error_percent: -1175,
  accuracy: 0,
  covered: false,
  life_s: 2290,
  onset: 228,
  warning: 'missed',
  warning_fixed_limit: 'late',
  ...changes,
});

const outcomes = { useful: 1, early: 0, late: 1, missed: 0 };

export const report = (): Report => ({
  origin: 'pronostia',
  generated_at: '2026-12-30T16:48:04+00:00',
  commit: 'e027661',
  protocol: 'Every choice was made on the learning bearings.',
  final: { name: 'catboost_pair', label: 'CatBoost, both targets' },
  models: [
    {
      name: 'catboost_pair',
      label: 'CatBoost, both targets',
      baseline: false,
      learning: {
        score_mean: 0.29,
        score_std: 0.19,
        rmse_mean: 0.13,
        rmse_std: 0.1,
        log_error_mean: 0.65,
        coverage_mean: 0.81,
        warnings: { product: outcomes, fixed_limit: outcomes },
      },
    },
  ],
  test: {
    models: {
      catboost_pair: {
        label: 'CatBoost, both targets',
        baseline: false,
        score: 0.1,
        score_low: 0.02,
        score_high: 0.19,
        median_absolute_error_percent: 89,
      },
      mean_life: {
        label: 'Average life',
        baseline: true,
        score: 0.02,
        score_low: 0.01,
        score_high: 0.03,
        median_absolute_error_percent: 100,
      },
    },
    bearings: [
      testBearing(),
      testBearing({
        bearing_id: 'Bearing1_6',
        actual_s: 1460,
        predicted_s: 1115,
        low_s: 95,
        high_s: 3537,
        error_percent: 24,
        accuracy: 0.44,
        covered: true,
        life_s: 24470,
        onset: 1639,
        warning: 'useful',
      }),
    ],
    rmse_life_fraction: 0.4,
    coverage: {
      nominal: 0.9,
      measured: 0.59,
      low: 0.38,
      high: 0.78,
      per_bearing: { Bearing2_7: 0, Bearing1_6: 1 },
      curve: [
        { nominal: 0.5, measured: 0.42 },
        { nominal: 0.9, measured: 0.59 },
      ],
      at_cut: { inside: 1, total: 2, low: 0.01, high: 0.99 },
    },
    warnings: { product: outcomes, fixed_limit: outcomes },
    importance: [
      { sign: 'Speed and load', share: 0.6 },
      { sign: 'Vibration level', share: 0.3 },
    ],
  },
});
