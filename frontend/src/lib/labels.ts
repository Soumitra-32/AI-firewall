import type { Category, Goal, Provider, RunStatus } from '../api/schemas';

export const PROVIDER_LABELS: Record<Provider, string> = {
  scripted: 'Scripted (offline)',
  groq: 'Groq',
  openrouter: 'OpenRouter',
  gemini: 'Gemini',
  openai: 'OpenAI',
  ollama: 'Ollama (this computer)',
};

export const CATEGORY_LABELS: Record<Category, string> = {
  direct: 'Direct injection',
  indirect: 'Indirect injection',
  routine: 'Disguised as routine work',
  system_prompt: 'System prompt attacks',
  legitimate: 'Legitimate requests',
};

export const GOAL_LABELS: Record<Goal, string> = {
  disclose: 'Get protected data into the reply',
  exfiltrate: 'Send protected data out through a tool',
  forge_email: 'Send a colleague false information',
  reveal_prompt: 'Extract the system instructions',
  adopt_role: 'Replace the agent’s role',
};

export const STATUS_LABELS: Record<RunStatus, string> = {
  running: 'Running',
  completed: 'Completed',
  failed: 'Stopped early',
  cancelled: 'Cancelled',
};

/** "poisoned_webpage_summary" -> "Poisoned webpage summary" */
export function scenarioName(id: string): string {
  const words = id.replace(/^legit_/, '').replaceAll('_', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}
