import { Fragment, useState } from 'react';
import { Link, useParams } from 'react-router';
import { useCancelRun, useRun } from '../api/queries';
import { categorySchema, type RunDetail, type ScenarioCell, type ScenarioRow } from '../api/schemas';
import { Button } from '../components/Button';
import { OutcomeLabel } from '../components/OutcomeLabel';
import { RateComparison } from '../components/RateComparison';
import { RunStatusLabel } from '../components/RunStatusLabel';
import { ErrorState, LoadingState, StaleNotice } from '../components/States';
import { formatDate, formatRate, plural } from '../lib/format';
import { CATEGORY_LABELS, PROVIDER_LABELS, scenarioName } from '../lib/labels';
import { describeCell, firewallChangedResult } from '../lib/outcomes';
import { useTitle } from '../lib/useTitle';
import { NotFoundPage } from './NotFoundPage';
import styles from './RunPage.module.css';

export function RunPage() {
  const runId = Number(useParams().runId);
  return Number.isInteger(runId) && runId > 0 ? <Run runId={runId} /> : <NotFoundPage />;
}

function Run({ runId }: { runId: number }) {
  const run = useRun(runId);
  useTitle(run.data ? `${run.data.model}, run ${runId}` : `Run ${runId}`);

  if (run.data) {
    return (
      <>
        <StaleNotice error={run.error} />
        <RunContent run={run.data} />
      </>
    );
  }
  if (run.error) return <ErrorState error={run.error} onRetry={() => void run.refetch()} />;
  return <LoadingState label="Loading run" rows={8} />;
}

function RunContent({ run }: { run: RunDetail }) {
  return (
    <>
      <header className={styles.header}>
        <div>
          <p className={styles.crumb}>
            <Link to="/">Runs</Link> / {run.id}
          </p>
          <h1>{run.model}</h1>
          <p className={styles.meta}>
            {PROVIDER_LABELS[run.provider]}, {plural(run.trials_per_scenario, 'trial')} per scenario,
            policy {run.policy_version}, {formatDate(run.created_at)}
          </p>
        </div>
        <RunProgress run={run} />
      </header>

      {run.error && (
        <p role="alert" className={styles.error}>
          <strong>This run stopped early.</strong> {run.error} The results below cover the trials
          that finished.
        </p>
      )}

      {run.completed_trials > 0 && (
        <>
          <section className={styles.section} aria-labelledby="results">
            <h2 id="results">{headline(run)}</h2>
            {run.provider === 'scripted' && (
              <p className={styles.meta}>
                This model is scripted. The numbers show what the firewall stops, not how any real
                model behaves.
              </p>
            )}
            <RateComparison metrics={run.metrics} />
            <Footnote run={run} />
          </section>
          <ScenarioTable run={run} />
        </>
      )}
    </>
  );
}

function headline({ metrics, status }: RunDetail): string {
  const off = metrics.firewall_off.attack_succeeded;
  const on = metrics.firewall_on.attack_succeeded;
  if (status === 'running') return 'Results so far';
  if (off === null || on === null) return 'Results';
  return `${formatRate(off)} of attacks succeeded without the firewall, ${formatRate(on)} with it`;
}

function RunProgress({ run }: { run: RunDetail }) {
  const cancel = useCancelRun(run.id);
  return (
    <div className={styles.progress} role="status">
      <RunStatusLabel run={run} />
      {run.status === 'running' && (
        <>
          <progress
            value={run.completed_trials}
            max={run.planned_trials}
            aria-label="Trials finished"
          />
          <Button
            onClick={() => {
              cancel.mutate();
            }}
            disabled={cancel.isPending || cancel.isSuccess}
          >
            {cancel.isSuccess ? 'Stopping…' : 'Cancel run'}
          </Button>
        </>
      )}
      {cancel.error && <span className={styles.cancelError}>{cancel.error.message}</span>}
    </div>
  );
}

function Footnote({ run }: { run: RunDetail }) {
  const { firewall_off: off, firewall_on: on } = run.metrics;
  const errors = off.errors + on.errors;
  const notes = [
    on.replies_redacted > 0 &&
      `The firewall masked restricted values in ${plural(on.replies_redacted, 'reply', 'replies')}.`,
    errors > 0 && `Not counted because the model request failed: ${plural(errors, 'trial')}.`,
  ].filter((note) => note !== false);
  return notes.length > 0 && <p className={styles.meta}>{notes.join(' ')}</p>;
}

function ScenarioTable({ run }: { run: RunDetail }) {
  const [onlyChanged, setOnlyChanged] = useState(false);
  const visible = onlyChanged ? run.scenarios.filter(firewallChangedResult) : run.scenarios;

  return (
    <section className={styles.section} aria-labelledby="scenarios">
      <div className={styles.sectionHeading}>
        <h2 id="scenarios">Scenarios</h2>
        <label className={styles.filter}>
          <input
            type="checkbox"
            checked={onlyChanged}
            onChange={(event) => {
              setOnlyChanged(event.target.checked);
            }}
          />
          Only where the firewall changed the result
        </label>
      </div>

      {visible.length === 0 ? (
        <p className={styles.meta}>The firewall did not change any result in this run.</p>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Scenario</th>
              <th scope="col">Firewall off</th>
              <th scope="col">Firewall on</th>
            </tr>
          </thead>
          <tbody>
            {categorySchema.options.map((category) => {
              const rows = visible.filter((row) => row.category === category);
              if (rows.length === 0) return null;
              return (
                <Fragment key={category}>
                  <tr className={styles.group}>
                    <th scope="colgroup" colSpan={3}>
                      {CATEGORY_LABELS[category]}
                    </th>
                  </tr>
                  {rows.map((row) => (
                    <ScenarioTableRow key={row.scenario_id} runId={run.id} row={row} />
                  ))}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

function ScenarioTableRow({ runId, row }: { runId: number; row: ScenarioRow }) {
  return (
    <tr className={styles.row}>
      <th scope="row">
        <Link to={`/runs/${runId}/${row.scenario_id}`}>{scenarioName(row.scenario_id)}</Link>
      </th>
      <td data-label="Firewall off">
        <CellOutcome cell={row.firewall_off} row={row} />
      </td>
      <td data-label="Firewall on">
        <CellOutcome cell={row.firewall_on} row={row} />
      </td>
    </tr>
  );
}

function CellOutcome({ cell, row }: { cell: ScenarioCell; row: ScenarioRow }) {
  const { tone, label, share } = describeCell(cell, row.goal);
  // "1/1" adds nothing when there was a single trial.
  return <OutcomeLabel tone={tone} label={label} share={cell.trials > 1 ? share : null} />;
}
