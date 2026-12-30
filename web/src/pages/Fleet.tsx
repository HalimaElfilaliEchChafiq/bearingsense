import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from '@tanstack/react-router';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Drivers } from '@/components/Drivers';
import { Interval } from '@/components/Interval';
import { Failure, Notice, Skeleton } from '@/components/Notice';
import { Sparkline } from '@/components/Sparkline';
import { stageLabel, Status } from '@/components/Status';
import { api, type FleetRow, type Stage } from '@/lib/api';
import { bearingName, clock, duration, times } from '@/lib/format';
import styles from './Fleet.module.css';

const STAGES: readonly Stage[] = ['critical', 'degrading', 'healthy'];
const URGENCY: Record<Stage, number> = { critical: 0, degrading: 1, healthy: 2 };

const COLUMNS = {
  urgency: { label: 'Status', value: (r: FleetRow) => URGENCY[r.stage] * 1e7 + r.low_s },
  name: { label: 'Bearing', value: (r: FleetRow) => r.bearing_id },
  life: { label: 'Time left and band', value: (r: FleetRow) => r.life_s },
  level: { label: 'Vibration level', value: (r: FleetRow) => r.level_ratio },
  running: { label: 'Running time', value: (r: FleetRow) => r.now },
} as const;
type ColumnKey = keyof typeof COLUMNS;

export function sortRows(rows: readonly FleetRow[], key: ColumnKey, descending: boolean) {
  const { value } = COLUMNS[key];
  const sign = descending ? -1 : 1;
  return [...rows].sort((a, b) => {
    const [x, y] = [value(a), value(b)];
    return sign * (typeof x === 'string' ? x.localeCompare(String(y)) : x - Number(y));
  });
}

export function headline(rows: readonly FleetRow[]): string {
  const count = (stage: Stage) => rows.filter((r) => r.stage === stage).length;
  const parts = [
    [count('critical'), 'to plan now'],
    [count('degrading'), 'wearing'],
    [count('healthy'), 'steady'],
  ] as const;
  return parts
    .filter(([n]) => n > 0)
    .map(([n, text]) => `${n} ${text}`)
    .join(', ');
}

export function Fleet() {
  const fleet = useQuery({ queryKey: ['fleet'], queryFn: api.fleet });
  const navigate = useNavigate();
  const [sort, setSort] = useState<{ key: ColumnKey; descending: boolean }>({
    key: 'urgency',
    descending: false,
  });
  const [stage, setStage] = useState<Stage | 'all'>('all');
  const all = useMemo(() => fleet.data?.bearings ?? [], [fleet.data]);
  const rows = useMemo(
    () =>
      sortRows(
        all.filter((r) => stage === 'all' || r.stage === stage),
        sort.key,
        sort.descending,
      ),
    [all, stage, sort],
  );
  const lifeMax = Math.max(3600, ...all.map((r) => Math.min(r.high_s, 6 * r.life_s)));
  const levelMax = Math.max(2, ...all.flatMap((r) => r.trend));

  if (fleet.isError) return <Failure error={fleet.error} onRetry={() => void fleet.refetch()} />;

  const header = (key: ColumnKey) => {
    const active = sort.key === key;
    const Arrow = sort.descending ? ArrowDown : ArrowUp;
    return (
      <th scope="col" aria-sort={active ? (sort.descending ? 'descending' : 'ascending') : 'none'}>
        <button
          type="button"
          className={styles.sort}
          onClick={() => {
            setSort({ key, descending: active ? !sort.descending : false });
          }}
        >
          {COLUMNS[key].label}
          {active && <Arrow size={13} aria-hidden />}
        </button>
      </th>
    );
  };

  return (
    <div className={styles.page}>
      <header className={styles.head}>
        <div>
          <h1>Which bearing first?</h1>
          <p className="muted">{fleet.data ? headline(all) : 'Reading the fleet'}</p>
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
                  setStage(option);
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
          <table className={styles.table}>
            <thead>
              <tr>
                {header('urgency')}
                {header('name')}
                {header('life')}
                {header('level')}
                <th scope="col">Trend since start</th>
                <th scope="col">Last event</th>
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
                    <Interval life={row.life_s} low={row.low_s} high={row.high_s} max={lifeMax} />
                  </td>
                  <td className="data">{times(row.level_ratio)}</td>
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
                          {duration((row.now - row.last_event.window) * 10)} ago
                        </span>
                      </>
                    ) : (
                      <span className="muted">None</span>
                    )}
                  </td>
                  <td className="data">{clock(row.now * 10)}</td>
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
