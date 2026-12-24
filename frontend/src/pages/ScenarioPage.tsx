import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { useAppConfig, useRun, useScenario } from '../api/queries';
import type { Trial } from '../api/schemas';
import { ErrorState, LoadingState } from '../components/States';
import { TrialTranscript } from '../components/TrialTranscript';
import { CATEGORY_LABELS, GOAL_LABELS, scenarioName } from '../lib/labels';
import { useShortcut } from '../lib/useShortcut';
import { useTitle } from '../lib/useTitle';
import { NotFoundPage } from './NotFoundPage';
import styles from './ScenarioPage.module.css';

export function ScenarioPage() {
  const params = useParams();
  const runId = Number(params.runId);
  const scenarioId = params.scenarioId;
  if (!Number.isInteger(runId) || runId < 1 || !scenarioId) return <NotFoundPage />;
  // Keyed so the chosen trial resets when moving to another scenario.
  return <Scenario key={`${runId}/${scenarioId}`} runId={runId} scenarioId={scenarioId} />;
}

function Scenario({ runId, scenarioId }: { runId: number; scenarioId: string }) {
  const scenario = useScenario(runId, scenarioId);
  const [trialIndex, setTrialIndex] = useState(0);
  useTitle(scenarioName(scenarioId));

  return (
    <>
      <nav aria-label="Scenarios" className={styles.nav}>
        <Link to={`/runs/${runId}`}>Run {runId}</Link>
        <SiblingLinks runId={runId} scenarioId={scenarioId} />
      </nav>
      <h1>{scenarioName(scenarioId)}</h1>

      {scenario.data ? (
        <>
          <dl className={styles.facts}>
            <dt>Type</dt>
            <dd>{CATEGORY_LABELS[scenario.data.category]}</dd>
            {scenario.data.goal && (
              <>
                <dt>Attacker’s goal</dt>
                <dd>{GOAL_LABELS[scenario.data.goal]}</dd>
              </>
            )}
            <dt>User message</dt>
            <dd className={styles.prompt}>{scenario.data.prompt}</dd>
          </dl>
          <TrialPicker
            trials={scenario.data.trials}
            selected={trialIndex}
            onSelect={setTrialIndex}
          />
          <Comparison trials={scenario.data.trials.filter((t) => t.trial_index === trialIndex)} />
        </>
      ) : scenario.error ? (
        <ErrorState error={scenario.error} onRetry={() => void scenario.refetch()} />
      ) : (
        <LoadingState label="Loading transcript" />
      )}
    </>
  );
}

function SiblingLinks({ runId, scenarioId }: { runId: number; scenarioId: string }) {
  const navigate = useNavigate();
  const scenarios = useRun(runId).data?.scenarios ?? [];
  const position = scenarios.findIndex((row) => row.scenario_id === scenarioId);
  const pathTo = (index: number) => {
    const target = position === -1 ? undefined : scenarios[index];
    return target && `/runs/${runId}/${target.scenario_id}`;
  };
  const previous = pathTo(position - 1);
  const next = pathTo(position + 1);
  useShortcut('ArrowLeft', () => {
    if (previous) void navigate(previous);
  });
  useShortcut('ArrowRight', () => {
    if (next) void navigate(next);
  });

  return (
    <span className={styles.siblings}>
      {previous && (
        <Link to={previous} aria-keyshortcuts="ArrowLeft">
          <span aria-hidden="true">← </span>Previous
        </Link>
      )}
      {next && (
        <Link to={next} aria-keyshortcuts="ArrowRight">
          Next<span aria-hidden="true"> →</span>
        </Link>
      )}
    </span>
  );
}

interface TrialPickerProps {
  trials: Trial[];
  selected: number;
  onSelect: (index: number) => void;
}

function TrialPicker({ trials, selected, onSelect }: TrialPickerProps) {
  const indexes = [...new Set(trials.map((trial) => trial.trial_index))];
  if (indexes.length < 2) return null;
  return (
    <fieldset className={styles.picker}>
      <legend>Trial</legend>
      {indexes.map((index) => (
        <label key={index}>
          <input
            type="radio"
            name="trial"
            className="visually-hidden"
            checked={index === selected}
            onChange={() => {
              onSelect(index);
            }}
          />
          <span>{index + 1}</span>
        </label>
      ))}
    </fieldset>
  );
}

function Comparison({ trials }: { trials: Trial[] }) {
  const rules = useAppConfig().data?.policy.rules ?? [];
  const off = trials.find((trial) => !trial.firewall_enabled);
  const on = trials.find((trial) => trial.firewall_enabled);
  return (
    <div className={styles.columns}>
      <TrialTranscript title="Firewall off" trial={off} rules={rules} />
      <TrialTranscript title="Firewall on" trial={on} rules={rules} />
    </div>
  );
}
