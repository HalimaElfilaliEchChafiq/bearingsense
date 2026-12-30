import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import type { Timeline } from '@/lib/api';
import { clock, duration, times } from '@/lib/format';
import { linear } from '@/lib/scale';
import { drawSheet, GUTTER, layout, ranges, readTheme, spectrogramImage } from './sheet';
import styles from './StripSheet.module.css';

interface Props {
  line: Timeline;
  spectra: Uint8Array;
  bands: number;
  pen: number;
  showActual: boolean;
  onSeek: (window: number) => void;
}

/** One sheet of paper: every signal of the bearing on the same time axis, under one pen. */
export function StripSheet({ line, spectra, bands, pen, showActual, onSeek }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [hover, setHover] = useState<number | null>(null);
  const theme = useMemo(() => readTheme(), []);
  const image = useMemo(() => spectrogramImage(spectra, bands, theme), [spectra, bands, theme]);
  const bounds = useMemo(() => ranges(line, pen, showActual), [line, pen, showActual]);
  const period = line.period_s;

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setSize({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, []);

  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext('2d');
    if (!element || !context || size.width === 0) return;
    const ratio = window.devicePixelRatio || 1;
    const [width, height] = [Math.round(size.width * ratio), Math.round(size.height * ratio)];
    if (element.width !== width || element.height !== height) {
      element.width = width;
      element.height = height;
    }
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    const scene = { line, image, bounds, pen, showActual, hover };
    drawSheet(context, layout(size.width, size.height), scene, theme);
  }, [line, image, bounds, pen, showActual, hover, size, theme]);

  const windowAt = (event: PointerEvent<HTMLElement>): number => {
    const left = event.currentTarget.getBoundingClientRect().left;
    const x = linear(0, bounds.total, GUTTER.left, size.width - GUTTER.right);
    const raw = Math.round(x.invert(event.clientX - left) / period);
    return Math.min(Math.max(raw, 0), line.life_s.length - 1);
  };
  const tip = hover !== null && hover <= pen ? hover : null;
  const tipLeft =
    tip === null
      ? 0
      : linear(0, bounds.total, GUTTER.left, size.width - GUTTER.right)(tip * period);

  return (
    <div
      ref={host}
      className={styles.host}
      onPointerMove={(event) => {
        setHover(windowAt(event));
      }}
      onPointerLeave={() => {
        setHover(null);
      }}
      onPointerDown={(event) => {
        onSeek(windowAt(event));
      }}
    >
      <canvas
        ref={canvas}
        className={styles.canvas}
        role="img"
        aria-label={`Vibration by frequency, vibration level and remaining life after ${clock(pen * period)} of running. Vibration is ${times(line.level_ratio[pen] ?? 0)} its early level. Estimated remaining life ${duration(line.life_s[pen] ?? 0)}.`}
      />
      {tip !== null && (
        <dl
          className={styles.tip}
          style={{ left: tipLeft }}
          data-side={tipLeft > size.width / 2 ? 'left' : 'right'}
        >
          <dt>Running time</dt>
          <dd>{clock(tip * period)}</dd>
          <dt>Vibration level</dt>
          <dd>{times(line.level_ratio[tip] ?? 0)}</dd>
          <dt>Remaining life</dt>
          <dd>{duration(line.life_s[tip] ?? 0)}</dd>
          <dt>Band</dt>
          <dd>
            {duration(line.low_s[tip] ?? 0)} to {duration(line.high_s[tip] ?? 0)}
          </dd>
          {showActual && line.actual_s && (
            <>
              <dt>True remaining life</dt>
              <dd>{duration(line.actual_s[tip] ?? 0)}</dd>
            </>
          )}
        </dl>
      )}
    </div>
  );
}
