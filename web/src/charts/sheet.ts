import type { Timeline } from '@/lib/api';
import { linear, timeTicks } from '@/lib/scale';
import { duration } from '@/lib/format';

export interface Theme {
  sheet: string;
  rule: string;
  ruleStrong: string;
  muted: string;
  ink: string;
  accent: string;
  accentTint: string;
  accentInk: string;
  degrading: string;
  degradingInk: string;
  critical: string;
  fontUi: string;
  fontData: string;
}

export function readTheme(): Theme {
  const style = getComputedStyle(document.documentElement);
  const token = (name: string) => style.getPropertyValue(name).trim();
  return {
    sheet: token('--sheet'),
    rule: token('--rule'),
    ruleStrong: token('--rule-strong'),
    muted: token('--muted'),
    ink: token('--ink'),
    accent: token('--accent'),
    accentTint: token('--accent-tint'),
    accentInk: token('--accent-ink'),
    degrading: token('--degrading'),
    degradingInk: token('--degrading-ink'),
    critical: token('--critical'),
    fontUi: token('--font-ui'),
    fontData: token('--font-data'),
  };
}

export const GUTTER = { left: 62, right: 20, top: 30, bottom: 28 };
const GAP = 34;
/** Room for the event tags between the title of the level strip and its plot. */
const EVENT_LANE = 24;
const MIN_LEVEL = 0.5;
const MIN_LABEL_ROOM = 90;
const LEVELS = [1, 2, 5, 10, 20, 50] as const;
const SHARE = { spectrum: 0.27, health: 0.3, life: 0.43 };

export interface Strip {
  top: number;
  height: number;
}
export interface Layout {
  width: number;
  height: number;
  spectrum: Strip;
  health: Strip;
  life: Strip;
}

export function layout(width: number, height: number): Layout {
  const usable = height - GUTTER.top - GUTTER.bottom - 2 * GAP - EVENT_LANE;
  const spectrum = { top: GUTTER.top, height: usable * SHARE.spectrum };
  const health = {
    top: spectrum.top + spectrum.height + GAP + EVENT_LANE,
    height: usable * SHARE.health,
  };
  const life = { top: health.top + health.height + GAP, height: usable * SHARE.life };
  return { width, height, spectrum, health, life };
}

export interface Ranges {
  total: number;
  floor: number;
  health: number;
  life: number;
}

const HOUR = 3600;
const HORIZONS = [0.5, 1, 2, 3, 4, 6, 8, 10, 12, 16, 24, 48].map((hours) => hours * HOUR);
const LEVEL_LIMITS = [5, 10, 20, 50, 100] as const;
const LIFE_LIMITS = [1, 2, 4, 8, 12, 24, 48].map((hours) => hours * HOUR);
const PEN_REACH = 0.8;

const firstAbove = (limits: readonly number[], value: number): number =>
  limits.find((limit) => limit >= value) ?? value;

/**
 * Axis limits known at the pen. They grow in steps with what has been seen, so the sheet never
 * shows how long the bearing will last.
 */
export function ranges(line: Timeline, pen: number, showActual: boolean): Ranges {
  const total = firstAbove(HORIZONS, (pen * line.period_s) / PEN_REACH);
  let [peak, life, lowest] = [0, 0, MIN_LEVEL];
  for (let i = 0; i <= pen; i++) {
    const level = line.level_ratio[i] ?? 1;
    peak = Math.max(peak, level, Math.exp(line.threshold[i] ?? 0));
    lowest = Math.min(lowest, level);
    life = Math.max(life, line.life_s[i] ?? 0);
  }
  if (showActual) life = Math.max(life, line.actual_s?.[0] ?? 0);
  return {
    total,
    floor: lowest,
    health: firstAbove(LEVEL_LIMITS, peak * 1.1) * 1.1,
    life: firstAbove(LIFE_LIMITS, life * 1.1),
  };
}

type Rgb = [number, number, number];

function parseHex(hex: string): Rgb {
  const n = Number.parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function mix(a: Rgb, b: Rgb, t: number): Rgb {
  return [0, 1, 2].map((i) => (a[i] ?? 0) + ((b[i] ?? 0) - (a[i] ?? 0)) * t) as Rgb;
}

/** Paint the spectrogram once: one pixel per window and band, low frequencies at the bottom. */
export function spectrogramImage(
  spectra: Uint8Array,
  bands: number,
  theme: Theme,
): HTMLCanvasElement {
  const windows = spectra.length / bands;
  const canvas = document.createElement('canvas');
  canvas.width = windows;
  canvas.height = bands;
  const context = canvas.getContext('2d');
  if (!context) return canvas;
  const image = context.createImageData(windows, bands);
  const [paper, blue, ink] = [parseHex(theme.sheet), parseHex(theme.accent), parseHex(theme.ink)];
  const ramp = Array.from({ length: 256 }, (_, i) => {
    const t = (i / 255) ** 1.25;
    return t < 0.65 ? mix(paper, blue, t / 0.65) : mix(blue, ink, (t - 0.65) / 0.35);
  });
  for (let w = 0; w < windows; w++) {
    for (let b = 0; b < bands; b++) {
      const color = ramp[spectra[w * bands + b] ?? 0] ?? paper;
      const at = ((bands - 1 - b) * windows + w) * 4;
      image.data[at] = color[0];
      image.data[at + 1] = color[1];
      image.data[at + 2] = color[2];
      image.data[at + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
  return canvas;
}

export interface Scene {
  line: Timeline;
  image: HTMLCanvasElement;
  bounds: Ranges;
  pen: number;
  showActual: boolean;
  hover: number | null;
}

/** Move two label positions apart when they would overlap, keeping their order. */
export function apart(a: number, b: number, distance = 16): [number, number] {
  const missing = distance - Math.abs(a - b);
  if (missing <= 0) return [a, b];
  const shift = (a <= b ? -missing : missing) / 2;
  return [a + shift, b - shift];
}

/**
 * Left edges of two event tags in one lane. Each starts at its own line; when they would touch,
 * the first one moves to the left of its line, and the second one follows when there is no room.
 */
export function tagLanes(
  first: number,
  firstWidth: number,
  second: number,
  secondWidth: number,
  start: number,
  end: number,
): [number, number] {
  const space = 4;
  const after = Math.min(second, end - secondWidth);
  if (first + firstWidth + space <= after) return [first, after];
  const before = Math.max(Math.min(first, after - space) - firstWidth, start);
  return [before, Math.max(after, before + firstWidth + space)];
}

export function drawSheet(c: CanvasRenderingContext2D, box: Layout, scene: Scene, t: Theme): void {
  const { line, bounds, pen, image } = scene;
  const period = line.period_s;
  const right = box.width - GUTTER.right;
  const x = linear(0, bounds.total, GUTTER.left, right);
  const at = (window: number) => x(window * period);
  c.clearRect(0, 0, box.width, box.height);
  c.lineJoin = 'round';

  const title = (strip: Strip, text: string, units: readonly string[], lift = 0) => {
    const y = strip.top - 10 - lift;
    c.textAlign = 'left';
    c.textBaseline = 'alphabetic';
    c.fillStyle = t.ink;
    c.font = `600 13px ${t.fontUi}`;
    c.fillText(text, GUTTER.left, y);
    const width = c.measureText(text).width;
    c.fillStyle = t.muted;
    c.font = `400 12px ${t.fontUi}`;
    const start = GUTTER.left + width + 8;
    const unit = units.find((u) => start + c.measureText(u).width < right);
    if (unit) c.fillText(unit, start, y);
  };
  const gridline = (y: number, label: string) => {
    c.strokeStyle = t.rule;
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(GUTTER.left, Math.round(y) + 0.5);
    c.lineTo(right, Math.round(y) + 0.5);
    c.stroke();
    c.fillStyle = t.muted;
    c.font = `400 12px ${t.fontData}`;
    c.textAlign = 'right';
    c.textBaseline = 'middle';
    c.fillText(label, GUTTER.left - 8, y);
  };
  const trace = (values: readonly number[], from: number, y: (v: number) => number) => {
    c.beginPath();
    for (let i = from; i <= pen; i++) {
      const px = at(i);
      const py = y(values[i] ?? 0);
      if (i === from) c.moveTo(px, py);
      else c.lineTo(px, py);
    }
  };

  const clip = (strip: Strip, draw: () => void) => {
    c.save();
    c.beginPath();
    c.rect(GUTTER.left, strip.top, right - GUTTER.left, strip.height);
    c.clip();
    draw();
    c.restore();
  };

  // Spectrogram
  title(box.spectrum, 'Vibration by frequency', [
    'horizontal sensor, darker is stronger',
    'darker is stronger',
  ]);
  c.strokeStyle = t.rule;
  c.strokeRect(GUTTER.left + 0.5, box.spectrum.top + 0.5, right - GUTTER.left, box.spectrum.height);
  const seen = pen + 1;
  c.imageSmoothingEnabled = true;
  c.drawImage(
    image, 0, 0, seen, image.height,
    GUTTER.left, box.spectrum.top, Math.max(at(pen) - GUTTER.left, 1), box.spectrum.height,
  ); // prettier-ignore
  const logY = linear(
    Math.log(20), Math.log(12800), box.spectrum.top + box.spectrum.height, box.spectrum.top,
  ); // prettier-ignore
  c.fillStyle = t.muted;
  c.font = `400 12px ${t.fontData}`;
  c.textAlign = 'right';
  c.textBaseline = 'middle';
  for (const [hz, label] of [
    [100, '100 Hz'],
    [1000, '1 kHz'],
    [10000, '10 kHz'],
  ] as const) {
    c.fillText(label, GUTTER.left - 8, logY(Math.log(hz)));
  }

  // Health
  const logLevel = linear(
    Math.log(bounds.floor), Math.log(bounds.health), box.health.top + box.health.height, box.health.top,
  ); // prettier-ignore
  const healthY = (level: number) => logLevel(Math.log(Math.max(level, bounds.floor)));
  title(
    box.health,
    'Vibration level',
    ['compared with the start, dashed line is the wear limit', 'dashed: wear limit'],
    EVENT_LANE,
  );
  for (const v of LEVELS) if (v <= bounds.health) gridline(healthY(v), `${v}×`);
  clip(box.health, () => {
    trace(line.threshold.map(Math.exp), 0, healthY);
    c.setLineDash([5, 4]);
    c.strokeStyle = t.degrading;
    c.lineWidth = 1.5;
    c.stroke();
    c.setLineDash([]);
    trace(line.level_ratio, 0, healthY);
    c.strokeStyle = t.ink;
    c.lineWidth = 2;
    c.stroke();
  });
  const room = right - at(pen);
  const label = (text: string, y: number, color: string) => {
    if (room < MIN_LABEL_ROOM) return;
    c.fillStyle = color;
    c.font = `600 12px ${t.fontUi}`;
    c.textAlign = 'left';
    c.textBaseline = 'middle';
    c.fillText(text, at(pen) + 10, y);
  };
  const limit = healthY(Math.exp(line.threshold[pen] ?? 0));
  const level = healthY(line.level_ratio[pen] ?? 0);
  const [limitY, levelY] = apart(limit, level);
  label('Wear limit', limitY, t.degradingInk);
  label('Level now', levelY, t.ink);

  // Remaining life
  const lifeY = linear(0, bounds.life, box.life.top + box.life.height, box.life.top);
  title(box.life, 'Remaining life', [
    'estimate and band, rough until wear is detected',
    'estimate and band',
  ]);
  for (const v of timeTicks(bounds.life, 4)) gridline(lifeY(v), v === 0 ? '0' : duration(v));
  clip(box.life, () => {
    const begin = line.onset;
    const area = (from: number, to: number, alpha: number) => {
      if (to <= from) return;
      c.beginPath();
      for (let i = from; i <= to; i++) c.lineTo(at(i), lifeY(line.high_s[i] ?? 0));
      for (let i = to; i >= from; i--) c.lineTo(at(i), lifeY(line.low_s[i] ?? 0));
      c.closePath();
      c.globalAlpha = alpha;
      c.fillStyle = t.accentTint;
      c.fill();
      c.globalAlpha = 1;
    };
    const split = begin === null ? pen : Math.min(begin, pen);
    area(0, split, 0.45);
    if (begin !== null && pen > begin) area(begin, pen, 1);
    if (scene.showActual && line.actual_s) {
      trace(line.actual_s, 0, lifeY);
      c.strokeStyle = t.muted;
      c.lineWidth = 1.25;
      c.stroke();
    }
    trace(line.life_s, 0, lifeY);
    c.globalAlpha = 0.45;
    c.strokeStyle = t.accent;
    c.lineWidth = 1.5;
    c.stroke();
    c.globalAlpha = 1;
    if (begin !== null && pen > begin) {
      trace(line.life_s, begin, lifeY);
      c.lineWidth = 2.5;
      c.stroke();
    }
  });

  const estimateY = Math.max(lifeY(line.life_s[pen] ?? 0), box.life.top + 8);
  const actual = scene.showActual ? line.actual_s?.[pen] : undefined;
  if (actual === undefined) label('Estimate', estimateY, t.accent);
  else {
    const [a, b] = apart(estimateY, lifeY(actual));
    // Near the end both values are close to zero: keep the names above the hours of the axis.
    const lift = Math.max(0, Math.max(a, b) + 8 - (box.life.top + box.life.height));
    label('Estimate', a - lift, t.accent);
    label('True life left', b - lift, t.muted);
  }
  const early = Math.min(Math.floor(pen / 2), line.onset ?? pen);
  const reach = `Band continues up to ${duration(line.high_s[early] ?? 0)}`;
  c.font = `400 12px ${t.fontUi}`;
  const free = at(Math.min(line.onset ?? pen, pen)) - GUTTER.left - 16;
  if ((line.high_s[early] ?? 0) > bounds.life && c.measureText(reach).width < free) {
    c.fillStyle = t.accentInk;
    c.font = `400 12px ${t.fontUi}`;
    c.textAlign = 'left';
    c.textBaseline = 'top';
    c.fillText(reach, GUTTER.left + 8, box.life.top + 8);
  }

  // Time axis
  c.fillStyle = t.muted;
  c.font = `400 12px ${t.fontData}`;
  c.textBaseline = 'top';
  c.textAlign = 'center';
  const base = box.height - GUTTER.bottom + 8;
  for (const v of timeTicks(bounds.total)) c.fillText(v === 0 ? 'start' : duration(v), x(v), base);

  // Events: tags stay in their own lane, so they never cover a signal.
  c.font = `600 12px ${t.fontUi}`;
  const tagWidth = (text: string) => c.measureText(text).width + 12;
  const flag = (window: number, color: string, text: string, left: number) => {
    const px = Math.round(at(window)) + 0.5;
    c.strokeStyle = color;
    c.lineWidth = 1.5;
    c.beginPath();
    c.moveTo(px, box.health.top - 6);
    c.lineTo(px, box.health.top + box.health.height);
    c.moveTo(px, box.life.top);
    c.lineTo(px, box.life.top + box.life.height);
    c.stroke();
    c.font = `600 12px ${t.fontUi}`;
    const top = box.health.top - EVENT_LANE;
    c.fillStyle = color;
    c.fillRect(left, top, tagWidth(text), 20);
    c.fillStyle = t.sheet;
    c.textAlign = 'left';
    c.textBaseline = 'middle';
    c.fillText(text, left + 6, top + 10.5);
  };
  const [onset, alert] = [line.onset ?? Infinity, line.alert ?? Infinity];
  const [wear, plan] = [tagWidth('Wear detected'), tagWidth('Alert')];
  const [wearLeft, planLeft] = tagLanes(at(onset), wear, at(alert), plan, GUTTER.left, right);
  if (onset <= pen)
    flag(
      onset,
      t.ink,
      'Wear detected',
      alert <= pen ? wearLeft : Math.min(at(onset), right - wear),
    );
  if (alert <= pen) flag(alert, t.critical, 'Alert', planLeft);

  // Pen
  const px = Math.round(at(pen)) + 0.5;
  c.strokeStyle = t.accent;
  c.lineWidth = 1;
  c.beginPath();
  for (const strip of [box.spectrum, box.health, box.life]) {
    c.moveTo(px, strip.top);
    c.lineTo(px, strip.top + strip.height);
  }
  c.stroke();
  const dot = (y: number, color: string) => {
    c.beginPath();
    c.arc(px, y, 4, 0, Math.PI * 2);
    c.fillStyle = color;
    c.fill();
    c.strokeStyle = t.sheet;
    c.lineWidth = 2;
    c.stroke();
  };
  dot(healthY(line.level_ratio[pen] ?? 0), t.ink);
  const life = lifeY(line.life_s[pen] ?? 0);
  if (life >= box.life.top) dot(life, t.accent);

  if (scene.hover !== null && scene.hover <= pen) {
    const hx = Math.round(at(scene.hover)) + 0.5;
    c.strokeStyle = t.ruleStrong;
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(hx, box.spectrum.top);
    c.lineTo(hx, box.life.top + box.life.height);
    c.stroke();
  }
}
