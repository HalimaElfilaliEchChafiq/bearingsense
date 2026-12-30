import type { Timeline } from '@/lib/api';
import { linear, ticks, timeTicks } from '@/lib/scale';
import { duration } from '@/lib/format';

export interface Theme {
  sheet: string;
  rule: string;
  ruleStrong: string;
  muted: string;
  ink: string;
  accent: string;
  accentTint: string;
  degrading: string;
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
    degrading: token('--degrading'),
    critical: token('--critical'),
    fontUi: token('--font-ui'),
    fontData: token('--font-data'),
  };
}

export const GUTTER = { left: 62, right: 20, top: 30, bottom: 28 };
const GAP = 34;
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
  const usable = height - GUTTER.top - GUTTER.bottom - 2 * GAP;
  const spectrum = { top: GUTTER.top, height: usable * SHARE.spectrum };
  const health = { top: spectrum.top + spectrum.height + GAP, height: usable * SHARE.health };
  const life = { top: health.top + health.height + GAP, height: usable * SHARE.life };
  return { width, height, spectrum, health, life };
}

export interface Ranges {
  total: number;
  health: number;
  life: number;
}

/** Axis limits. The life axis covers the whole test, so it never moves during a replay. */
export function ranges(line: Timeline): Ranges {
  const total = (line.life_s.length - 1) * line.period_s;
  const peak = Math.max(...line.indicator, ...line.threshold);
  return { total, health: Math.exp(peak) * 1.05, life: total * 1.15 };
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

export function drawSheet(c: CanvasRenderingContext2D, box: Layout, scene: Scene, t: Theme): void {
  const { line, bounds, pen, image } = scene;
  const period = line.period_s;
  const right = box.width - GUTTER.right;
  const x = linear(0, bounds.total, GUTTER.left, right);
  const at = (window: number) => x(window * period);
  c.clearRect(0, 0, box.width, box.height);
  c.lineJoin = 'round';

  const title = (strip: Strip, text: string, unit: string) => {
    c.textAlign = 'left';
    c.textBaseline = 'alphabetic';
    c.fillStyle = t.ink;
    c.font = `600 13px ${t.fontUi}`;
    c.fillText(text, GUTTER.left, strip.top - 10);
    const width = c.measureText(text).width;
    c.fillStyle = t.muted;
    c.font = `400 12px ${t.fontUi}`;
    const start = GUTTER.left + width + 8;
    if (start + c.measureText(unit).width < right) c.fillText(unit, start, strip.top - 10);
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
  title(box.spectrum, 'Vibration by frequency', 'horizontal axis, darker is stronger');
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
  const healthY = linear(
    0, bounds.health, box.health.top + box.health.height, box.health.top,
  ); // prettier-ignore
  title(box.health, 'Vibration level', 'times its level at the start');
  for (const v of ticks(bounds.health, 3)) gridline(healthY(v), String(v));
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

  // Remaining life
  const lifeY = linear(0, bounds.life, box.life.top + box.life.height, box.life.top);
  title(box.life, 'Remaining life', 'estimate and band');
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
      c.strokeStyle = t.ink;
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

  // Time axis
  c.fillStyle = t.muted;
  c.font = `400 12px ${t.fontData}`;
  c.textBaseline = 'top';
  c.textAlign = 'center';
  const base = box.height - GUTTER.bottom + 8;
  for (const v of timeTicks(bounds.total)) c.fillText(v === 0 ? 'start' : duration(v), x(v), base);

  // Events
  const flag = (window: number | null | undefined, color: string, text: string, row: number) => {
    if (window === null || window === undefined || window > pen) return;
    const px = Math.round(at(window)) + 0.5;
    c.strokeStyle = color;
    c.lineWidth = 1.5;
    c.beginPath();
    c.moveTo(px, box.health.top - 4);
    c.lineTo(px, box.life.top + box.life.height);
    c.stroke();
    c.font = `600 12px ${t.fontUi}`;
    const width = c.measureText(text).width + 12;
    const left = px + width > right ? px - width : px;
    const top = box.health.top - 4 + row * 22;
    c.fillStyle = color;
    c.fillRect(left, top, width, 20);
    c.fillStyle = t.sheet;
    c.textAlign = 'left';
    c.textBaseline = 'middle';
    c.fillText(text, left + 6, top + 10.5);
  };
  flag(line.onset, t.ink, 'Wear detected', 0);
  flag(line.alert, t.critical, 'Alert', 1);

  // Pen
  const px = Math.round(at(pen)) + 0.5;
  c.strokeStyle = t.accent;
  c.lineWidth = 1;
  c.beginPath();
  c.moveTo(px, box.spectrum.top - 4);
  c.lineTo(px, box.life.top + box.life.height);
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
