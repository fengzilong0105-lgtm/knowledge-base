import { resolveApiBase } from "./base";

export { resolveApiBase } from "./base";

const API_BASE = resolveApiBase();

import { getStoredTokens, setStoredTokens, type AuthTokens } from "../auth/storage";

export class RequestAbortedError extends Error {
  constructor() {
    super("请求已取消");
    this.name = "RequestAbortedError";
  }
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const API_ERROR_MESSAGES: Record<string, string> = {
  "Invalid email or password": "邮箱或密码错误",
  "Email already registered": "该邮箱已注册",
  "Registration is disabled": "注册功能已关闭",
  "User disabled": "账号已被禁用",
  "User not found": "未找到该邮箱对应的用户，请先完成注册",
  "User unavailable": "账号不可用",
  "Not authenticated": "请先登录",
  "Invalid refresh token": "登录状态无效，请重新登录",
  "Refresh token expired or revoked": "登录已过期，请重新登录",
  "Not a workspace member": "您不是该工作空间成员",
  "Workspace admin required": "需要工作空间管理员权限",
  "Project access denied": "无权访问该项目",
  "Project write access denied": "无权修改该项目",
  "Project owner required": "需要项目负责人权限",
  "Project admin required": "需要项目管理员权限",
  "Cannot delete project": "无法删除该项目",
  "Knowledge source not found": "知识源不存在",
  "Project not found": "项目不存在",
  "Workspace not found": "工作空间不存在",
  "Ingestion task not found": "导入任务不存在",
  "Knowledge source is not active": "知识源未启用",
  "No settings provided": "未提供配置项",
  "Invalid media path": "媒体路径无效",
  "Media path not allowed": "无权访问该媒体",
  "Media path outside storage root": "媒体路径非法",
  "Media file not found": "媒体文件不存在",
  "Invalid image file": "图片文件无效",
};

function localizeApiMessage(message: string): string {
  return API_ERROR_MESSAGES[message] ?? message;
}

function formatApiDetail(detail: unknown): string {
  if (typeof detail === "string") {
    return localizeApiMessage(detail);
  }
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item !== "object" || item === null) {
          return null;
        }
        const record = item as { loc?: unknown[]; msg?: string };
        if (!record.msg) {
          return null;
        }
        const field = Array.isArray(record.loc)
          ? record.loc.filter((part) => part !== "body").join(".")
          : "";
        return field ? `${field}: ${record.msg}` : record.msg;
      })
      .filter((part): part is string => Boolean(part));
    return parts.length > 0 ? parts.join("；") : "请求参数有误";
  }
  if (typeof detail === "object" && detail !== null) {
    return "操作失败，请稍后重试";
  }
  return String(detail);
}

function parseApiErrorBody(text: string, status: number): string {
  const trimmed = text.trim();
  if (!trimmed) {
    if (status === 401) {
      return "未授权，请重新登录";
    }
    if (status === 403) {
      return "没有权限执行此操作";
    }
    if (status === 404) {
      return "请求的资源不存在";
    }
    return `请求失败（${status}）`;
  }

  try {
    const data = JSON.parse(trimmed) as { detail?: unknown };
    if (data.detail !== undefined) {
      return formatApiDetail(data.detail);
    }
  } catch {
    // 非 JSON 响应，直接展示原文（多为中文或简短英文）
  }

  return localizeApiMessage(trimmed);
}

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

let refreshPromise: Promise<AuthTokens> | null = null;

async function refreshAuthTokens(): Promise<AuthTokens> {
  const current = getStoredTokens();
  if (!current?.refresh_token) {
    throw new ApiError("未登录", 401);
  }
  const response = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      refresh_token: current.refresh_token,
      access_token: current.access_token,
    }),
  });
  if (!response.ok) {
    const text = await response.text();
    throw new ApiError(parseApiErrorBody(text, response.status), response.status);
  }
  const data = (await response.json()) as AuthTokens & { token_type?: string; expires_in?: number };
  const tokens: AuthTokens = {
    access_token: data.access_token,
    refresh_token: data.refresh_token,
  };
  setStoredTokens(tokens);
  return tokens;
}

function buildAuthHeaders(options?: RequestInit): Headers {
  const headers = new Headers(options?.headers);
  const tokens = getStoredTokens();
  if (tokens?.access_token) {
    headers.set("Authorization", `Bearer ${tokens.access_token}`);
  }
  if (
    options?.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }
  return headers;
}

async function authenticatedFetch(
  path: string,
  options?: RequestInit,
  allowRefresh = true,
): Promise<Response> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: buildAuthHeaders(options),
  });

  if (response.status === 401 && allowRefresh && path !== "/auth/refresh" && getStoredTokens()?.refresh_token) {
    refreshPromise ??= refreshAuthTokens().finally(() => {
      refreshPromise = null;
    });
    try {
      await refreshPromise;
    } catch {
      setStoredTokens(null);
      unauthorizedHandler?.();
      throw new ApiError("登录已过期，请重新登录", 401);
    }
    return authenticatedFetch(path, options, false);
  }

  if (response.status === 401) {
    unauthorizedHandler?.();
    const text = await response.text();
    throw new ApiError(parseApiErrorBody(text, 401), 401);
  }

  return response;
}

async function request<T>(path: string, options?: RequestInit, allowRefresh = true): Promise<T> {
  try {
    const response = await authenticatedFetch(path, options, allowRefresh);

    if (!response.ok) {
      const text = await response.text();
      throw new ApiError(parseApiErrorBody(text, response.status), response.status);
    }
    if (response.status === 204) {
      return undefined as T;
    }
    return response.json();
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new RequestAbortedError();
    }
    throw err;
  }
}

export async function authFetch(path: string, options?: RequestInit): Promise<Response> {
  return authenticatedFetch(path, options);
}

export function mediaApiPath(relativePath: string): string {
  const normalized = relativePath.replace(/\\/g, "/");
  return `/media?path=${encodeURIComponent(normalized)}`;
}

export async function fetchMediaBlob(relativePath: string, signal?: AbortSignal): Promise<Blob> {
  const response = await authenticatedFetch(mediaApiPath(relativePath), { signal });
  if (!response.ok) {
    const text = await response.text();
    throw new ApiError(parseApiErrorBody(text, response.status), response.status);
  }
  return response.blob();
}

export async function openAuthenticatedMedia(relativePath: string): Promise<void> {
  const blob = await fetchMediaBlob(relativePath);
  const objectUrl = URL.createObjectURL(blob);
  const opened = window.open(objectUrl, "_blank", "noopener,noreferrer");
  if (!opened) {
    URL.revokeObjectURL(objectUrl);
    throw new ApiError("无法打开新窗口，请检查浏览器弹窗拦截设置", 400);
  }
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
}

export interface HealthResponse {
  status: string;
  service: string;
  env: string;
  dependencies: {
    redis: { status: string; detail?: string };
    qdrant: { status: string; detail?: string };
    llm: { status: string; provider?: string; model?: string; detail?: string };
    vision: { status: string; provider?: string; model?: string; detail?: string };
  };
}

export interface KnowledgeSource {
  id: number;
  project_id: number;
  created_by_user_id: number | null;
  title: string;
  source_type: string;
  status: string;
  description: string | null;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  size_bytes: number | null;
  last_imported_at: string | null;
}

export interface IngestionTask {
  id: number;
  source_id: number;
  status: string;
  rq_job_id: string | null;
  error_message: string | null;
  progress_message: string | null;
  task_metadata: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  duration_seconds: number | null;
}

export interface PaginatedSources {
  items: KnowledgeSource[];
  total: number;
}

export interface PaginatedTasks {
  items: IngestionTask[];
  total: number;
}

export function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

export function fetchSources(projectId?: number, skip = 0, limit = 50): Promise<PaginatedSources> {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  if (projectId != null) {
    params.set("project_id", String(projectId));
  }
  return request<PaginatedSources>(`/sources?${params.toString()}`);
}

export function createSource(data: {
  title: string;
  source_type: string;
  project_id?: number;
  description?: string;
  config?: Record<string, unknown>;
}): Promise<KnowledgeSource> {
  return request<KnowledgeSource>("/sources", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function uploadSource(form: FormData): Promise<KnowledgeSource> {
  return request<KnowledgeSource>("/sources/upload", {
    method: "POST",
    body: form,
  });
}

export function uploadImageSource(form: FormData): Promise<KnowledgeSource> {
  return request<KnowledgeSource>("/sources/upload-image", {
    method: "POST",
    body: form,
  });
}

export function deleteSource(id: number): Promise<void> {
  return request<void>(`/sources/${id}`, { method: "DELETE" });
}

export function fetchTasks(sourceId?: number): Promise<PaginatedTasks> {
  const query = sourceId ? `?source_id=${sourceId}` : "";
  return request<PaginatedTasks>(`/tasks${query}`);
}

export function createTask(sourceId: number): Promise<IngestionTask> {
  return request<IngestionTask>("/tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source_id: sourceId }),
  });
}

export interface SearchHit {
  chunk_id: number;
  document_id: number;
  source_id: number;
  score: number;
  vector_score: number | null;
  keyword_score: number | null;
  rerank_score: number | null;
  hybrid_score: number | null;
  match_reason: string | null;
  content: string;
  title: string;
  source_type: string;
  file_path: string | null;
  chunk_metadata: Record<string, unknown>;
}

export interface SearchFilters {
  source_id?: number;
  source_ids?: number[];
  source_type?: string;
  source_types?: string[];
  modality?: string;
  modalities?: string[];
  document_id?: number;
  project?: string;
}

export interface SearchResponse {
  query: string;
  rerank_applied: boolean;
  hybrid_applied: boolean;
  dedup_applied: boolean;
  filters_applied: Record<string, unknown>;
  total_candidates: number;
  dedup_removed: number;
  hits: SearchHit[];
}

export interface SearchOptions {
  source_types: string[];
  modalities: string[];
  projects: string[];
  sources: Array<{ id: number; title: string; source_type: string }>;
}

export function searchKnowledge(
  query: string,
  options?: {
    limit?: number;
    filters?: SearchFilters;
    useRerank?: boolean;
    useHybrid?: boolean;
    useDedup?: boolean;
    signal?: AbortSignal;
  },
): Promise<SearchResponse> {
  const limit = options?.limit ?? 10;
  return request<SearchResponse>("/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query,
      limit,
      source_id: options?.filters?.source_id,
      filters: options?.filters,
      use_rerank: options?.useRerank,
      use_hybrid: options?.useHybrid,
      use_dedup: options?.useDedup,
    }),
    signal: options?.signal,
  });
}

export function fetchSearchOptions(): Promise<SearchOptions> {
  return request<SearchOptions>("/search/options");
}

export function runRetrievalEval(data?: Record<string, unknown>): Promise<{
  total_cases: number;
  passed_cases: number;
  pass_rate: number;
  results: Array<{
    case_id: string;
    query: string;
    hit_count: number;
    passed: boolean;
    matched_source_ids: number[];
    matched_keywords: string[];
    top_titles: string[];
  }>;
}> {
  return request("/search/eval", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data ?? {}),
  });
}

export interface ActionItem {
  title: string;
  description: string;
  priority: "high" | "medium" | "low";
}

export interface RiskItem {
  description: string;
  severity: "high" | "medium" | "low";
  mitigation: string | null;
}

export interface EvidenceCitation {
  evidence_index: number;
  quote: string | null;
  relevance: string;
}

export interface AdviceStructured {
  conclusion: string;
  summary: string;
  rationale: string[];
  action_items: ActionItem[];
  risks: RiskItem[];
  evidence_citations: EvidenceCitation[];
}

export interface AdviceEvidenceItem {
  citation_index: number;
  chunk_id: number;
  document_id: number;
  source_id: number;
  score: number;
  vector_score: number | null;
  rerank_score: number | null;
  content: string;
  title: string;
  source_type: string;
  file_path: string | null;
  chunk_metadata: Record<string, unknown>;
  cited: boolean;
}

export interface AdviceReportMetadata {
  llm_provider: string;
  llm_model: string;
  rerank_applied: boolean;
  evidence_count: number;
  generation_attempts: number;
  degraded: boolean;
  structured: AdviceStructured | null;
}

export interface AdviceReport {
  id: number | null;
  query: string;
  content: string;
  evidence: AdviceEvidenceItem[];
  report_metadata: AdviceReportMetadata;
  created_at: string | null;
}

export interface AdviceReportListItem {
  id: number;
  query: string;
  summary: string;
  evidence_count: number;
  llm_provider: string;
  llm_model: string;
  degraded: boolean;
  created_at: string;
}

export interface PaginatedAdviceReports {
  items: AdviceReportListItem[];
  total: number;
}

export function generateAdvice(
  data: {
    query: string;
    source_id?: number;
    evidence_limit?: number;
    use_rerank?: boolean;
    save?: boolean;
  },
  signal?: AbortSignal,
): Promise<AdviceReport> {
  return request<AdviceReport>("/advice", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    signal,
  });
}

export interface AdviceStreamCallbacks {
  onStatus?: (phase: string) => void;
  onEvidence?: (evidence: AdviceEvidenceItem[], rerankApplied: boolean) => void;
  onDelta?: (content: string) => void;
  onDone?: (report: AdviceReport) => void;
  onError?: (message: string) => void;
}

function parseSseBlock(block: string): { event: string; data: string } | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }
  if (!dataLines.length) {
    return null;
  }
  return { event, data: dataLines.join("\n") };
}

export async function generateAdviceStream(
  data: {
    query: string;
    source_id?: number;
    evidence_limit?: number;
    use_rerank?: boolean;
    use_hybrid?: boolean;
    use_dedup?: boolean;
    save?: boolean;
  },
  callbacks: AdviceStreamCallbacks,
  signal?: AbortSignal,
): Promise<AdviceReport | null> {
  let response: Response;
  try {
    response = await authFetch("/advice/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new RequestAbortedError();
    }
    throw err;
  }

  if (!response.ok) {
    const text = await response.text();
    throw new ApiError(parseApiErrorBody(text, response.status), response.status);
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new ApiError("流式响应不可用", 502);
  }

  const decoder = new TextDecoder();
  let buffer = "";
  let finalReport: AdviceReport | null = null;

  const dispatch = (event: string, rawData: string) => {
    const parsed = JSON.parse(rawData) as Record<string, unknown>;
    switch (event) {
      case "status":
        callbacks.onStatus?.(String(parsed.phase ?? ""));
        break;
      case "evidence":
        callbacks.onEvidence?.(
          (parsed.evidence as AdviceEvidenceItem[]) ?? [],
          Boolean(parsed.rerank_applied),
        );
        break;
      case "delta":
        callbacks.onDelta?.(String(parsed.content ?? ""));
        break;
      case "done":
        finalReport = parsed as unknown as AdviceReport;
        callbacks.onDone?.(finalReport);
        break;
      case "error":
        callbacks.onError?.(String(parsed.message ?? "生成失败"));
        throw new ApiError(String(parsed.message ?? "生成失败"), 502);
      default:
        break;
    }
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";
      for (const part of parts) {
        const block = parseSseBlock(part);
        if (block) {
          dispatch(block.event, block.data);
        }
      }
    }
    const tail = parseSseBlock(buffer);
    if (tail) {
      dispatch(tail.event, tail.data);
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new RequestAbortedError();
    }
    throw err;
  }

  return finalReport;
}

export function fetchAdviceReports(skip = 0, limit = 50): Promise<PaginatedAdviceReports> {
  return request<PaginatedAdviceReports>(`/advice?skip=${skip}&limit=${limit}`);
}

export function fetchAdviceReport(id: number): Promise<AdviceReport> {
  return request<AdviceReport>(`/advice/${id}`);
}

export function deleteAdviceReport(id: number): Promise<void> {
  return request<void>(`/advice/${id}`, { method: "DELETE" });
}

export async function exportAdviceReport(id: number): Promise<void> {
  const response = await authFetch(`/advice/${id}/export`);
  if (!response.ok) {
    const text = await response.text();
    throw new ApiError(parseApiErrorBody(text, response.status), response.status);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `advice-report-${id}.md`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export interface LlmSettings {
  provider: "ollama" | "openai";
  model: string;
  temperature: number;
  max_tokens: number;
  ollama_base_url: string;
  openai_base_url: string;
  openai_api_key_configured: boolean;
  openai_api_key_masked: string | null;
  source: "runtime" | "env";
}

export interface LlmTestResult {
  status: string;
  provider: string;
  model: string;
  detail?: string | null;
}

export function fetchLlmSettings(): Promise<LlmSettings> {
  return request<LlmSettings>("/settings/llm");
}

export function updateLlmSettings(data: Record<string, unknown>): Promise<LlmSettings> {
  return request<LlmSettings>("/settings/llm", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function resetLlmSettings(): Promise<LlmSettings> {
  return request<LlmSettings>("/settings/llm", { method: "DELETE" });
}

export function testLlmSettings(
  data?: Record<string, unknown>,
  signal?: AbortSignal,
): Promise<LlmTestResult> {
  return request<LlmTestResult>("/settings/llm/test", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data ?? {}),
    signal,
  });
}

export function fetchOllamaModels(baseUrl?: string): Promise<{ models: string[]; base_url: string }> {
  const query = baseUrl ? `?base_url=${encodeURIComponent(baseUrl)}` : "";
  return request(`/settings/llm/ollama-models${query}`);
}

export interface VisionSettings {
  enabled: boolean;
  provider: "ollama" | "openai" | "none";
  model: string;
  temperature: number;
  max_tokens: number;
  ollama_base_url: string;
  openai_base_url: string;
  openai_api_key_configured: boolean;
  openai_api_key_masked: string | null;
  ocr_provider: "paddleocr" | "tesseract" | "none";
  ocr_lang: string;
  source: "runtime" | "env";
}

export function fetchVisionSettings(): Promise<VisionSettings> {
  return request<VisionSettings>("/settings/vision");
}

export function updateVisionSettings(data: Record<string, unknown>): Promise<VisionSettings> {
  return request<VisionSettings>("/settings/vision", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function resetVisionSettings(): Promise<VisionSettings> {
  return request<VisionSettings>("/settings/vision", { method: "DELETE" });
}

export function testVisionSettings(
  data?: Record<string, unknown>,
  signal?: AbortSignal,
): Promise<{ status: string; provider: string; model: string; detail?: string | null }> {
  return request("/settings/vision/test", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data ?? {}),
    signal,
  });
}

export interface ProjectSummary {
  id: number;
  name: string;
  slug: string;
  role: string | null;
}

export interface WorkspaceSummary {
  id: number;
  name: string;
  slug: string;
  role: string;
}

export interface UserMe {
  id: number;
  email: string;
  display_name: string;
  identity_provider: string;
  status: string;
  created_at: string;
  workspace_id: number | null;
  workspace_role: string | null;
  workspaces: WorkspaceSummary[];
  projects: ProjectSummary[];
  auth_enabled: boolean;
  auth_bypass: boolean;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface Project {
  id: number;
  workspace_id: number;
  name: string;
  slug: string;
  description: string | null;
  created_at: string;
  role: string | null;
}

export interface PaginatedProjects {
  items: Project[];
  total: number;
}

export interface ProjectMember {
  user_id: number;
  email: string;
  display_name: string;
  role: string;
}

export function login(data: { email: string; password: string }): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function register(data: {
  email: string;
  password: string;
  display_name: string;
}): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function logout(refreshToken?: string): Promise<void> {
  return request<void>("/auth/logout", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken ?? getStoredTokens()?.refresh_token }),
  });
}

export function fetchMe(): Promise<UserMe> {
  return request<UserMe>("/auth/me");
}

export function switchWorkspace(workspaceId: number): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/switch-workspace", {
    method: "POST",
    body: JSON.stringify({ workspace_id: workspaceId }),
  });
}

export function fetchProjects(skip = 0, limit = 100): Promise<PaginatedProjects> {
  return request<PaginatedProjects>(`/projects?skip=${skip}&limit=${limit}`);
}

export function createProject(data: {
  name: string;
  slug?: string;
  description?: string;
}): Promise<Project> {
  return request<Project>("/projects", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function fetchProject(projectId: number): Promise<Project> {
  return request<Project>(`/projects/${projectId}`);
}

export function fetchProjectMembers(projectId: number): Promise<{ items: ProjectMember[]; total: number }> {
  return request(`/projects/${projectId}/members`);
}

export function addProjectMember(
  projectId: number,
  data: { email: string; role: string },
): Promise<ProjectMember> {
  return request(`/projects/${projectId}/members`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function removeProjectMember(projectId: number, userId: number): Promise<void> {
  return request<void>(`/projects/${projectId}/members/${userId}`, { method: "DELETE" });
}

export interface AuditLogItem {
  id: number;
  workspace_id: number;
  actor_user_id: number | null;
  actor_display_name: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  detail: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface PaginatedAuditLogs {
  items: AuditLogItem[];
  total: number;
}

export function fetchAuditLogs(params: {
  skip?: number;
  limit?: number;
  action?: string;
  resource_type?: string;
  actor_user_id?: number;
} = {}): Promise<PaginatedAuditLogs> {
  const query = new URLSearchParams();
  if (params.skip != null) query.set("skip", String(params.skip));
  if (params.limit != null) query.set("limit", String(params.limit));
  if (params.action) query.set("action", params.action);
  if (params.resource_type) query.set("resource_type", params.resource_type);
  if (params.actor_user_id != null) query.set("actor_user_id", String(params.actor_user_id));
  const qs = query.toString();
  return request<PaginatedAuditLogs>(`/audit-logs${qs ? `?${qs}` : ""}`);
}
