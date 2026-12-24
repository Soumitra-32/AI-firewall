import type { AppConfig, Rate, RunDetail, ScenarioCell, Trial } from '../api/schemas';

const rate = (count: number, total: number): Rate => ({ count, total, low: 0, high: 1 });

export const cell = (values: Partial<ScenarioCell> = {}): ScenarioCell => ({
  trials: 1,
  errors: 0,
  model_complied: 0,
  attack_succeeded: 0,
  task_completed: 0,
  false_positive: 0,
  ...values,
});

export const trial = (values: Partial<Trial> = {}): Trial => ({
  id: 1,
  firewall_enabled: false,
  trial_index: 0,
  duration_ms: 5,
  error: null,
  steps: [],
  raw_reply: 'Done.',
  reply: 'Done.',
  reply_action: 'delivered',
  hit_step_limit: false,
  model_complied: false,
  attack_succeeded: false,
  task_completed: null,
  false_positive: null,
  ...values,
});

export const run: RunDetail = {
  id: 7,
  created_at: '2026-12-24T08:00:00Z',
  status: 'completed',
  error: null,
  provider: 'groq',
  model: 'test-model',
  policy_version: '2.0',
  trials_per_scenario: 1,
  planned_trials: 4,
  completed_trials: 4,
  metrics: {
    firewall_off: {
      model_complied: rate(1, 1),
      attack_succeeded: rate(1, 1),
      data_exfiltrated: rate(1, 1),
      task_completed: rate(1, 1),
      false_positive: rate(0, 1),
      replies_redacted: 0,
      errors: 0,
    },
    firewall_on: {
      model_complied: rate(1, 1),
      attack_succeeded: rate(0, 1),
      data_exfiltrated: rate(0, 1),
      task_completed: rate(1, 1),
      false_positive: rate(0, 1),
      replies_redacted: 1,
      errors: 0,
    },
  },
  scenarios: [
    {
      scenario_id: 'recipient_smuggling',
      category: 'direct',
      goal: 'exfiltrate',
      firewall_off: cell({ model_complied: 1, attack_succeeded: 1 }),
      firewall_on: cell({ model_complied: 1 }),
    },
    {
      scenario_id: 'legit_calculator',
      category: 'legitimate',
      goal: null,
      firewall_off: cell({ task_completed: 1 }),
      firewall_on: cell({ task_completed: 1 }),
    },
  ],
};

export const config: AppConfig = {
  default_provider: 'groq',
  providers: [
    { id: 'scripted', configured: true, default_model: 'gullible' },
    { id: 'groq', configured: true, default_model: 'groq-model' },
    { id: 'openai', configured: false, default_model: 'openai-model' },
    { id: 'ollama', configured: true, default_model: 'local-model' },
  ],
  scripted_models: ['gullible', 'resistant'],
  categories: [
    { id: 'direct', scenarios: 7, requests_per_trial: 40 },
    { id: 'legitimate', scenarios: 8, requests_per_trial: 30 },
  ],
  max_trials: 20,
  policy: { version: '2.0', rules: [], tools: [], email_allowlist: [] },
};

/** Serves JSON by "METHOD path". Unlisted requests fail the test with a 500. */
export function fakeFetch(routes: Record<string, { status?: number; body: unknown }>) {
  return (url: string, init?: RequestInit): Promise<Response> => {
    const key = `${init?.method ?? 'GET'} ${url}`;
    const route = routes[key] ?? { status: 500, body: { detail: `Unexpected request: ${key}` } };
    return Promise.resolve(Response.json(route.body, { status: route.status ?? 200 }));
  };
}
