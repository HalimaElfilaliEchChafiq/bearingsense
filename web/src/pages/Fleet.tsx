import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useSearch } from '@tanstack/react-router';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { useMemo, type ReactNode } from 'react';
import { z } from 'zod';
import { Drivers } from '@/components/Drivers';
import { Interval, IntervalAxis } from '@/components/Interval';
import { Failure, Notice, Skeleton } from '@/components/Notice';
import { Sparkline } from '@/components/Sparkline';
import { stageLabel, Status } from '@/components/Status';
import type { FleetRow, Stage } from '@/lib/api';
import { bearingName, duration, PERIOD_S, times } from '@/lib/format';
import { fleetQuery } from '@/lib/queries';
import styles from './Fleet.module.css';

const STAGES: readonly Stage[] = ['critical', 'degrading', 'healthy'];
const URGENCY: Record<Stage, number> = { critical: 0, degrading: 1, healthy: 2 };

const COLUMNS = {
  urgency: {
    label: 'Status and main factor',
    value: (r: FleetRow) => URGENCY[r.stage] * 1e7 + r.low_s,
  },
  name: { label: 'Bearing', value: (r: FleetRow) => r.bearing_id },
  life: { label: 'Time left and band', value: (r: FleetRow) => r.life_s },
  level: { label: 'Vibration vs start', value: (r: FleetRow) => r.level_ratio },
  running: { label: 'Running time', value: (r: FleetRow) => r.now },
} as const;
type ColumnKey = keyof typeof COLUMNS;
const COLUMN_KEYS = Object.keys(COLUMNS) as ColumnKey[];

/** The filter and the order live in the address, so a view can be shared or reloaded. */
export const fleetSearch = z.object({
  status: z.enum(STAGES).optional().catch(undefined),
  sort: z.enum(COLUMN_KEYS).optional().catch(undefined),
  descending: z.boolean().optional().catch(undefined),
});

export function sortRows(rows: readonly FleetRow[], key: ColumnKey, descending: boolean) {
  const { value } = COLUMNS[key];
  const sign = descending ? -1 : 1;
  return [...rows].sort((a, b) => {
    const [x, y] = [value(a), value(b)];
    return sign * (typeof x === 'string' ? x.localeCompare(String(y)) : x - Number(y));
  });
}

const FALLEN = 1.5;

/** Whether the vibration was clearly higher before: an alert then looks odd without a note. */
export function fallen(row: FleetRow): boolean {
  return row.stage !== 'healthy' && Math.max(...row.trend) > FALLEN * row.level_ratio;
}

/** The factor that shortens the estimate most, which is what a warning rests on. */
function MainSign({ row }: { row: FleetRow }) {
  const sign = row.drivers.find((driver) => driver.direction === 'shorter');
  return sign ? <span className={styles.sub}>{sign.sign}</span> : null;
}

export function headline(rows: readonly FleetRow[]): string {
  const count = (stage: Stage) => rows.filter((r) => r.stage === stage).length;
  const parts = [
    [count('critical'), 'to plan now'],
    [count('degrading'), 'wearing'],
    [count('healthy'), 'without wear'],
  ] as const;
  return parts
    .filter(([n]) => n > 0)
    .map(([n, text]) => `${n} ${text}`)
    .join(', ');
}

export function Fleet() {
  const fleet = useQuery(fleetQuery);
  const navigate = useNavigate();
  const search = useSearch({ from: '/' });
  const { status: stage = 'all', sort: sortKey = 'urgency', descending = false } = search;
  const show = (change: z.infer<typeof fleetSearch>) =>
    void navigate({ to: '/', search: { ...search, ...change }, replace: true });
  const all = useMemo(() => fleet.data?.bearings ?? [], [fleet.data]);
  const rows = useMemo(
    () =>
      sortRows(
        all.filter((r) => stage === 'all' || r.stage === stage),
        sortKey,
        descending,
      ),
    [all, stage, sortKey, descending],
  );
  const lifeMax = Math.ceil(Math.max(1, ...all.map((r) => (1.5 * r.life_s) / 3600))) * 3600;
  const levelMax = Math.max(2, ...all.flatMap((r) => r.trend));

  if (fleet.isError) return <Failure error={fleet.error} onRetry={() => void fleet.refetch()} />;

  const header = (key: ColumnKey, axis?: ReactNode) => {
    const active = sortKey === key;
    const Arrow = descending ? ArrowDown : ArrowUp;
    return (
      <th scope="col" aria-sort={active ? (descending ? 'descending' : 'ascending') : 'none'}>
        <button
          type="button"
          className={styles.sort}
          onClick={() => {
            show({ sort: key, descending: (active && !descending) || undefined });
          }}
        >
          {COLUMNS[key].label}
          {active && <Arrow size={13} aria-hidden />}
        </button>
        {axis}
      </th>
    );
  };

  return (
    <div className={styles.page}>
      <header className={styles.head}>
        <div>
          <h1>Which bearing first?</h1>
          <p className="muted">{fleet.data ? headline(all) : 'Reading the fleet…'}</p>
        </div>
        <fieldset className={styles.filter}>
          <legend className="visually-hidden">Show</legend>
          {(['all', ...STAGES] as const).map((option) => (
            <label key={option}>
              <input
                type="radio"
                name="stage"
                checked={stage === option}
                onChange={() => {
                  show({ status: option === 'all' ? undefined : option });
                }}
              />
              <span>{option === 'all' ? 'All' : stageLabel(option)}</span>
            </label>
          ))}
        </fieldset>
      </header>

      {fleet.isPending ? (
        <div className={styles.loading} aria-busy="true" aria-label="Loading the fleet">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} height={46} />
          ))}
        </div>
      ) : all.length === 0 ? (
        <Notice title="No bearings yet">
          <p>
            Create the sample fleet with <code className="data">bearingsense sample</code>, then
            reload this page.
          </p>
        </Notice>
      ) : (
        <div className={styles.scroll}>
          <div className={styles.phoneAxis}>
            <span className="muted">Time left and band</span>
            <IntervalAxis max={lifeMax} />
          </div>
          <table className={styles.table}>
            <thead>
              <tr>
                {header('urgency')}
                {header('name')}
                {header('life', <IntervalAxis max={lifeMax} />)}
                {header('level')}
                <th scope="col">
                  <span className={styles.plain}>Trend since start</span>
                </th>
                <th scope="col">
                  <span className={styles.plain}>Last event</span>
                </th>
                {header('running')}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.bearing_id}
                  onClick={() =>
                    void navigate({ to: '/bearings/$id', params: { id: row.bearing_id } })
                  }
                >
                  <td>
                    <Status stage={row.stage} />
                    {row.stage !== 'healthy' && <MainSign row={row} />}
                  </td>
                  <td>
                    <Link
                      to="/bearings/$id"
                      params={{ id: row.bearing_id }}
                      className={styles.name}
                      onClick={(event) => {
                        event.stopPropagation();
                      }}
                    >
                      {bearingName(row.bearing_id)}
                    </Link>
                    <span className={styles.sub}>
                      {row.speed_rpm} rpm, {row.load_n} N
                    </span>
                    <div className={styles.why} role="tooltip">
                      <h2>What weighed most</h2>
                      <Drivers drivers={row.drivers} />
                    </div>
                  </td>
                  <td>
                    <Interval
                      life={row.life_s}
                      low={row.low_s}
                      high={row.high_s}
                      max={lifeMax}
                      rough={row.stage === 'healthy'}
                    />
                  </td>
                  <td>
                    <span className="data">{row.level_ratio.toFixed(1)}×</span>
                    {fallen(row) && (
                      <span className={styles.sub}>
                        down from {Math.max(...row.trend).toFixed(1)}×
                      </span>
                    )}
                  </td>
                  <td>
                    <Sparkline
                      values={row.trend}
                      max={levelMax}
                      label={`Vibration level since the start, now ${times(row.level_ratio)}`}
                    />
                  </td>
                  <td>
                    {row.last_event ? (
                      <>
                        {row.last_event.text.split(':')[0]}
                        <span className={styles.sub}>
                          {duration((row.now - row.last_event.window) * PERIOD_S)} ago
                        </span>
                      </>
                    ) : (
                      <span className={`muted ${styles.none ?? ''}`}>None</span>
                    )}
                  </td>
                  <td className="data">{duration(row.now * PERIOD_S)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && (
            <Notice title="No bearing has this status">
              <p>Choose another status above to see the rest of the fleet.</p>
            </Notice>
          )}
        </div>
      )}
    </div>
  );
}
