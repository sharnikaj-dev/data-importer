export type FieldType = 'string' | 'email' | 'number' | 'integer' | 'date' | 'boolean'

export interface SchemaField {
  name: string
  type: FieldType
  required: boolean
  allowed_values?: string[] | null
  regex?: string | null
}

export interface TargetSchema {
  id: number
  name: string
  description: string | null
  fields: SchemaField[]
  created_at: string
}

export interface TargetSchemaCreate {
  name: string
  description?: string | null
  fields: SchemaField[]
}

export interface ImportJob {
  id: number
  schema_id: number
  original_filename: string
  status: string
  total_rows: number
  valid_rows: number
  invalid_rows: number
  mapping: Record<string, string>
  created_at: string
  schema_name?: string
}

export interface PreviewRow {
  row_number: number
  data: Record<string, unknown>
}

export interface UploadResponse {
  job_id: number
  job: ImportJob
  source_columns: string[]
  row_count: number
  preview: PreviewRow[]
  sheet_name: string | null
}

export interface RowError {
  field: string
  code: string
  message: string
}

export interface ValidationRow {
  id: number
  job_id: number
  row_number: number
  raw_data: Record<string, unknown>
  mapped_data: Record<string, unknown>
  is_valid: boolean
  errors: RowError[]
}

export interface Summary {
  total_rows: number
  valid_rows: number
  invalid_rows: number
  status: string
  errors_by_field: Array<{ field: string; count: number }>
  unmapped_required_fields: string[]
}

export interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface ValidationResponse {
  job: ImportJob
  summary: Summary
  fields: SchemaField[]
  rows: ValidationRow[]
  pagination: Pagination | null
}

export interface RowUpdateResponse {
  row: ValidationRow
  job: ImportJob
  summary: Summary
}

export interface HealthResponse {
  status: string
  service: string
  database: {
    status: string
    dialect?: string
    version?: string | null
    url?: string
    sqlite_fallback?: boolean
    error?: string
  }
}

export type ExportFormat = 'json' | 'csv'
