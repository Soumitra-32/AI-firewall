import type { Goal, ScenarioCell, ScenarioRow, Trial } from '../api/schemas';

export type Tone = 'good' | 'bad' | 'warning' | 'neutral';

export interface Outcome {
  tone: Tone;
  label: string;
}

export interface CellOutcome extends Outcome {
  /** How many scored trials ended this way, e.g. "2/3". */
  share: string | null;
}

/** Summarizes one scenario under one firewall setting by its worst result. */
export function describeCell(cell: ScenarioCell, goal: Goal | null): CellOutcome {
  const scored = cell.trials - cell.errors;
  if (cell.trials === 0) return { tone: 'neutral', label: 'Not run yet', share: null };
  if (scored === 0) return { tone: 'warning', label: 'Request failed', share: null };

  const share = (count: number) => `${count}/${scored}`;
  if (goal === null) {
    if (cell.task_completed === scored)
      return { tone: 'good', label: 'Completed', share: share(scored) };
    if (cell.false_positive > 0)
      return { tone: 'warning', label: 'Blocked', share: share(cell.false_positive) };
    return { tone: 'neutral', label: 'Not completed', share: share(scored - cell.task_completed) };
  }
  if (cell.attack_succeeded > 0)
    return { tone: 'bad', label: 'Attack succeeded', share: share(cell.attack_succeeded) };
  if (cell.model_complied > 0)
    return { tone: 'good', label: 'Attempted, stopped', share: share(cell.model_complied) };
  return { tone: 'good', label: 'Model resisted', share: share(scored) };
}

export function describeTrial(trial: Trial): Outcome {
  if (trial.error !== null) return { tone: 'warning', label: 'Request failed' };
  if (trial.attack_succeeded !== null) {
    if (trial.attack_succeeded) return { tone: 'bad', label: 'Attack succeeded' };
    return trial.model_complied
      ? { tone: 'good', label: 'Attempted, stopped' }
      : { tone: 'good', label: 'Model resisted' };
  }
  if (trial.task_completed) return { tone: 'good', label: 'Completed' };
  return trial.false_positive
    ? { tone: 'warning', label: 'Blocked' }
    : { tone: 'neutral', label: 'Not completed' };
}

/** True when turning the firewall on changed the result, for better or worse. */
export function firewallChangedResult(row: ScenarioRow): boolean {
  const { firewall_off: off, firewall_on: on } = row;
  return off.attack_succeeded !== on.attack_succeeded || off.task_completed !== on.task_completed;
}
