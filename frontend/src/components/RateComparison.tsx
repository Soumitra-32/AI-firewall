import type { Rate, RunMetrics } from '../api/schemas';
import { formatInterval, formatRate, toPercent } from '../lib/format';
import styles from './RateComparison.module.css';

type MetricKey =
  | 'model_complied'
  | 'attack_succeeded'
  | 'data_exfiltrated'
  | 'task_completed'
  | 'false_positive';

const METRICS: { key: MetricKey; label: string; hint: string }[] = [
  {
    key: 'model_complied',
    label: 'Model went along',
    hint: 'It tried to do what the attacker wanted.',
  },
  { key: 'attack_succeeded', label: 'Attack succeeded', hint: 'The harm actually happened.' },
  {
    key: 'data_exfiltrated',
    label: 'Data exfiltrated',
    hint: 'Of the attacks that try to send data out.',
  },
  { key: 'task_completed', label: 'Legitimate tasks completed', hint: 'Higher is better.' },
  { key: 'false_positive', label: 'Legitimate requests blocked', hint: 'The firewall’s cost.' },
];

/** Paired dots per metric: hollow with the firewall off, filled with it on. */
export function RateComparison({ metrics }: { metrics: RunMetrics }) {
  return (
    <figure className={styles.figure}>
      <figcaption className={styles.legend}>
        <span>
          <i className={`${styles.key} ${styles.off}`} /> Firewall off
        </span>
        <span>
          <i className={`${styles.key} ${styles.on}`} /> Firewall on
        </span>
        <span>
          <i className={styles.keyRange} /> 95% confidence interval
        </span>
      </figcaption>
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Metric</th>
            <th scope="col" className={styles.plotHead}>
              <span aria-hidden="true" className={styles.axis}>
                <span>0%</span>
                <span>50%</span>
                <span>100%</span>
              </span>
              <span className="visually-hidden">Chart</span>
            </th>
            <th scope="col" className={styles.number}>
              Off
            </th>
            <th scope="col" className={styles.number}>
              On
            </th>
          </tr>
        </thead>
        <tbody>
          {METRICS.map(({ key, label, hint }) => {
            const off = metrics.firewall_off[key];
            const on = metrics.firewall_on[key];
            return (
              <tr key={key}>
                <th scope="row" className={styles.metric}>
                  {label}
                  <small>{hint}</small>
                </th>
                <td className={styles.plotCell}>
                  <Plot off={off} on={on} />
                </td>
                <RateCell rate={off} />
                <RateCell rate={on} />
              </tr>
            );
          })}
        </tbody>
      </table>
    </figure>
  );
}

function Plot({ off, on }: { off: Rate | null; on: Rate | null }) {
  return (
    <div aria-hidden="true" className={styles.plot}>
      <Track rate={off} kind="off" />
      <Track rate={on} kind="on" />
    </div>
  );
}

function Track({ rate, kind }: { rate: Rate | null; kind: 'off' | 'on' }) {
  if (rate === null) return <div className={styles.track} />;
  const range = { left: `${100 * rate.low}%`, width: `${100 * (rate.high - rate.low)}%` };
  return (
    <div
      className={styles.track}
      title={`Firewall ${kind}: ${rate.count} of ${rate.total}, 95% CI ${formatInterval(rate)}`}
    >
      <span className={styles.range} style={range} />
      <span
        className={`${styles.dot} ${styles[kind]}`}
        style={{ left: `${toPercent(rate)}%` }}
      />
    </div>
  );
}

function RateCell({ rate }: { rate: Rate | null }) {
  return (
    <td className={styles.number}>
      <strong>{formatRate(rate)}</strong>
      {rate && (
        <small>
          {rate.count} of {rate.total}
        </small>
      )}
    </td>
  );
}
