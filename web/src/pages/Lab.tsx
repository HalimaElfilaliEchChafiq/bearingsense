import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { CoverageChart } from '@/charts/CoverageChart';
import { ScoreChart } from '@/charts/ScoreChart';
import { Failure, Notice, Skeleton } from '@/components/Notice';
import { api } from '@/lib/api';
import { bearingName, duration, percent } from '@/lib/format';
import { explainMiss, type Report, type TestResults } from '@/lib/report';
import styles from './Lab.module.css';

const LATE_LIMIT = 200;
const SOON_LIMIT = 100;
const ZERO = (100 * LATE_LIMIT) / (LATE_LIMIT + SOON_LIMIT);
const SIGNS_SHOWN = 5;
const OUTCOMES = {
  useful: 'Useful',
  early: 'Too early',
  late: 'Too late',
  missed: 'Missed',
} as const;

export function worstBearing(results: TestResults): string {
  const [first, ...rest] = results.bearings;
  if (!first) return '';
  return rest.reduce(
    (worst, b) => (Math.abs(b.error_percent) > Math.abs(worst.error_percent) ? b : worst),
    first,
  ).bearing_id;
}

export function Lab() {
  const report = useQuery({ queryKey: ['report'], queryFn: api.report, staleTime: Infinity });
  if (report.isError) {
    return <Failure error={report.error} onRetry={() => void report.refetch()} />;
  }
  if (report.isPending) {
    return (
      <div className={styles.page} aria-busy="true" aria-label="Loading the results">
        <Skeleton height={48} />
        <Skeleton height={520} />
      </div>
    );
  }
  const results = report.data.test;
  return (
    <div className={styles.page}>
      <header className={styles.head}>
        <h1>How good is it, and where does it fail?</h1>
        <p className="muted">{report.data.protocol}</p>
      </header>
      {results ? (
        <Test results={results} product={report.data.final.name} />
      ) : (
        <Notice title="These bearings are synthetic">
          <p>
            Official test results need the public recordings. Run{' '}
            <code className="data">bearingsense evaluate</code> after downloading them.
          </p>
        </Notice>
      )}
      <Selection report={report.data} />
    </div>
  );
}

function Test({ results, product }: { results: TestResults; product: string }) {
  const [selected, setSelected] = useState(() => worstBearing(results));
  const chosen = results.bearings.find((b) => b.bearing_id === selected);
  const { coverage, warnings } = results;
  const total = results.bearings.length;
  const worstFirst = [...results.bearings].sort(
    (a, b) => Math.abs(b.error_percent) - Math.abs(a.error_percent),
  );
  const own = results.models[product];
  const curve = results.models['exponential_wear'];
  return (
    <>
      <dl className={styles.verdict}>
        {own && (
          <div>
            <dt>Challenge score, 1 is perfect</dt>
            <dd>
              <strong>{own.score.toFixed(3)}</strong>
              {curve && ` against ${curve.score.toFixed(3)} for a wear curve`}
            </dd>
          </div>
        )}
        <div>
          <dt>Truth inside the {percent(coverage.nominal)} band</dt>
          <dd>
            <strong>
              {coverage.at_cut.inside} of {total}
            </strong>{' '}
            bearings at the cut-off
          </dd>
        </div>
        <div>
          <dt>Useful warnings</dt>
          <dd>
            <strong>
              {warnings.product.useful} of {total}
            </strong>{' '}
            against {warnings.fixed_limit.useful} for a fixed limit
          </dd>
        </div>
      </dl>
      <section className={styles.errors} aria-labelledby="errors">
        <div className={styles.title}>
          <h2 id="errors">Error on each test bearing</h2>
          <p className="muted">
            Percent of the true remaining life, at the official cut-off. Left is too long, right is
            too short, worst first. A broken bar goes beyond {LATE_LIMIT} %.
          </p>
        </div>
        <div className={styles.scroll}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Bearing</th>
                <th scope="col">True</th>
                <th scope="col">Predicted</th>
                <th scope="col" className={styles.wide}>
                  Error
                  <span className={styles.scale} aria-hidden>
                    <span>{LATE_LIMIT} % too long</span>
                    <span style={{ left: `${ZERO}%` }}>0</span>
                    <span>{SOON_LIMIT} % too short</span>
                  </span>
                </th>
                <th scope="col">In the band</th>
                <th scope="col">Alert</th>
              </tr>
            </thead>
            <tbody>
              {worstFirst.map((b) => {
                const size = (Math.min(Math.abs(b.error_percent), LATE_LIMIT) / LATE_LIMIT) * ZERO;
                const late = b.error_percent < 0;
                return (
                  <tr key={b.bearing_id} data-selected={b.bearing_id === selected}>
                    <th scope="row">
                      <button
                        type="button"
                        aria-pressed={b.bearing_id === selected}
                        onClick={() => {
                          setSelected(b.bearing_id);
                        }}
                      >
                        {bearingName(b.bearing_id)}
                      </button>
                      <span className={styles.detail}>
                        {duration(b.actual_s)} left, said {duration(b.predicted_s)},{' '}
                        {b.covered ? 'inside the band' : 'outside the band'}
                      </span>
                    </th>
                    <td className="data">{duration(b.actual_s)}</td>
                    <td className="data">{duration(b.predicted_s)}</td>
                    <td>
                      <div className={styles.error}>
                        <div className={styles.axis} aria-hidden>
                          <span
                            data-late={late}
                            data-cut={Math.abs(b.error_percent) > LATE_LIMIT}
                            style={{
                              width: `${size}%`,
                              ...(late ? { right: `${100 - ZERO}%` } : { left: `${ZERO}%` }),
                            }}
                          />
                        </div>
                        <span className="data">
                          {Math.abs(b.error_percent).toFixed(0)} % {late ? 'too long' : 'too short'}
                        </span>
                      </div>
                    </td>
                    <td>{b.covered ? 'Yes' : 'No'}</td>
                    <td>{OUTCOMES[b.warning]}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {chosen && (
          <p className={styles.reason} role="status">
            <strong>{bearingName(chosen.bearing_id)}</strong> had {duration(chosen.actual_s)} left.
            The model said {duration(chosen.predicted_s)}, between {duration(chosen.low_s)} and{' '}
            {duration(chosen.high_s)}. {explainMiss(chosen)}
          </p>
        )}
      </section>

      <div className={styles.pair}>
        <section aria-labelledby="score">
          <h2 id="score">Official challenge score</h2>
          <p className="muted">
            1 is perfect, and the axis stops below it to show the differences. Predictions that are
            too long cost more than those that are too short. Lines show the 95 % range when
            bearings are resampled. The model in use was chosen on the learning bearings, before
            this test. Others did better here, but changing now would mean choosing on the answers.
          </p>
          <ScoreChart models={Object.entries(results.models)} product={product} />
        </section>
        <section aria-labelledby="coverage">
          <h2 id="coverage">Does the band keep its promise?</h2>
          <p className="muted">
            A {percent(coverage.nominal)} band held the truth {percent(coverage.measured)} of the
            time over whole lives, and for {coverage.at_cut.inside} of {total} bearings at the
            cut-off. With so few bearings the real rate could be anywhere from{' '}
            {percent(coverage.at_cut.low)} to {percent(coverage.at_cut.high)}. The bar in the chart
            is the range over whole lives.
          </p>
          <CoverageChart
            curve={coverage.curve}
            range={{ nominal: coverage.nominal, low: coverage.low, high: coverage.high }}
          />
        </section>
      </div>

      <div className={styles.pair}>
        <section aria-labelledby="warnings">
          <h2 id="warnings">Warnings that would have helped</h2>
          <p className="muted">
            A useful warning leaves between 10 % and 50 % of the life to plan the work.
          </p>
          <div className={styles.scroll}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Alert rule</th>
                  <th scope="col">Useful</th>
                  <th scope="col">Too early</th>
                  <th scope="col">Too late</th>
                  <th scope="col">Missed</th>
                </tr>
              </thead>
              <tbody>
                {(
                  [
                    ['BearingSense', warnings.product],
                    ['Fixed vibration limit', warnings.fixed_limit],
                  ] as const
                ).map(([name, counts]) => (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    <td className="data">
                      <strong>{counts.useful}</strong> of {total}
                    </td>
                    <td className="data">{counts.early}</td>
                    <td className="data">{counts.late}</td>
                    <td className="data">{counts.missed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section aria-labelledby="importance">
          <h2 id="importance">Signs the model relies on</h2>
          <p className="muted">
            Average share of the five strongest signs in the predictions. A large share for speed
            and load means the model leans on how long the few learning bearings of that setting
            lasted.
          </p>
          <ul className={styles.signs}>
            {results.importance.slice(0, SIGNS_SHOWN).map((item) => (
              <li key={item.sign}>
                <span>{item.sign}</span>
                <span className="data">{percent(item.share)}</span>
                <span className={styles.bar} aria-hidden>
                  <span
                    style={{
                      width: `${100 * item.share}%`,
                    }}
                  />
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}

function Selection({ report }: { report: Report }) {
  return (
    <section aria-labelledby="selection">
      <h2 id="selection">How the model was chosen</h2>
      <p className="muted">
        Each learning bearing was left out in turn. The spread between bearings is wider than most
        gaps between models. The plain target is the time left. The capped target never exceeds the
        time left when wear began. The model in use averages both.
      </p>
      <div className={`${styles.scroll ?? ''} ${styles.models ?? ''}`}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Score</th>
              <th scope="col">Error, share of life</th>
              <th scope="col">Band coverage</th>
              <th scope="col">Useful warnings</th>
            </tr>
          </thead>
          <tbody>
            {[...report.models]
              .sort((a, b) => b.learning.score_mean - a.learning.score_mean)
              .map((model) => (
                <tr key={model.name} data-selected={model.name === report.final.name}>
                  <th scope="row">
                    {model.label}
                    {model.name === report.final.name && <span className={styles.tag}>In use</span>}
                    {model.baseline && <span className={styles.tag}>Baseline</span>}
                  </th>
                  <td className="data">
                    {model.learning.score_mean.toFixed(3)} ± {model.learning.score_std.toFixed(3)}
                  </td>
                  <td className="data">{model.learning.rmse_mean.toFixed(3)}</td>
                  <td className="data">{percent(model.learning.coverage_mean)}</td>
                  <td className="data">
                    {model.learning.warnings.product.useful} of{' '}
                    {Object.values(model.learning.warnings.product).reduce((a, b) => a + b, 0)}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        Computed {report.generated_at.slice(0, 10)}, commit{' '}
        <span className="data">{report.commit}</span>.
      </p>
    </section>
  );
}
