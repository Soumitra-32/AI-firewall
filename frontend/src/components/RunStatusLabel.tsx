import type { RunStatus, RunSummary } from '../api/schemas';
import { STATUS_LABELS } from '../lib/labels';
import type { Tone } from '../lib/outcomes';
import { OutcomeLabel } from './OutcomeLabel';

const TONES: Record<RunStatus, Tone> = {
  running: 'neutral',
  completed: 'good',
  failed: 'warning',
  cancelled: 'neutral',
};

export function RunStatusLabel({ run }: { run: RunSummary }) {
  const progress =
    run.status === 'completed' ? null : `${run.completed_trials}/${run.planned_trials}`;
  return <OutcomeLabel tone={TONES[run.status]} label={STATUS_LABELS[run.status]} share={progress} />;
}
