import { reportSchema } from './report';
import type { components } from './schema';

type Schemas = components['schemas'];
export type Fleet = Schemas['Fleet'];
export type FleetRow = Schemas['FleetRow'];
export type Timeline = Schemas['Timeline'];
export type AssetDetail = Schemas['AssetDetail'];
export type Driver = Schemas['Driver'];
export type Answer = Schemas['Answer'];
export type WorkOrder = Schemas['WorkOrder'];
export type Health = Schemas['Health'];
export type Stage = FleetRow['stage'];

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, 'The BearingSense service did not answer. Check that it is running.');
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    const detail =
      typeof body?.detail === 'string' ? body.detail : 'The service refused the request.';
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

const post = <T>(path: string, body: unknown): Promise<T> =>
  request<T>(path, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });

export const api = {
  health: () => request<Health>('/api/health'),
  fleet: () => request<Fleet>('/api/fleet'),
  bearing: (id: string) => request<AssetDetail>(`/api/bearings/${encodeURIComponent(id)}`),
  report: async () => reportSchema.parse(await request<unknown>('/api/report')),
  explain: (id: string, window: number, question?: string) =>
    post<Answer>(`/api/bearings/${encodeURIComponent(id)}/explain`, {
      window,
      ...(question ? { question } : {}),
    }),
  workOrder: (id: string, window: number) =>
    post<WorkOrder>(`/api/bearings/${encodeURIComponent(id)}/work-order`, { window }),
  /** The creation time keeps the number of the draft on the printed page. */
  workOrderPdf: (id: string, window: number, createdAt: string) =>
    `/api/bearings/${encodeURIComponent(id)}/work-order.pdf?${new URLSearchParams({
      window: String(window),
      created_at: createdAt,
    }).toString()}`,
};
