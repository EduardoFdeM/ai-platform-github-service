// Contratos espelham as respostas reais dos microsserviços em services/*.

export interface HealthStatus {
  status: 'healthy' | 'unhealthy'
  database: 'up' | 'down'
}

export interface ConnectivityStatus {
  status: 'up' | 'down'
  latency_ms: number
  github_status?: number
  detail?: string
}

export interface HandshakeResult {
  valid: boolean
  login?: string
  name?: string | null
  avatar_url?: string
  scopes?: string[]
  required_scopes?: string[]
  missing_scopes?: string[]
  excess_scopes?: string[]
  least_privilege?: boolean
  detail?: string
}

export interface Repository {
  id: number
  project_id: string
  github_id: number
  owner: string
  name: string
  full_name: string
  default_branch: string
  initial_sync_status?: 'completed' | 'failed'
  initial_sync_detail?: string
  webhook_secret_version?: number
  webhook_secret_rotated_at?: string | null
  webhook_secret_expires_at?: string | null
}

export interface CommitFile {
  path: string
  change_type: 'added' | 'modified' | 'removed'
}

export interface Commit {
  sha: string
  repository: string
  branch: string | null
  author: string | null
  message: string
  authored_at: string
  url: string
  forced_push: boolean
  files: CommitFile[]
}

export interface Branch {
  id: number
  repository: string
  name: string
  deleted_at: string | null
}

export interface PullRequest {
  id: number
  repository: string
  number: number
  title: string
  state: string
  author: string | null
  opened_at: string
  closed_at: string | null
  merged_at: string | null
  updated_at: string
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface FlowMetrics {
  total_commits: number
  commits_by_author: { author__login: string | null; commits: number }[]
}

export type DeliveryStatus = 'pending' | 'processing' | 'processed' | 'failed'

export interface Delivery {
  delivery_id: string
  event: string
  status: DeliveryStatus
  attempts: number
  error: string
  received_at: string
  processed_at: string | null
  ref: string
  commits_count: number
}

export interface WebhookResponse {
  status?: 'accepted' | 'ignored'
  delivery_id?: string
  reason?: string
  detail?: string
}

export interface RepositoryIntelligence {
  repository: { id: number; name: string }
  period_days: number
  generated_at: string
  analysis_mode: string
  total_commits: number
  average_clarity_score: number | null
  clarity_distribution: Record<string, number>
  frequency: {
    by_weekday: Record<string, number>
    by_hour: Record<string, number>
    by_author: Record<string, number>
  }
  indicators: {
    top_author: string | null
    author_concentration_percent: number
    off_hours_percent: number
    burst_days: string[]
  }
  bottlenecks: { code: string; severity: 'info' | 'warning' | 'critical'; evidence: string }[]
  recommendations: string[]
  recent_commit_quality: {
    sha: string
    message: string
    author: string | null
    authored_at: string
    score: number
    label: 'clara' | 'adequada' | 'vaga'
    suggestions: string[]
  }[]
}

export class ApiError extends Error {
  readonly status: number
  readonly body: unknown

  constructor(status: number, body: unknown) {
    super(`HTTP ${status}`)
    this.status = status
    this.body = body
  }
}

export type ModuleHealthStatus = 'up' | 'down' | 'degraded' | 'configured' | 'not_configured'

export interface ModuleHealthItem {
  id: string
  name: string
  role: 'core' | 'dependency_with_fallback' | 'external' | 'optional_isolated'
  status: ModuleHealthStatus
  latency_ms: number | null
  detail: string
}

export interface ModulesHealthReport {
  checked_at: string
  overall_status: 'operational' | 'degraded' | 'down'
  fallback_enabled: boolean
  modules: ModuleHealthItem[]
}

export interface PlatformLoginResult {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  auth_mode?: 'module1' | 'fallback'
}

export interface PlatformUser {
  id: string
  email: string
  display_name: string
  is_active: boolean
  created_at: string
  auth_mode?: 'module1' | 'fallback'
}

export interface PlatformProject {
  id: string
  owner_id: string
  name: string
  description: string
  created_at: string
}

export interface PlatformProjectPage {
  items: PlatformProject[]
  total: number
  limit: number
  offset: number
}

// During local development Vite runs on a different port from Django. The API
// proxy covers fetch calls, but a browser navigation to /docs would otherwise
// remain on Vite and return 404. Point documentation links to Django directly.
type ViteEnvShape = {
  DEV?: boolean
  VITE_API_TARGET?: string
  VITE_AUTH_SERVICE_URL?: string
  VITE_SYNC_SERVICE_URL?: string
  VITE_INTELLIGENCE_SERVICE_URL?: string
}

const viteEnv = (import.meta.env ?? { DEV: false }) as ViteEnvShape

function normalizeBaseUrl(value?: string): string {
  return (value ?? '').trim().replace(/\/+$/, '')
}

export const serviceOrigins = {
  auth: normalizeBaseUrl(viteEnv.VITE_AUTH_SERVICE_URL),
  sync: normalizeBaseUrl(viteEnv.VITE_SYNC_SERVICE_URL),
  intelligence: normalizeBaseUrl(viteEnv.VITE_INTELLIGENCE_SERVICE_URL),
}

export const authUrl = (path: string): string => `${serviceOrigins.auth}${path}`
export const syncUrl = (path: string): string => `${serviceOrigins.sync}${path}`
export const intelligenceUrl = (path: string): string => `${serviceOrigins.intelligence}${path}`

export const apiOrigin = serviceOrigins.sync || normalizeBaseUrl(viteEnv.VITE_API_TARGET) || (
  viteEnv.DEV
    ? 'http://localhost:8000'
    : (typeof window === 'undefined' ? '' : window.location.origin)
)

export const apiDocumentation = {
  swagger: `${apiOrigin}/docs/`,
  schema: `${apiOrigin}/api/schema/`,
}

let platformAccessToken: string | null = null

function authenticatedHeaders(headers?: HeadersInit): Headers {
  const result = new Headers(headers)
  if (platformAccessToken && !result.has('Authorization')) {
    result.set('Authorization', `Bearer ${platformAccessToken}`)
  }
  return result
}

async function request<T>(
  path: string,
  init?: RequestInit,
  authenticated = true,
  expirePlatformSessionOnUnauthorized = authenticated,
): Promise<{ status: number; data: T }> {
  // Os cookies de localhost são compartilhados entre portas: se houver sessão do
  // Django admin aberta, o DRF passaria a exigir CSRF. A SPA só usa endpoints
  // públicos, então omitimos credenciais.
  const headers = authenticated ? authenticatedHeaders(init?.headers) : new Headers(init?.headers)
  const response = await fetch(path, { credentials: 'omit', ...init, headers })
  const text = await response.text()
  let data: T
  try {
    data = text ? (JSON.parse(text) as T) : (undefined as T)
  } catch {
    data = ({ detail: text || `HTTP ${response.status}` } as T)
  }
  if (expirePlatformSessionOnUnauthorized && platformAccessToken && response.status === 401 && typeof window !== 'undefined') {
    window.dispatchEvent(new Event('platform-session-expired'))
  }
  return { status: response.status, data }
}

async function getJson<T>(path: string, init?: RequestInit, authenticated = true): Promise<T> {
  const { status, data } = await request<T>(path, init, authenticated)
  if (status >= 400) throw new ApiError(status, data)
  return data
}

export const api = {
  setAccessToken: (token: string | null) => {
    platformAccessToken = token
  },

  platformRegister: (payload: { email: string; display_name: string; password: string }) =>
    getJson<{ message: string }>(authUrl('/api/v1/platform/auth/register'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }, false),

  platformLogin: (email: string, password: string) => {
    return getJson<PlatformLoginResult>(authUrl('/api/v1/platform/auth/token'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    }, false)
  },

  platformMe: () => getJson<PlatformUser>(authUrl('/api/v1/platform/auth/me')),

  platformProjects: () => getJson<PlatformProjectPage>(authUrl('/api/v1/platform/projects?limit=100&offset=0')),

  createPlatformProject: (payload: { name: string; description: string }) =>
    getJson<PlatformProject>(authUrl('/api/v1/platform/projects'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deletePlatformProject: (projectId: string) =>
    request<Record<string, never>>(authUrl(`/api/v1/platform/projects/${encodeURIComponent(projectId)}`), {
      method: 'DELETE',
    }),

  health: () => request<HealthStatus>(syncUrl('/api/v1/health'), undefined, false),
  modulesHealth: () => getJson<ModulesHealthReport>(authUrl('/api/v1/health/modules'), undefined, false),
  connectivity: () => request<ConnectivityStatus>(syncUrl('/api/v1/health/github-connectivity'), undefined, false),

  handshake: (token: string) =>
    request<HandshakeResult>(syncUrl('/api/v1/github/handshake'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    }),

  repositories: (projectId?: string) =>
    getJson<Repository[]>(syncUrl(projectId
      ? `/api/v1/repositories?project_id=${encodeURIComponent(projectId)}`
      : '/api/v1/repositories')),

  commits: (repositoryId: number) =>
    getJson<Paginated<Commit>>(syncUrl(`/api/v1/commits?repository_id=${repositoryId}&page_size=20`)),

  branches: (repositoryId: number) =>
    getJson<Paginated<Branch>>(syncUrl(`/api/v1/branches?repository_id=${repositoryId}`)),

  pullRequests: (repositoryId: number) =>
    getJson<Paginated<PullRequest>>(syncUrl(`/api/v1/pull-requests?repository_id=${repositoryId}`)),

  flow: (repositoryId: number) => getJson<FlowMetrics>(syncUrl(`/api/v1/metrics/flow?repository_id=${repositoryId}`)),

  insights: (repositoryId: number, days = 30) =>
    getJson<RepositoryIntelligence>(intelligenceUrl(`/api/v1/repositories/${repositoryId}/insights?days=${days}`)),

  deliveries: (repositoryId: number) =>
    getJson<Delivery[]>(syncUrl(`/api/v1/webhooks/deliveries?repository_id=${repositoryId}`)),

  // O endpoint de webhook é autenticado por HMAC, não pela sessão da plataforma.
  // Uma assinatura inválida não pode encerrar o login do usuário no Módulo 1.
  sendWebhook: (body: string, headers: Record<string, string>) =>
    request<WebhookResponse>(syncUrl('/webhooks/github'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...headers },
      body,
    }, false),

  syncRepository: (repositoryId: number, token?: string) =>
    request<{ status: string; repository: string; commits_synced: number }>(
      syncUrl(`/api/v1/repositories/${repositoryId}/sync`),
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token }),
      },
      true,
      false,
    ),

  createRepository: (params: { project_id?: string; url?: string; owner?: string; name?: string; token?: string; webhook_secret: string }) =>
    request<Repository>(syncUrl('/api/v1/repositories'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    }, true, false),

  deleteRepository: (repositoryId: number) =>
    request<void>(syncUrl(`/api/v1/repositories/${repositoryId}`), { method: 'DELETE' }),
}


