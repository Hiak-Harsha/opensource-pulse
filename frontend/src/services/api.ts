import type {
  DashboardStats,
  DigestResponse,
  HealthResponse,
  Opportunity,
  Organization,
  PaginatedSignals,
  Source,
  SyncRun,
} from "../types/api";

const API_BASE = "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`HTTP ${resp.status}: ${text || resp.statusText}`);
  }
  if (resp.status === 204) {
    return undefined as T;
  }
  return (await resp.json()) as T;
}

export const api = {
  getHealth: () => request<HealthResponse>("/health"),
  getStats: () => request<DashboardStats>("/dashboard/stats"),
  getOrganizations: () => request<Organization[]>("/organizations"),
  createOrganization: (body: {
    id: string;
    name: string;
    description?: string;
    website?: string;
    tags?: string[];
  }) => request<Organization>("/organizations", { method: "POST", body: JSON.stringify(body) }),
  getSources: () => request<Source[]>("/sources"),
  createSource: (body: {
    organization_id: string;
    name: string;
    source_type: string;
    config_json: Record<string, unknown>;
    polling_interval: number;
  }) => request<Source>("/sources", { method: "POST", body: JSON.stringify(body) }),
  toggleSource: (id: number, enabled: boolean) =>
    request<Source>(`/sources/${id}`, { method: "PATCH", body: JSON.stringify({ enabled }) }),
  validateSource: (id: number) =>
    request<{ healthy: boolean; message: string; http_status: number | null }>(
      `/sources/${id}/validate`,
      { method: "POST" }
    ),
  triggerSync: (organization_id?: string) =>
    request<SyncRun>("/sync", {
      method: "POST",
      body: JSON.stringify(organization_id ? { organization_id } : {}),
    }),
  getSyncRuns: () => request<SyncRun[]>("/sync/runs"),
  getSignals: (params: Record<string, string | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<PaginatedSignals>(`/signals${suffix}`);
  },
  getOpportunities: (params?: Record<string, string | undefined>) => {
    const qs = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        if (v) qs.set(k, v);
      });
    }
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<Opportunity[]>(`/opportunities${suffix}`);
  },
  getDigest: (period: "daily" | "weekly" = "daily") =>
    request<DigestResponse>(`/digest/${period}`),
  submitFeedback: (body: {
    signal_id?: number;
    opportunity_id?: number;
    feedback_type: string;
    comment?: string;
  }) => request("/feedback", { method: "POST", body: JSON.stringify(body) }),
};
