import { z } from 'zod';

const TIMEOUT_MS = 20_000;

export class ApiError extends Error {
  readonly status: number | null;

  constructor(message: string, status: number | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const errorBodySchema = z.object({ detail: z.string() });

/** Fetches JSON and validates it. Every failure becomes an ApiError with a readable message. */
export async function request<T>(
  schema: z.ZodType<T>,
  path: string,
  options: { method?: 'GET' | 'POST'; body?: unknown } = {},
): Promise<T> {
  const init: RequestInit = {
    method: options.method ?? 'GET',
    signal: AbortSignal.timeout(TIMEOUT_MS),
  };
  if (options.body !== undefined) {
    init.body = JSON.stringify(options.body);
    init.headers = { 'Content-Type': 'application/json' };
  }

  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch (error) {
    const timedOut = error instanceof DOMException && error.name === 'TimeoutError';
    throw new ApiError(
      timedOut
        ? 'The server took too long to answer.'
        : 'Cannot reach the server. Check that "firewall-lab serve" is running.',
    );
  }

  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const parsed = errorBodySchema.safeParse(body);
    throw new ApiError(
      parsed.success ? parsed.data.detail : `The server returned an error (${response.status}).`,
      response.status,
    );
  }

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    throw new ApiError(
      'The server sent data this dashboard does not understand. Rebuild both.',
      response.status,
    );
  }
  return parsed.data;
}
