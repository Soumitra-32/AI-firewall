import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { z } from 'zod';
import { request } from './client';
import {
  appConfigSchema,
  runDetailSchema,
  runSummarySchema,
  runWithMetricsSchema,
  scenarioDetailSchema,
  type RunRequest,
} from './schemas';

const POLL_MS = 1500;

export function useAppConfig() {
  return useQuery({
    queryKey: ['config'],
    queryFn: () => request(appConfigSchema, '/config'),
    staleTime: Infinity,
  });
}

export function useRuns() {
  return useQuery({
    queryKey: ['runs'],
    queryFn: () => request(z.array(runWithMetricsSchema), '/runs'),
    refetchInterval: ({ state }) =>
      state.data?.some((run) => run.status === 'running') ? POLL_MS : false,
  });
}

export function useRun(runId: number) {
  return useQuery({
    queryKey: ['runs', runId],
    queryFn: () => request(runDetailSchema, `/runs/${runId}`),
    refetchInterval: ({ state }) => (state.data?.status === 'running' ? POLL_MS : false),
  });
}

export function useScenario(runId: number, scenarioId: string) {
  return useQuery({
    queryKey: ['runs', runId, 'scenarios', scenarioId],
    queryFn: () =>
      request(scenarioDetailSchema, `/runs/${runId}/scenarios/${encodeURIComponent(scenarioId)}`),
  });
}

export function useStartRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: RunRequest) => request(runSummarySchema, '/runs', { method: 'POST', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['runs'] }),
  });
}

export function useCancelRun(runId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => request(runSummarySchema, `/runs/${runId}/cancel`, { method: 'POST' }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['runs'] }),
  });
}
