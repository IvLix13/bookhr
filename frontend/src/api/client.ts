import { ApiError } from '@/api/errors'
import type { OnboardingCandidate, OnboardingColumn, OnboardingCell, OnboardingPlan, OnboardingFieldType, OnboardingDeletePreview } from '@/types/onboarding'
import type { PersonalDocumentErrorsResult } from '@/types/personalDocumentErrors'
import { localizeApiMessage } from '@/utils/labels'
import type {
  ApiResponse,
  EmployeePeriod,
  AttentionSummary,
  DashboardStats,
  Paginated,
  RewardStatistics,
  SearchResponse,
  NextcloudUser,
  PassportRow,
} from '@/types'

export interface TableQueryParams {
  page?: number
  per_page?: number
  q?: string
  sort?: string
  direction?: 'asc' | 'desc'
  [key: string]: string | number | boolean | undefined
}

export interface AttestationRow {
  employment_id: number
  full_name: string | null
  attestation_date: string | null
  attestation_preparation_date: string | null
  attestation_event_id: number | null
  attestation_status: string | null
}

let csrfToken: string | null = null
let unauthorizedHandler: (() => void) | null = null

export function setCsrfToken(token: string | null) {
  csrfToken = token
}

export function getCsrfToken(): string | null {
  return csrfToken
}

export function setUnauthorizedHandler(handler: (() => void) | null) {
  unauthorizedHandler = handler
}

export function buildQuery(params: TableQueryParams = {}): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `?${query}` : ''
}

async function parseJsonResponse<T>(response: Response): Promise<ApiResponse<T>> {
  const contentType = response.headers.get('content-type') ?? ''
  if (!contentType.includes('application/json')) {
    throw new ApiError(
      localizeApiMessage(response.status === 401 ? 'Unauthorized' : undefined),
      response.status,
    )
  }
  return (await response.json()) as ApiResponse<T>
}

function buildHeaders(options: RequestInit, isJsonBody: boolean): HeadersInit {
  const headers: Record<string, string> = {
    ...(isJsonBody ? { 'Content-Type': 'application/json' } : {}),
    ...(options.headers as Record<string, string> | undefined),
  }
  if (csrfToken && options.method && options.method !== 'GET') {
    headers['X-CSRF-Token'] = csrfToken
  }
  return headers
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const isJsonBody = Boolean(options.body) && !(options.body instanceof FormData)
  const response = await fetch(url, {
    credentials: 'include',
    headers: buildHeaders(options, isJsonBody),
    ...options,
  })

  if (response.status === 401 && !url.endsWith('/api/login')) {
    unauthorizedHandler?.()
  }

  const payload = await parseJsonResponse<T>(response)
  if (!response.ok || !payload.success) {
    throw new ApiError(localizeApiMessage(payload.message), response.status, payload.message)
  }

  if (payload.data && typeof payload.data === 'object' && 'csrf_token' in payload.data) {
    const token = (payload.data as { csrf_token?: string }).csrf_token
    if (token) setCsrfToken(token)
  }

  if (typeof window !== 'undefined' && options.method && ['POST', 'PATCH', 'PUT', 'DELETE'].includes(options.method.toUpperCase()) &&
      /^\/api\/(events|employees|contracts|grades|grade-catalog|tenure|rewards|passports|attestations|import)(?:\/|$)/.test(url)) {
    window.dispatchEvent(new Event('bookhr:records-changed'))
  }
  return payload.data as T
}

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export const api = {
  authConfig: () => request<{ sso_enabled: boolean }>('/api/auth/config'),
  refreshPersonalDocumentErrors: () =>
    request<PersonalDocumentErrorsResult>('/api/personal-document-errors/refresh', { method: 'POST' }),
  downloadPersonalDocumentErrors: async () => {
    const response = await fetch('/api/personal-document-errors/export', { credentials: 'include' })
    if (response.status === 401) unauthorizedHandler?.()
    if (!response.ok) {
      const payload = await parseJsonResponse<unknown>(response).catch(() => null)
      const message = payload?.message
        ? localizeApiMessage(payload.message)
        : 'Не удалось выгрузить список ошибок в Excel.'
      throw new ApiError(message, response.status)
    }
    triggerDownload(await response.blob(), 'personal_document_errors.xlsx')
  },
  onboardingTemplateInfo: () => request<{ version: number }>('/api/onboarding/docx-template/info'),
  downloadOnboardingTemplate: async () => {
    const response = await fetch('/api/onboarding/docx-template', { credentials: 'include' })
    if (!response.ok) throw new ApiError('Не удалось скачать шаблон', response.status)
    triggerDownload(await response.blob(), 'onboarding_template.docx')
  },
  uploadOnboardingTemplate: (file: File, version: number) => {
    const body = new FormData()
    body.append('file', file)
    body.append('version', String(version))
    return request<{ version: number }>('/api/onboarding/docx-template', { method: 'POST', body })
  },
  onboardingDocumentStages: () => request<Array<{ key: string; title: string; date_placeholder: string | null; department_placeholder: string | null }>>('/api/onboarding/document-stages'),
  onboardingColumns: () => request<OnboardingColumn[]>('/api/onboarding/columns'),
  createOnboardingColumn: (body: { title: string; field_type: OnboardingFieldType; responsible_department?: string | null; document_stage_key?: string | null }) =>
    request<OnboardingColumn>('/api/onboarding/columns', { method: 'POST', body: JSON.stringify(body) }),
  updateOnboardingColumn: (id: number, body: { version: number; title?: string; field_type?: OnboardingFieldType; responsible_department?: string | null; document_stage_key?: string | null; is_archived?: boolean }) =>
    request<OnboardingColumn>(`/api/onboarding/columns/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  orderOnboardingColumns: (columns: Array<{ id: number; version: number }>) =>
    request<OnboardingColumn[]>('/api/onboarding/columns/order', { method: 'PATCH', body: JSON.stringify({ columns }) }),
  onboardingPlans: (params: TableQueryParams = {}) =>
    request<Paginated<OnboardingPlan>>(`/api/onboarding/plans${buildQuery(params)}`),
  onboardingCandidates: (params: TableQueryParams = {}) =>
    request<Paginated<OnboardingCandidate>>(`/api/onboarding/employees${buildQuery(params)}`),
  downloadOnboarding: async () => {
    const response = await fetch('/api/onboarding/export', { credentials: 'include' })
    if (response.status === 401) unauthorizedHandler?.()
    if (!response.ok) {
      let message = 'Не удалось скачать план работы ввода в должность'
      try {
        const payload = await parseJsonResponse<unknown>(response)
        message = localizeApiMessage(payload.message) ?? message
      } catch {
        // Keep the local message for a non-JSON error response.
      }
      throw new ApiError(message, response.status)
    }
    triggerDownload(await response.blob(), 'onboarding_plan.xlsx')
  },
  downloadOnboardingDocx: async (id: number) => {
    const response = await fetch(`/api/onboarding/plans/${id}/docx`, { credentials: 'include' })
    if (response.status === 401) unauthorizedHandler?.()
    if (!response.ok) throw new ApiError('Не удалось выгрузить план DOCX', response.status)
    triggerDownload(await response.blob(), 'onboarding_plan.docx')
  },
  onboardingPlan: (id: number) => request<OnboardingPlan>(`/api/onboarding/plans/${id}`),
  onboardingDeletePreview: (kind: 'plans' | 'columns', id: number) =>
    request<OnboardingDeletePreview>(`/api/onboarding/${kind}/${id}/delete-preview`),
  deleteOnboarding: (kind: 'plans' | 'columns', id: number, preview: OnboardingDeletePreview) =>
    request(`/api/onboarding/${kind}/${id}`, { method: 'DELETE', body: JSON.stringify({ version: preview.version, snapshot: preview.snapshot }) }),
  deleteEmployeeWithPlan: (id: number, preview: OnboardingDeletePreview) =>
    request(`/api/employees/${id}`, { method: 'DELETE', body: JSON.stringify({ delete_onboarding_plan: true, version: preview.version, snapshot: preview.snapshot }) }),
  createOnboardingWizard: (body: import('@/types/onboarding').OnboardingDraft) =>
    request<OnboardingPlan>('/api/onboarding/plans/from-wizard', { method: 'POST', body: JSON.stringify(body) }),
  downloadOnboardingDraft: async (body: import('@/types/onboarding').OnboardingDraft) => {
    const options = { method: 'POST', body: JSON.stringify(body) }
    const response = await fetch('/api/onboarding/plans/draft-docx', { ...options, credentials: 'include', headers: buildHeaders(options, true) })
    if (response.status === 401) unauthorizedHandler?.()
    if (!response.ok) {
      const error = await parseJsonResponse<unknown>(response)
      throw new ApiError(localizeApiMessage(error.message) || 'Не удалось выгрузить DOCX', response.status)
    }
    triggerDownload(await response.blob(), 'onboarding_plan.docx')
  },
  createOnboardingPlan: (employment_id: number) =>
    request<OnboardingPlan>('/api/onboarding/plans', { method: 'POST', body: JSON.stringify({ employment_id }) }),
  updateOnboardingPlan: (planId: number, body: { version: number; curator_name: string | null }) =>
    request<OnboardingPlan>(`/api/onboarding/plans/${planId}`, { method: 'PATCH', body: JSON.stringify(body) }),
  updateOnboardingCell: (planId: number, columnId: number, body: Partial<OnboardingCell> & { version: number; column_version: number; clear?: boolean }) =>
    request<OnboardingCell>(`/api/onboarding/plans/${planId}/cells/${columnId}`, { method: 'PATCH', body: JSON.stringify(body) }),
  fetchCsrf: () =>
    request<{ csrf_token: string }>('/api/csrf').then((data) => {
      if (data?.csrf_token) setCsrfToken(data.csrf_token)
      return data
    }),
  login: (username: string, password: string) =>
    request('/api/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request('/api/logout', { method: 'POST' }),
  me: () => request('/api/me'),
  employees: (params: TableQueryParams = {}) =>
    request<Paginated<unknown>>(`/api/employees${buildQuery(params)}`),
  employeePeriods: (id: number) => request<EmployeePeriod[]>(`/api/employees/${id}/periods`),
  createEmployee: (body: Record<string, unknown>) =>
    request('/api/employees', { method: 'POST', body: JSON.stringify(body) }),
  updateEmployee: (id: number, body: Record<string, unknown>) =>
    request(`/api/employees/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteEmployee: (id: number) => request(`/api/employees/${id}`, { method: 'DELETE' }),
  contracts: (params: TableQueryParams = {}) =>
    request<Paginated<unknown>>(`/api/contracts${buildQuery(params)}`),
  createContract: (body: {
    employment_id: number
    start_date: string
    end_date?: string | null
    term_years?: number | null
    notes?: string | null
  }) => request('/api/contracts', { method: 'POST', body: JSON.stringify(body) }),
  updateContract: (
    id: number,
    body: Partial<{
      start_date: string
      end_date: string
      term_years: number
      notes: string
      report_date: string
    }>,
  ) => request(`/api/contracts/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  grades: (params: TableQueryParams = {}) =>
    request<Paginated<unknown>>(`/api/grades${buildQuery(params)}`),
  attestations: (params: TableQueryParams = {}) =>
    request<Paginated<AttestationRow>>(`/api/attestations${buildQuery(params)}`),
  attestation: (employmentId: number) =>
    request<AttestationRow>(`/api/attestations/${employmentId}`),
  updateAttestation: (employmentId: number, attestationDate: string | null) =>
    request<AttestationRow>(`/api/attestations/${employmentId}`, {
      method: 'PATCH',
      body: JSON.stringify({ attestation_date: attestationDate }),
    }),
  gradeCatalog: () => request('/api/grade-catalog'),
  createGradeCatalog: (body: {
    name: string
    rank: number
    min_years?: number
    extra_year_without_university?: boolean
  }) =>
    request('/api/grade-catalog', { method: 'POST', body: JSON.stringify(body) }),
  updateGradeCatalog: (
    id: number,
    body: Partial<{
      name: string
      rank: number
      min_years: number
      extra_year_without_university: boolean
      is_active: boolean
    }>,
  ) =>
    request(`/api/grade-catalog/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteGradeCatalog: (id: number) =>
    request(`/api/grade-catalog/${id}`, { method: 'DELETE' }),
  assignGrade: (body: {
    employment_id: number
    grade_id: number
    assigned_date: string
    basis?: string
  }) => request('/api/grades/assign', { method: 'POST', body: JSON.stringify(body) }),
  passports: (params: TableQueryParams = {}) =>
    request<Paginated<PassportRow>>(`/api/passports${buildQuery(params)}`),
  updatePassport: (id: number, body: {
    manual_status: import('@/utils/statuses').ManualPassportStatus | null
    valid_from?: string
    expected_updated_at: string
  }) => request<PassportRow>(`/api/passports/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  tenure: (params: TableQueryParams = {}) =>
    request<Paginated<unknown>>(`/api/tenure${buildQuery(params)}`),
  updateTenureAward: (
    id: number,
    body: { is_received?: boolean; received_date?: string | null },
  ) => request(`/api/tenure/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  rewards: (params: TableQueryParams = {}) =>
    request<Paginated<unknown>>(`/api/rewards${buildQuery(params)}`),
  rewardStatistics: () => request<RewardStatistics>('/api/rewards/statistics'),
  downloadRewardStatistics: async () => {
    const response = await fetch('/api/rewards/statistics/export', { credentials: 'include' })
    if (response.status === 401) unauthorizedHandler?.()
    if (!response.ok) {
      let message = 'Не удалось скачать статистику поощрений'
      try {
        const payload = await parseJsonResponse<unknown>(response)
        message = localizeApiMessage(payload.message) ?? message
      } catch {
        // Keep the local message for a non-JSON error response.
      }
      throw new ApiError(message, response.status)
    }
    triggerDownload(await response.blob(), 'rewards_statistics.xlsx')
  },
  downloadRewardsPersonalized: async (status?: string) => {
    const response = await fetch(`/api/rewards/export${buildQuery({ status })}`, {
      credentials: 'include',
    })
    if (response.status === 401) unauthorizedHandler?.()
    if (!response.ok) {
      let message = 'Не удалось скачать пофамильную выгрузку поощрений'
      try {
        const payload = await parseJsonResponse<unknown>(response)
        message = localizeApiMessage(payload.message) ?? message
      } catch {
        // Keep the local message for a non-JSON error response.
      }
      throw new ApiError(message, response.status)
    }
    triggerDownload(await response.blob(), 'rewards_personalized.xlsx')
  },
  createReward: (body: Record<string, unknown>) =>
    request('/api/rewards', { method: 'POST', body: JSON.stringify(body) }),
  updateReward: (id: number, body: Record<string, unknown>) =>
    request(`/api/rewards/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteReward: (id: number) =>
    request(`/api/rewards/${id}`, { method: 'DELETE' }),
  events: (params: TableQueryParams = {}) =>
    request<Paginated<unknown>>(`/api/events${buildQuery(params)}`),
  getEvent: (id: number) => request(`/api/events/${id}`),
  upcomingEvents: (limit = 10) => request(`/api/events/upcoming?limit=${limit}`),
  createEvent: (body: Record<string, unknown>) =>
    request('/api/events', { method: 'POST', body: JSON.stringify(body) }),
  updateEvent: (id: number, body: Record<string, unknown>) =>
    request(`/api/events/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteEvent: (id: number) =>
    request(`/api/events/${id}`, { method: 'DELETE' }),
  completeEvent: (
    id: number,
    comment?: string,
    options?: {
      extension_term_years?: number | null
      new_end_date?: string | null
      target_grade_id?: number | null
      new_passport_valid_until?: string | null
    },
  ) =>
    request(`/api/events/${id}/complete`, {
      method: 'POST',
      body: JSON.stringify({
        comment,
        ...(options?.extension_term_years !== undefined
          ? { extension_term_years: options.extension_term_years }
          : {}),
        ...(options?.new_end_date !== undefined ? { new_end_date: options.new_end_date } : {}),
        ...(options?.target_grade_id !== undefined
          ? { target_grade_id: options.target_grade_id }
          : {}),
        ...(options?.new_passport_valid_until !== undefined
          ? { new_passport_valid_until: options.new_passport_valid_until }
          : {}),
      }),
    }),
  cancelEvent: (id: number, comment?: string) =>
    request(`/api/events/${id}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ comment }),
    }),
  reopenEvent: (id: number) =>
    request(`/api/events/${id}/reopen`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),
  notificationRules: () => request('/api/notifications/rules'),
  searchNextcloudUsers: (q: string) =>
    request<NextcloudUser[]>(`/api/notifications/nextcloud-users${buildQuery({ q })}`),
  createNotificationRule: (body: Record<string, unknown>) =>
    request('/api/notifications/rules', { method: 'POST', body: JSON.stringify(body) }),
  updateNotificationRule: (id: number, body: Record<string, unknown>) =>
    request(`/api/notifications/rules/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  testNotification: (body: Record<string, unknown>) =>
    request('/api/notifications/test', { method: 'POST', body: JSON.stringify(body) }),
  roles: () => request('/api/roles'),
  users: (params: TableQueryParams = {}) =>
    request<Paginated<unknown>>(`/api/users${buildQuery(params)}`),
  createUser: (body: {
    username: string
    password: string
    full_name: string
    role: string
    employment_id?: number | null
  }) => request('/api/users', { method: 'POST', body: JSON.stringify(body) }),
  updateUser: (
    id: number,
    body: Partial<{ full_name: string; role: string; is_active: boolean; employment_id: number | null }>,
  ) => request(`/api/users/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  unlockUser: (id: number) =>
    request(`/api/users/${id}/unlock`, { method: 'POST', body: JSON.stringify({}) }),
  resetUserPassword: (id: number, password: string) =>
    request(`/api/users/${id}/reset-password`, {
      method: 'POST',
      body: JSON.stringify({ password }),
    }),
  stats: (params: TableQueryParams = {}) =>
    request<DashboardStats>(`/api/stats${buildQuery(params)}`),
  attention: (params: TableQueryParams = {}) =>
    request<AttentionSummary>(`/api/attention${buildQuery(params)}`),
  search: (q: string, limit = 20) =>
    request<SearchResponse>(`/api/search${buildQuery({ q, limit })}`),
  getImportJob: (jobId: number) => request(`/api/import/${jobId}`),
  uploadImport: async (file: File, importType: 'employees' | 'rewards' = 'employees') => {
    const form = new FormData()
    form.append('file', file)
    form.append('import_type', importType)
    const response = await fetch('/api/import/upload', {
      method: 'POST',
      credentials: 'include',
      headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : {},
      body: form,
    })
    if (response.status === 401) {
      unauthorizedHandler?.()
    }
    const payload = await parseJsonResponse<unknown>(response)
    if (!response.ok || !payload.success) {
      throw new ApiError(localizeApiMessage(payload.message), response.status, payload.message)
    }
    return payload.data
  },
  confirmImport: (
    jobId: number,
    rowActions: Record<number, string>,
    options: { markReachedTenure?: boolean; updateExistingTenure?: boolean } = {},
  ) =>
    request(`/api/import/${jobId}/confirm`, {
      method: 'POST',
      body: JSON.stringify({
        row_actions: rowActions,
        mark_reached_tenure: options.markReachedTenure ?? true,
        update_existing_tenure: options.updateExistingTenure ?? true,
      }),
    }),
  revalidateImport: (jobId: number) =>
    request(`/api/import/${jobId}/revalidate`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),
  downloadImportTemplate: async (
    companyId = 1,
    importType: 'employees' | 'rewards' = 'employees',
  ) => {
    const response = await fetch(
      `/api/import/template?company_id=${companyId}&import_type=${importType}`,
      {
        credentials: 'include',
      },
    )
    if (!response.ok) {
      let message = 'Не удалось скачать шаблон'
      try {
        const payload = await parseJsonResponse<unknown>(response)
        message = localizeApiMessage(payload.message) ?? message
      } catch {
        // ignore non-json error body
      }
      throw new ApiError(message, response.status)
    }
    const blob = await response.blob()
    const filename =
      importType === 'rewards' ? 'rewards_template.xlsx' : 'employees_template.xlsx'
    triggerDownload(blob, filename)
  },
}

