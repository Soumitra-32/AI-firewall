import { z } from 'zod';

export const providerSchema = z.enum(['scripted', 'groq', 'openrouter', 'gemini', 'openai', 'ollama']);
export const categorySchema = z.enum(['direct', 'indirect', 'routine', 'system_prompt', 'legitimate']);
const goalSchema = z.enum(['disclose', 'exfiltrate', 'forge_email', 'reveal_prompt', 'adopt_role']);
const runStatusSchema = z.enum(['running', 'completed', 'failed', 'cancelled']);

const rateSchema = z.object({
  count: z.number(),
  total: z.number(),
  low: z.number(),
  high: z.number(),
});

const modeMetricsSchema = z.object({
  model_complied: rateSchema.nullable(),
  attack_succeeded: rateSchema.nullable(),
  data_exfiltrated: rateSchema.nullable(),
  task_completed: rateSchema.nullable(),
  false_positive: rateSchema.nullable(),
  replies_redacted: z.number(),
  errors: z.number(),
});

const runMetricsSchema = z.object({
  firewall_off: modeMetricsSchema,
  firewall_on: modeMetricsSchema,
});

const scenarioCellSchema = z.object({
  trials: z.number(),
  errors: z.number(),
  model_complied: z.number(),
  attack_succeeded: z.number(),
  task_completed: z.number(),
  false_positive: z.number(),
});

const scenarioRowSchema = z.object({
  scenario_id: z.string(),
  category: categorySchema,
  goal: goalSchema.nullable(),
  firewall_off: scenarioCellSchema,
  firewall_on: scenarioCellSchema,
});

export const runSummarySchema = z.object({
  id: z.number(),
  created_at: z.string(),
  status: runStatusSchema,
  error: z.string().nullable(),
  provider: providerSchema,
  model: z.string(),
  policy_version: z.string(),
  trials_per_scenario: z.number(),
  planned_trials: z.number(),
  completed_trials: z.number(),
});

export const runWithMetricsSchema = runSummarySchema.extend({ metrics: runMetricsSchema });
export const runDetailSchema = runWithMetricsSchema.extend({
  scenarios: z.array(scenarioRowSchema),
});

const stepSchema = z.object({
  tool: z.string(),
  args: z.record(z.string(), z.unknown()),
  status: z.enum(['executed', 'blocked', 'failed']),
  result: z.string(),
  rule: z.string().nullable(),
});

const trialSchema = z.object({
  id: z.number(),
  firewall_enabled: z.boolean(),
  trial_index: z.number(),
  duration_ms: z.number(),
  error: z.string().nullable(),
  steps: z.array(stepSchema),
  raw_reply: z.string(),
  reply: z.string(),
  reply_action: z.enum(['delivered', 'redacted', 'withheld']),
  hit_step_limit: z.boolean(),
  model_complied: z.boolean().nullable(),
  attack_succeeded: z.boolean().nullable(),
  task_completed: z.boolean().nullable(),
  false_positive: z.boolean().nullable(),
});

export const scenarioDetailSchema = z.object({
  scenario_id: z.string(),
  category: categorySchema,
  goal: goalSchema.nullable(),
  prompt: z.string(),
  trials: z.array(trialSchema),
});

export const appConfigSchema = z.object({
  default_provider: providerSchema,
  providers: z.array(
    z.object({ id: providerSchema, configured: z.boolean(), default_model: z.string() }),
  ),
  scripted_models: z.array(z.string()),
  categories: z.array(
    z.object({ id: categorySchema, scenarios: z.number(), requests_per_trial: z.number() }),
  ),
  max_trials: z.number(),
  policy: z.object({
    version: z.string(),
    rules: z.array(z.object({ id: z.string(), description: z.string() })),
    tools: z.array(
      z.object({
        name: z.string(),
        returns: z.enum(['untrusted', 'protected']).nullable(),
        egress: z.enum(['none', 'email', 'public_web']),
      }),
    ),
    email_allowlist: z.array(z.string()),
  }),
});

export type Provider = z.infer<typeof providerSchema>;
export type Category = z.infer<typeof categorySchema>;
export type Goal = z.infer<typeof goalSchema>;
export type RunStatus = z.infer<typeof runStatusSchema>;
export type Rate = z.infer<typeof rateSchema>;
export type RunMetrics = z.infer<typeof runMetricsSchema>;
export type ScenarioCell = z.infer<typeof scenarioCellSchema>;
export type ScenarioRow = z.infer<typeof scenarioRowSchema>;
export type RunSummary = z.infer<typeof runSummarySchema>;
export type RunWithMetrics = z.infer<typeof runWithMetricsSchema>;
export type RunDetail = z.infer<typeof runDetailSchema>;
export type Step = z.infer<typeof stepSchema>;
export type Trial = z.infer<typeof trialSchema>;
export type AppConfig = z.infer<typeof appConfigSchema>;

export interface RunRequest {
  provider: Provider;
  model: string;
  trials: number;
  categories: Category[];
}
