import type {
  ExportFormat,
  HealthResponse,
  RowUpdateResponse,
  TargetSchema,
  TargetSchemaCreate,
  UploadResponse,
  ValidationResponse,
} from './types'

const envBase = import.meta.env.VITE_API_BASE_URL as string | undefined
export const API_BASE = (envBase?.trim() ? envBase.trim() : '/api').replace(/\/$/, '')

export class ApiRequestError extends Error {
  status: number
  code?: string
  details?: unknown

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
    this.code = code
    this.details = details
  }
}

async function parseError(response: Response): Promise<ApiRequestError> {
  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    // The server may return plain text for proxy/network errors.
  }

  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>
    const message =
      typeof record.error === 'string'
        ? record.error
        : `Request failed with status ${response.status}`
    return new ApiRequestError(
      message,
      response.status,
      typeof record.code === 'string' ? record.code : undefined,
      record.details,
    )
  }

  return new ApiRequestError(
    `Request failed with status ${response.status}`,
    response.status,
  )
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init)
  if (!response.ok) {
    throw await parseError(response)
  }
  return (await response.json()) as T
}

export function formatApiError(error: unknown): string {
  if (!(error instanceof Error)) {
    return 'Something went wrong. Please try again.'
  }

  if (error instanceof ApiRequestError && error.details) {
    const details = error.details
    if (Array.isArray(details)) {
      const messages = details
        .map((item) => {
          if (item && typeof item === 'object' && 'msg' in item) {
            return String((item as { msg: unknown }).msg)
          }
          return null
        })
        .filter((value): value is string => Boolean(value))
      if (messages.length > 0) {
        return `${error.message} ${messages.join(' ')}`
      }
    }

    if (typeof details === 'object' && !Array.isArray(details)) {
      const entries = Object.entries(details as Record<string, unknown>)
      if (entries.length > 0) {
        const rendered = entries
          .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${String(value)}`)
          .join(' · ')
        return `${error.message} ${rendered}`
      }
    }
  }

  return error.message
}

export const api = {
  health: () => requestJson<HealthResponse>('/health'),

  listSchemas: () =>
    requestJson<{ schemas: TargetSchema[]; count: number }>('/schemas'),

  createSchema: (payload: TargetSchemaCreate) =>
    requestJson<{ schema: TargetSchema }>('/schemas', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  uploadImport: async (schemaId: number, file: File) => {
    const form = new FormData()
    form.append('schema_id', String(schemaId))
    form.append('file', file)
    return requestJson<UploadResponse>('/imports/upload', {
      method: 'POST',
      body: form,
    })
  },

  validateImport: (jobId: number, mapping: Record<string, string>) =>
    requestJson<ValidationResponse>(`/imports/${jobId}/validate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mapping }),
    }),

  updateRow: (
    jobId: number,
    rowId: number,
    targetField: string,
    value: string | null,
  ) =>
    requestJson<RowUpdateResponse>(`/imports/${jobId}/rows/${rowId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target_field: targetField, value }),
    }),

  downloadExport: async (
    jobId: number,
    format: ExportFormat,
    onlyValid: boolean,
  ): Promise<{ blob: Blob; filename: string }> => {
    const response = await fetch(
      `${API_BASE}/imports/${jobId}/export?format=${format}&only_valid=${onlyValid}`,
    )
    if (!response.ok) {
      throw await parseError(response)
    }

    const disposition = response.headers.get('Content-Disposition') ?? ''
    const match = /filename="?([^";]+)"?/i.exec(disposition)
    const filename = match?.[1] ?? `import_export.${format}`
    return { blob: await response.blob(), filename }
  },
}
