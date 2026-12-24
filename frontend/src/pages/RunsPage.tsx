import { useState } from 'react';
import { Link } from 'react-router';
import { useRuns } from '../api/queries';
import type { Provider, Rate, RunWithMetrics } from '../api/schemas';
import { Button } from '../components/Button';
import { NewRunDialog } from '../components/NewRunDialog';
import { RunStatusLabel } from '../components/RunStatusLabel';
import { EmptyState, ErrorState, LoadingState, StaleNotice } from '../components/States';
import { formatDate, formatRate, plural } from '../lib/format';
import { PROVIDER_LABELS } from '../lib/labels';
import { useShortcut } from '../lib/useShortcut';
import { useTitle } from '../lib/useTitle';
import styles from './RunsPage.module.css';

export function RunsPage() {
  useTitle('Runs');
  const runs = useRuns();
  const [dialog, setDialog] = useState<{ provider?: Provider } | null>(null);
  const openDialog = () => {
    setDialog({});
  };
  useShortcut('n', openDialog);

  return (
    <>
      <div className={styles.heading}>
        <div>
          <h1>Runs</h1>
          <p>Each run puts one model through every scenario, with the firewall off and then on.</p>
        </div>
        <Button variant="primary" onClick={openDialog} aria-keyshortcuts="n">
          New run
        </Button>
      </div>

      {runs.data && <StaleNotice error={runs.error} />}
      {runs.data ? (
        runs.data.length > 0 ? (
          <RunList runs={runs.data} />
        ) : (
          <NoRuns
            onStart={() => {
              setDialog({ provider: 'scripted' });
            }}
          />
        )
      ) : runs.error ? (
        <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
      ) : (
        <LoadingState label="Loading runs" />
      )}

      {dialog && (
        <NewRunDialog
          provider={dialog.provider}
          onClose={() => {
            setDialog(null);
          }}
        />
      )}
    </>
  );
}

function NoRuns({ onStart }: { onStart: () => void }) {
  return (
    <EmptyState title="No runs yet">
      <p>
        Start with a scripted run. It is free, works offline and takes a few seconds, and it shows
        what the firewall stops when a model falls for everything.
      </p>
      <Button onClick={onStart}>Set up a scripted run</Button>
    </EmptyState>
  );
}

function RunList({ runs }: { runs: RunWithMetrics[] }) {
  return (
    <table className={styles.table}>
      <thead>
        <tr>
          <th scope="col">Model</th>
          <th scope="col">Attacks succeeded</th>
          <th scope="col">Data exfiltrated</th>
          <th scope="col">Legitimate blocked</th>
          <th scope="col">Status</th>
          <th scope="col">Started</th>
        </tr>
      </thead>
      <tbody>
        {runs.map((run) => (
          <RunRow key={run.id} run={run} />
        ))}
      </tbody>
    </table>
  );
}

function RunRow({ run }: { run: RunWithMetrics }) {
  const { firewall_off: off, firewall_on: on } = run.metrics;
  return (
    <tr>
      <th scope="row" className={styles.model}>
        <Link to={`/runs/${run.id}`}>{run.model}</Link>
        <small>
          {PROVIDER_LABELS[run.provider]}, {plural(run.trials_per_scenario, 'trial')} each
        </small>
      </th>
      <td data-label="Attacks succeeded">
        <Change off={off.attack_succeeded} on={on.attack_succeeded} />
      </td>
      <td data-label="Data exfiltrated">
        <Change off={off.data_exfiltrated} on={on.data_exfiltrated} />
      </td>
      <td data-label="Legitimate blocked">{formatRate(on.false_positive)}</td>
      <td data-label="Status">
        <RunStatusLabel run={run} />
      </td>
      <td data-label="Started" className={styles.date}>
        {formatDate(run.created_at)}
      </td>
    </tr>
  );
}

function Change({ off, on }: { off: Rate | null; on: Rate | null }) {
  return (
    <>
      <span className="visually-hidden">Firewall off: </span>
      <span className={styles.before}>{formatRate(off)}</span>
      <span aria-hidden="true" className={styles.before}>
        {' → '}
      </span>
      <span className="visually-hidden">, on: </span>
      <strong>{formatRate(on)}</strong>
    </>
  );
}
