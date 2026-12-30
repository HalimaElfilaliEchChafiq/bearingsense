export interface Scale {
  (value: number): number;
  invert: (pixel: number) => number;
}

export function linear(d0: number, d1: number, r0: number, r1: number): Scale {
  const span = d1 - d0 || 1;
  const map = (value: number) => r0 + ((value - d0) / span) * (r1 - r0);
  return Object.assign(map, { invert: (p: number) => d0 + ((p - r0) / (r1 - r0 || 1)) * span });
}

/** Round tick values covering [0, max]. */
export function ticks(max: number, count = 4): number[] {
  if (!(max > 0)) return [0];
  const raw = max / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = 0; v <= max * 1.0001; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}

/** Hour or minute ticks for a duration axis, in seconds. */
export function timeTicks(total: number, count = 7): number[] {
  const steps = [300, 600, 900, 1800, 3600, 7200, 10800, 14400];
  const step = steps.find((s) => total / s <= count) ?? 21600;
  const out: number[] = [];
  for (let t = 0; t <= total; t += step) out.push(t);
  return out;
}

export function quantile(values: readonly number[], q: number): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))] ?? 0;
}
