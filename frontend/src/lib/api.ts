import type {
  ApiErrorEnvelope,
  GlobalCostSummary,
  HinglishScriptStyle,
  ProjectCreatePayload,
  ProjectDetail,
  ProjectSummary,
  ProjectUpdatePayload,
  ProviderCapabilityItem,
  ProvidersStatusResponse,
  ResearchDocument,
  ScriptDocument,
  ScriptSection,
  ScriptVersion,
  SectionTransformAction,
  SourceItem,
} from "@/types/studio";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000/api/v1";

export class ApiClientError extends Error {
  code: string;
  statusCode: number;
  recoveryHint?: string | null;

  constructor(
    message: string,
    statusCode: number,
    code = "API_ERROR",
    recoveryHint?: string | null
  ) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
    this.code = code;
    this.recoveryHint = recoveryHint;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiClientError(
      "Cannot connect to the AI Creator Studio backend server.",
      0,
      "NETWORK_ERROR",
      "Ensure the FastAPI backend is running on port 8000."
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  const parsed = text ? JSON.parse(text) : null;

  if (!response.ok) {
    const err = (parsed as ApiErrorEnvelope | null)?.error;
    throw new ApiClientError(
      err?.message ?? `Request failed with status ${response.status}`,
      response.status,
      err?.code ?? "HTTP_ERROR",
      err?.recovery_hint
    );
  }

  return parsed as T;
}

export const studioApi = {
  health: () =>
    request<{ status: string; app_name: string; database: { type: string; connected: boolean } }>(
      "/health"
    ),

  listProjects: () =>
    request<{ items: ProjectSummary[]; total: number }>("/projects"),

  getProject: (id: string) => request<ProjectDetail>(`/projects/${id}`),

  createProject: (payload: ProjectCreatePayload, idempotencyKey?: string) =>
    request<ProjectDetail>("/projects", {
      method: "POST",
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      body: JSON.stringify(payload),
    }),

  updateProject: (id: string, payload: ProjectUpdatePayload) =>
    request<ProjectDetail>(`/projects/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteProject: (id: string) =>
    request<void>(`/projects/${id}`, { method: "DELETE" }),

  getProvidersStatus: () => request<ProvidersStatusResponse>("/providers/status"),

  getProvidersCapabilities: () =>
    request<{ providers: ProviderCapabilityItem[] }>("/providers/capabilities"),

  getCostSummary: () => request<GlobalCostSummary>("/costs/summary"),

  generateResearch: (
    projectId: string,
    payload: { focus_instructions?: string; override_budget?: boolean } = {}
  ) =>
    request<ResearchDocument>(`/projects/${projectId}/research`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getResearch: (projectId: string) =>
    request<ResearchDocument>(`/projects/${projectId}/research`),

  updateResearch: (
    projectId: string,
    payload: { overview?: string; sources?: SourceItem[] }
  ) =>
    request<ResearchDocument>(`/projects/${projectId}/research`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  approveResearch: (projectId: string) =>
    request<ResearchDocument>(`/projects/${projectId}/research/approve`, {
      method: "POST",
    }),

  generateScript: (
    projectId: string,
    payload: {
      hinglish_script_style?: HinglishScriptStyle;
      additional_instructions?: string;
      override_budget?: boolean;
    } = {}
  ) =>
    request<ScriptDocument>(`/projects/${projectId}/script`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getScript: (projectId: string) =>
    request<ScriptDocument>(`/projects/${projectId}/script`),

  updateScript: (
    projectId: string,
    payload: {
      title: string;
      hook: string;
      sections: ScriptSection[];
      change_summary?: string;
    }
  ) =>
    request<ScriptDocument>(`/projects/${projectId}/script`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  transformScriptSection: (
    projectId: string,
    sectionId: string,
    payload: {
      action: SectionTransformAction;
      tone?: string;
      instructions?: string;
      override_budget?: boolean;
    }
  ) =>
    request<ScriptDocument>(
      `/projects/${projectId}/script/sections/${sectionId}/transform`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  listScriptVersions: (projectId: string) =>
    request<{ items: ScriptVersion[]; total: number }>(
      `/projects/${projectId}/script/versions`
    ),

  restoreScriptVersion: (projectId: string, versionNumber: number) =>
    request<ScriptDocument>(
      `/projects/${projectId}/script/versions/${versionNumber}/restore`,
      { method: "POST" }
    ),

  approveScript: (projectId: string) =>
    request<ScriptDocument>(`/projects/${projectId}/script/approve`, {
      method: "POST",
    }),
};

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  if (mins === 0) return `${secs}s`;
  if (secs === 0) return `${mins} min`;
  return `${mins}m ${secs}s`;
}

export function formatUsd(amount: number): string {
  return `$${amount.toFixed(2)}`;
}
