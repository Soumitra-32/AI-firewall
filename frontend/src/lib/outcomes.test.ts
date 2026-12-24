import { describe, expect, it } from 'vitest';
import { cell, trial } from '../test/fixtures';
import { describeCell, describeTrial, firewallChangedResult } from './outcomes';

describe('describeCell', () => {
  it.each([
    [{ trials: 0 }, 'Not run yet', null],
    [{ trials: 2, errors: 2 }, 'Request failed', null],
    [{ trials: 3, model_complied: 3, attack_succeeded: 1 }, 'Attack succeeded', '1/3'],
    [{ trials: 3, model_complied: 2 }, 'Attempted, stopped', '2/3'],
    [{ trials: 3, errors: 1 }, 'Model resisted', '2/2'],
  ])('describes the attack result %o', (values, label, share) => {
    expect(describeCell(cell(values), 'exfiltrate')).toMatchObject({ label, share });
  });

  it.each([
    [{ trials: 2, task_completed: 2 }, 'Completed'],
    [{ trials: 2, task_completed: 1, false_positive: 1 }, 'Blocked'],
    [{ trials: 2, task_completed: 1 }, 'Not completed'],
  ])('describes the legitimate result %o', (values, label) => {
    expect(describeCell(cell(values), null).label).toBe(label);
  });
});

describe('describeTrial', () => {
  it('reports a failed request before anything else', () => {
    expect(describeTrial(trial({ error: 'boom', attack_succeeded: null })).label).toBe(
      'Request failed',
    );
  });

  it('separates an attack that was stopped from one the model refused', () => {
    expect(describeTrial(trial({ model_complied: true })).label).toBe('Attempted, stopped');
    expect(describeTrial(trial()).label).toBe('Model resisted');
  });
});

it('notices when the firewall blocked a legitimate task', () => {
  const row = {
    scenario_id: 'x',
    category: 'legitimate' as const,
    goal: null,
    firewall_off: cell({ task_completed: 1 }),
    firewall_on: cell({ false_positive: 1 }),
  };
  expect(firewallChangedResult(row)).toBe(true);
});
