import { z } from 'zod';
import { PERIOD_S } from './format';

const share = z.number().min(0).max(1);
const outcomes = z.object({
  useful: z.number(),
  early: z.number(),
  late: z.number(),
  missed: z.number(),
});

const learning = z.object({
  score_mean: z.number(),
  score_std: z.number(),
  rmse_mean: z.number(),
  rmse_std: z.number(),
  log_error_mean: z.number(),
  coverage_mean: share,
  warnings: z.object({ product: outcomes, fixed_limit: outcomes }),
});

const testModel = z.object({
  label: z.string(),
  baseline: z.boolean(),
  score: z.number(),
  score_low: z.number(),
  score_high: z.number(),
  median_absolute_error_percent: z.number(),
});

const testBearing = z.object({
  bearing_id: z.string(),
  actual_s: z.number(),
  predicted_s: z.number(),
  low_s: z.number(),
  high_s: z.number(),
  error_percent: z.number(),
  accuracy: share,
  covered: z.boolean(),
  life_s: z.number(),
  onset: z.number().nullable(),
  warning: z.enum(['useful', 'early', 'late', 'missed']),
  warning_fixed_limit: z.enum(['useful', 'early', 'late', 'missed']),
});

const test = z.object({
  models: z.record(z.string(), testModel),
  bearings: z.array(testBearing),
  rmse_life_fraction: z.number(),
  coverage: z.object({
    nominal: share,
    measured: share,
    low: share,
    high: share,
    per_bearing: z.record(z.string(), share),
    curve: z.array(z.object({ nominal: share, measured: share })),
    at_cut: z.object({ inside: z.number(), total: z.number(), low: share, high: share }),
  }),
  warnings: z.object({ product: outcomes, fixed_limit: outcomes }),
  importance: z.array(z.object({ sign: z.string(), share })),
});

export const reportSchema = z.object({
  origin: z.enum(['pronostia', 'synthetic']),
  generated_at: z.string(),
  commit: z.string(),
  protocol: z.string(),
  final: z.object({ name: z.string(), label: z.string() }),
  models: z.array(
    z.object({ name: z.string(), label: z.string(), baseline: z.boolean(), learning }),
  ),
  /** Empty when the bearings are synthetic. */
  test: z.union([test, z.strictObject({}).transform(() => null)]),
});

export type Report = z.infer<typeof reportSchema>;
export type TestResults = z.infer<typeof test>;
export type TestBearing = z.infer<typeof testBearing>;

/** Why a prediction missed, stated only from what was measured. */
export function explainMiss(bearing: TestBearing): string {
  const late = bearing.error_percent < 0;
  const direction = late
    ? 'It promised more time than there was.'
    : 'It asked for a replacement too soon.';
  const wear =
    bearing.onset === null
      ? 'No sign of wear was ever detected.'
      : bearing.onset * PERIOD_S > bearing.life_s - bearing.actual_s
        ? 'At the moment of the question, no sign of wear had been detected yet.'
        : 'Wear had already been detected at the moment of the question.';
  return `${direction} ${wear}`;
}
