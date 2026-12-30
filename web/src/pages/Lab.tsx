import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { CoverageChart } from '@/charts/CoverageChart';
import { ScoreChart } from '@/charts/ScoreChart';
import { Failure, Notice, Skeleton } from '@/components/Notice';
import { api } from '@/lib/api';
import { bearingName, duration, percent } from '@/lib/format';
import { explainMiss, type Report, type TestResults } from '@/lib/report';
import styles from './Lab.module.css';

const ERROR_LIMIT = 200;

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
        <Test results={results} />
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

function Test({ results }: { results: TestResults }) {
  const [selected, setSelected] = useState(() => worstBearing(results));
  const chosen = results.bearings.find((b) => b.bearing_id === selected);
  const { coverage, warnings } = results;
  const total = results.bearings.length;
  return (
    <>
      <section className={styles.errors} aria-labelledby="errors">
        <div className={styles.title}>
          <h2 id="errors">Error on each test bearing</h2>
          <p className="muted">
            Percent of the true remaining life, at the official cut-off. Left is too late, right is
            too soon. A broken bar goes beyond {ERROR_LIMIT} %.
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
                </th>
                <th scope="col">In the band</th>
                <th scope="col">Alert</th>
              </tr>
            </thead>
            <tbody>
              {results.bearings.map((b) => {
                const size = (Math.min(Math.abs(b.error_percent), ERROR_LIMIT) / ERROR_LIMIT) * 50;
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
                    </th>
                    <td className="data">{duration(b.actual_s)}</td>
                    <td className="data">{duration(b.predicted_s)}</td>
                    <td>
                      <div className={styles.error}>
                        <div className={styles.axis} aria-hidden>
                          <span
                            data-late={late}
                            data-cut={Math.abs(b.error_percent) > ERROR_LIMIT}
                            style={{
                              width: `${size}%`,
                              ...(late ? { right: '50%' } : { left: '50%' }),
                            }}
                          />
                        </div>
                        <span className="data">
                          {Math.abs(b.error_percent).toFixed(0)} % {late ? 'too late' : 'too soon'}
                        </span>
                      </div>
                    </td>
                    <td>{b.covered ? 'Yes' : 'No'}</td>
                    <td className={styles.outcome}>{b.warning}</td>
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
            1 is perfect. Late predictions cost more than early ones. Lines show the 95 % range when
            bearings are resampled.
          </p>
          <ScoreChart models={Object.entries(results.models)} />
        </section>
        <section aria-labelledby="coverage">
          <h2 id="coverage">Does the band keep its promise?</h2>
          <p className="muted">
            A {percent(coverage.nominal)} band held the truth {percent(coverage.measured)} of the
            time over whole lives, and for {coverage.at_cut.inside} of {total} bearings at the
            cut-off. With so few bearings the real rate could be anywhere from{' '}
            {percent(coverage.at_cut.low)} to {percent(coverage.at_cut.high)}.
          </p>
          <CoverageChart curve={coverage.curve} />
        </section>
      </div>

      <div className={styles.pair}>
        <section aria-labelledby="warnings">
          <h2 id="warnings">Warnings that would have helped</h2>
          <p className="muted">
            A useful warning leaves between 10 % and 50 % of the life to plan the work.
          </p>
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
        </section>
        <section aria-labelledby="importance">
          <h2 id="importance">Signs the model relies on</h2>
          <p className="muted">
            Average share of each sign in the predictions. A large share for speed and load means
            the model leans on how long the few learning bearings of that setting lasted.
          </p>
          <ul className={styles.signs}>
            {results.importance.map((item) => (
              <li key={item.sign}>
                <span>{item.sign}</span>
                <span className="data">{percent(item.share)}</span>
                <span className={styles.bar} aria-hidden>
                  <span
                    style={{
                      width: `${(100 * item.share) / (results.importance[0]?.share || 1)}%`,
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
        gaps between models.
      </p>
      <div className={styles.scroll}>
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
