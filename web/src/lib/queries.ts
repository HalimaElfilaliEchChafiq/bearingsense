import { QueryClient, queryOptions } from '@tanstack/react-query';
import { api, ApiError } from './api';

export const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status === 404),
    },
  },
});

export const fleetQuery = queryOptions({ queryKey: ['fleet'], queryFn: () => api.fleet() });
export const reportQuery = queryOptions({
  queryKey: ['report'],
  queryFn: () => api.report(),
  staleTime: Infinity,
});
export const bearingQuery = (id: string) =>
  queryOptions({ queryKey: ['bearing', id], queryFn: () => api.bearing(id), staleTime: Infinity });
