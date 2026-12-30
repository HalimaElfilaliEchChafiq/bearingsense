import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from '@tanstack/react-router';
import { ArrowLeft, Pause, Play, RotateCcw } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { ranges } from '@/charts/sheet';
import { StripSheet } from '@/charts/StripSheet';
import { Trace } from '@/charts/Trace';
import { Assistant } from '@/components/Assistant';
import { IconButton } from '@/components/Button';
import { Drivers } from '@/components/Drivers';
import { Failure, Skeleton } from '@/components/Notice';
import { Status } from '@/components/Status';
import { api, type AssetDetail, type Driver, type Timeline } from '@/lib/api';
import { bearingName, clock, duration, percent } from '@/lib/format';
import { useReplay } from '@/lib/replay';
import styles from './Asset.module.css';

const SPEEDS = [120, 600, 1200] as const;

export function decodeSpectra(base64: string): Uint8Array {
  return Uint8Array.from(atob(base64), (character) => character.charCodeAt(0));
}

export function driversAt(line: Timeline, window: number): readonly Driver[] {
  const index = Math.min(Math.floor(window / line.driver_stride), line.drivers.length - 1);
  return line.drivers[index] ?? [];
}

export function Asset() {
  const { id } = useParams({ from: '/bearings/$id' });
  const detail = useQuery({
    queryKey: ['bearing', id],
    queryFn: () => api.bearing(id),
    staleTime: Infinity,
  });
  if (detail.isError) {
    return <Failure error={detail.error} onRetry={() => void detail.refetch()} />;
  }
  if (detail.isPending) {
    return (
      <div className={styles.page} aria-busy="true" aria-label="Loading the bearing">
        <Skeleton height={48} />
        <Skeleton height={620} />
      </div>
    );
  }
  return <Monitor key={id} detail={detail.data} />;
}

function Monitor({ detail }: { detail: AssetDetail }) {
  const { timeline: line, now } = detail;
  const spectra = useMemo(() => decodeSpectra(detail.spectra_base64), [detail.spectra_base64]);
  const report = useQuery({ queryKey: ['report'], queryFn: api.report, staleTime: Infinity });
  const coverage = report.data?.test?.coverage;
  const [speed, setSpeed] = useState<number>(600);
  const [showActual, setShowActual] = useState(false);
  const replay = useReplay(line.bearing_id, now, 600);
  const pen = replay.frame?.window ?? now;
  const playing = replay.frame?.playing ?? false;
  const period = line.period_s;
  const last = line.life_s.length - 1;
  const ended = pen >= last;
  const axis = ranges(line, pen, false);
  const stage = line.stage[pen] ?? 'healthy';

  const toggle = () => {
    if (playing) replay.pause();
    else {
      if (ended) replay.seek(0);
      replay.play();
    }
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.closest('input, textarea, button, a, [role="dialog"]')) return;
      if (event.key === ' ') {
        event.preventDefault();
        toggle();
      } else if (event.key === 'ArrowRight') replay.seek(Math.min(pen + 6, last));
      else if (event.key === 'ArrowLeft') replay.seek(Math.max(pen - 6, 0));
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  });

  const events = [
    { at: line.onset, text: 'Wear detected' },
    { at: line.alert, text: 'Alert: plan a replacement' },
  ].filter((e): e is { at: number; text: string } => typeof e.at === 'number' && e.at <= pen);

  return (
    <div className={styles.page}>
      <header className={styles.head}>
        <Link to="/" className={styles.back} aria-label="Back to the fleet">
          <ArrowLeft size={18} aria-hidden />
        </Link>
        <h1>{bearingName(line.bearing_id)}</h1>
        <Status stage={stage} />
        <span className="muted">
          {line.speed_rpm} rpm, {line.load_n} N
        </span>
      </header>

      {replay.connection === 'lost' && (
        <p role="status" className={styles.lost}>
          The live link was lost. Reconnecting.
        </p>
      )}

      <div className={styles.body}>
        <section className={styles.sheet} aria-label="Signals over the whole test">
          <div className={styles.chart}>
            <StripSheet
              line={line}
              spectra={spectra}
              bands={detail.spectra_bands}
              pen={pen}
              showActual={showActual}
              onSeek={replay.seek}
            />
          </div>
          <div className={styles.foot}>
            <input
              type="range"
              min={0}
              max={Math.round(axis.total / period)}
              value={pen}
              aria-label="Moment in the test"
              aria-valuetext={clock(pen * period)}
              onChange={(event) => {
                replay.seek(Math.min(Number(event.target.value), last));
              }}
            />
            <div className={styles.controls}>
              <IconButton
                label="Restart the replay"
                onClick={() => {
                  replay.seek(0);
                }}
              >
                <RotateCcw size={16} aria-hidden />
              </IconButton>
              <IconButton label={playing ? 'Pause' : 'Play'} onClick={toggle}>
                {playing ? <Pause size={16} aria-hidden /> : <Play size={16} aria-hidden />}
              </IconButton>
              <label className={styles.speed}>
                <span className="visually-hidden">Replay speed</span>
                <select
                  name="speed"
                  value={speed}
                  onChange={(event) => {
                    const next = Number(event.target.value);
                    setSpeed(next);
                    replay.setSpeed(next);
                  }}
                >
                  {SPEEDS.map((s) => (
                    <option key={s} value={s}>
                      {s} times faster
                    </option>
                  ))}
                </select>
              </label>
              <span className={styles.clock}>
                <span className="muted" aria-hidden>
                  Running time
                </span>
                <output aria-label="Running time">{clock(pen * period)}</output>
              </span>
            </div>
            {line.actual_s && (
              <label className={styles.check}>
                <input
                  type="checkbox"
                  checked={showActual}
                  onChange={(event) => {
                    setShowActual(event.target.checked);
                  }}
                />
                <span className={styles.key} aria-hidden />
                Show the true remaining life, known only afterwards
              </label>
            )}
            <span className="muted">Accelerated laboratory test</span>
          </div>
        </section>

        <aside className={styles.rail}>
          <section className={styles.answer} aria-label="Remaining life">
            <h2>Most likely time left</h2>
            <p className={styles.big}>{duration(line.life_s[pen] ?? 0)}</p>
            <p>
              between <strong>{duration(line.low_s[pen] ?? 0)}</strong> and{' '}
              <strong>{duration(line.high_s[pen] ?? 0)}</strong>
            </p>
            {stage === 'healthy' && (
              <p className="muted">No sign of wear yet, so the estimate is broad.</p>
            )}
            <a href="#assistant" className={styles.jump}>
              Ask the assistant or draft a work order
            </a>
          </section>
          {coverage && (
            <p className={styles.caution}>
              This band is designed to hold the truth {percent(coverage.nominal)} of the time. On
              the test bearings it held it {percent(coverage.measured)} of the time.
            </p>
          )}
          <Assistant bearingId={line.bearing_id} window={pen} paused={!playing} />
          <section>
            <h2>Vibration now</h2>
            <Trace low={replay.frame?.low ?? []} high={replay.frame?.high ?? []} />
            <p className={styles.reading}>
              <span className="muted">Level</span>
              <span className="data">{(line.level_ratio[pen] ?? 0).toFixed(1)}× the start</span>
            </p>
          </section>
          <section>
            <h2>Events</h2>
            {events.length === 0 ? (
              <p className="muted">Nothing to report so far.</p>
            ) : (
              <ol className={styles.events}>
                {events.map((event) => (
                  <li key={event.text}>
                    <span className="data">{clock(event.at * period)}</span>
                    {event.text}
                  </li>
                ))}
              </ol>
            )}
          </section>
          <section>
            <h2>What weighed most</h2>
            <Drivers drivers={driversAt(line, pen)} />
          </section>
        </aside>
      </div>
    </div>
  );
}
