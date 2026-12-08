import { useEffect, useMemo, useState } from 'react'
import type {
  HealthResponse,
  ImportJob,
  TargetSchema,
  TargetSchemaCreate,
  UploadResponse,
  ValidationResponse,
} from './types'
import { api, formatApiError } from './api'
import { SchemaSelector } from './components/SchemaSelector'
import { FileUploader } from './components/FileUploader'
import { ColumnMapper } from './components/ColumnMapper'
import { ValidationGrid } from './components/ValidationGrid'
import { ExportPanel } from './components/ExportPanel'
import { Stepper } from './components/Stepper'

function normalizeHeader(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, '')
}

function suggestMapping(
  schema: TargetSchema,
  sourceColumns: string[],
): Record<string, string> {
  const columnsByKey = new Map<string, string>()
  for (const column of sourceColumns) {
    const key = normalizeHeader(column)
    if (key && !columnsByKey.has(key)) {
      columnsByKey.set(key, column)
    }
  }

  const mapping: Record<string, string> = {}
  const used = new Set<string>()

  // Pass 1: exact normalized matches (e.g. "full_name" -> "Full Name").
  for (const field of schema.fields) {
    const candidate = columnsByKey.get(normalizeHeader(field.name))
    if (candidate && !used.has(candidate)) {
      mapping[field.name] = candidate
      used.add(candidate)
    }
  }

  // Pass 2: header contains the field key or vice versa
  // (e.g. "email" -> "Email Address", "company" -> "Company Name").
  for (const field of schema.fields) {
    if (mapping[field.name]) {
      continue
    }
    const key = normalizeHeader(field.name)
    if (!key) {
      continue
    }
    const candidate = sourceColumns.find((column) => {
      if (used.has(column)) {
        return false
      }
      const normalized = normalizeHeader(column)
      return normalized.includes(key) || key.includes(normalized)
    })
    if (candidate) {
      mapping[field.name] = candidate
      used.add(candidate)
    }
  }

  return mapping
}

function scrollToSection(id: string) {
  requestAnimationFrame(() => {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  })
}

export default function App() {
  const [schemas, setSchemas] = useState<TargetSchema[]>([])
  const [schemasLoading, setSchemasLoading] = useState(true)
  const [schemasError, setSchemasError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState(false)

  const [upload, setUpload] = useState<UploadResponse | null>(null)
  const [job, setJob] = useState<ImportJob | null>(null)
  const [mapping, setMapping] = useState<Record<string, string>>({})
  const [validation, setValidation] = useState<ValidationResponse | null>(null)

  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const selectedSchema = useMemo(
    () => schemas.find((schema) => schema.id === selectedId) ?? null,
    [schemas, selectedId],
  )

  const currentStep = !selectedSchema ? 1 : !upload ? 2 : !validation ? 3 : 4

  useEffect(() => {
    void loadSchemas()
    void loadHealth()
  }, [])

  async function loadHealth() {
    try {
      const payload = await api.health()
      setHealth(payload)
      setHealthError(false)
    } catch {
      setHealth(null)
      setHealthError(true)
    }
  }

  async function loadSchemas() {
    setSchemasLoading(true)
    setSchemasError(null)
    try {
      const payload = await api.listSchemas()
      setSchemas(payload.schemas)
      setSelectedId((current) => {
        if (current !== null && payload.schemas.some((schema) => schema.id === current)) {
          return current
        }
        return payload.schemas[0]?.id ?? null
      })
    } catch (loadError) {
      setSchemasError(formatApiError(loadError))
    } finally {
      setSchemasLoading(false)
    }
  }

  function resetDownstream() {
    setUpload(null)
    setJob(null)
    setMapping({})
    setValidation(null)
  }

  function handleSelectSchema(id: number) {
    if (id === selectedId) {
      return
    }
    setSelectedId(id)
    resetDownstream()
    setError(null)
  }

  async function handleCreateSchema(payload: TargetSchemaCreate): Promise<boolean> {
    setBusy('schema')
    try {
      const { schema } = await api.createSchema(payload)
      setSchemas((current) => [...current, schema])
      setSelectedId(schema.id)
      resetDownstream()
      setError(null)
      return true
    } finally {
      setBusy(null)
    }
  }

  async function handleUpload(file: File) {
    if (!selectedSchema) {
      return
    }
    setBusy('upload')
    setError(null)
    try {
      const result = await api.uploadImport(selectedSchema.id, file)
      setUpload(result)
      setJob(result.job)
      setValidation(null)
      setMapping(suggestMapping(selectedSchema, result.source_columns))
      scrollToSection('mapping-panel')
    } catch (uploadError) {
      setError(formatApiError(uploadError))
    } finally {
      setBusy(null)
    }
  }

  function handleMap(targetField: string, sourceColumn: string | null) {
    setMapping((current) => {
      const next = { ...current }
      if (sourceColumn) {
        next[targetField] = sourceColumn
      } else {
        delete next[targetField]
      }
      return next
    })
    setValidation(null)
  }

  function handleClearMapping() {
    setMapping({})
    setValidation(null)
  }

  async function handleValidate() {
    if (!job) {
      return
    }
    setBusy('validate')
    setError(null)
    try {
      const result = await api.validateImport(job.id, mapping)
      setValidation(result)
      setJob(result.job)
      scrollToSection('review-panel')
    } catch (validationError) {
      setError(formatApiError(validationError))
    } finally {
      setBusy(null)
    }
  }

  function handleEditMapping() {
    setValidation(null)
    setError(null)
    scrollToSection('mapping-panel')
  }

  async function handleUpdateRow(rowId: number, targetField: string, value: string | null) {
    if (!job || !validation) {
      throw new Error('Validation results are not loaded.')
    }
    const result = await api.updateRow(job.id, rowId, targetField, value)
    setJob(result.job)
    setValidation((current) =>
      current
        ? {
            ...current,
            job: result.job,
            summary: result.summary,
            rows: current.rows.map((row) => (row.id === result.row.id ? result.row : row)),
          }
        : current,
    )
  }

  const databaseLabel = health
    ? health.database.dialect === 'mysql'
      ? 'MySQL'
      : health.database.dialect === 'sqlite'
        ? health.database.sqlite_fallback
          ? 'SQLite fallback'
          : 'SQLite'
        : (health.database.dialect ?? 'Database')
    : null

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
          <span className="brand-copy">
            <strong>Data Importer</strong>
            <em>Schema validation workspace</em>
          </span>
        </div>
        <div className="topbar-right">
          <span
            className={`api-status ${health ? 'online' : healthError ? 'offline' : 'pending'}`}
            title={
              health
                ? `${health.database.version ?? ''} ${health.database.url ?? ''}`.trim()
                : undefined
            }
          >
            <span className="status-dot" aria-hidden="true" />
            {health
              ? `API online · ${databaseLabel}`
              : healthError
                ? 'API offline'
                : 'Checking API…'}
          </span>
          <span className="phase-pill">Phase 1</span>
        </div>
      </header>

      <main className="main">
        <section className="hero">
          <div className="hero-copy">
            <p className="hero-kicker">Self-serve data onboarding</p>
            <h1>
              Turn messy spreadsheets into <em>clean records.</em>
            </h1>
            <p className="hero-text">
              Upload a CSV or XLSX, map its columns to a target schema, review row-level
              validation errors, fix cells inline, and export records your system can trust.
            </p>
          </div>
          <div className="hero-aside">
            <div className="hero-badges">
              <span>CSV + XLSX</span>
              <span>10 MB limit</span>
              <span>Row-level rules</span>
            </div>
            <div className="hero-flow" aria-hidden="true">
              <span className="flow-node">Upload</span>
              <span className="flow-line" />
              <span className="flow-node">Map</span>
              <span className="flow-line" />
              <span className="flow-node">Validate</span>
              <span className="flow-line" />
              <span className="flow-node accent">Export</span>
            </div>
          </div>
        </section>

        <Stepper current={currentStep} />

        {error && (
          <div className="alert-banner" role="alert">
            <span className="alert-icon" aria-hidden="true">!</span>
            <p>{error}</p>
            <button type="button" className="alert-dismiss" onClick={() => setError(null)}>
              Dismiss
            </button>
          </div>
        )}

        <div className="sections">
          {schemasLoading ? (
            <div className="panel loading-panel">
              <span className="spinner large" aria-hidden="true" />
              <p>Loading target schemas…</p>
            </div>
          ) : schemasError ? (
            <div className="panel empty-panel" role="alert">
              <h2>Could not load schemas</h2>
              <p>{schemasError}</p>
              <p className="muted">
                Make sure the Flask API is running on port 5000, then retry.
              </p>
              <button type="button" className="button button-primary" onClick={() => void loadSchemas()}>
                Retry connection
              </button>
            </div>
          ) : (
            <SchemaSelector
              schemas={schemas}
              selectedId={selectedId}
              busy={busy}
              onSelect={handleSelectSchema}
              onCreate={handleCreateSchema}
            />
          )}

          {selectedSchema && (
            <FileUploader
              schema={selectedSchema}
              upload={upload}
              busy={busy}
              onUpload={handleUpload}
            />
          )}

          {selectedSchema && upload && !validation && (
            <ColumnMapper
              schema={selectedSchema}
              sourceColumns={upload.source_columns}
              rowCount={upload.row_count}
              mapping={mapping}
              busy={busy}
              onMap={handleMap}
              onClear={handleClearMapping}
              onValidate={() => void handleValidate()}
            />
          )}

          {selectedSchema && validation && (
            <>
              <ValidationGrid
                key={validation.job.id}
                fields={validation.fields}
                rows={validation.rows}
                summary={validation.summary}
                mapping={validation.job.mapping}
                onUpdateRow={handleUpdateRow}
                onEditMapping={handleEditMapping}
              />
              <ExportPanel
                job={job ?? validation.job}
                summary={validation.summary}
              />
            </>
          )}
        </div>
      </main>

      <footer className="footer">
        <span>Phase 1 · Core ingestion, validation, and export</span>
        <span className="footer-sep" />
        <span>Flask · React · MySQL/SQLite</span>
        <span className="footer-spacer" />
        <span className="footer-muted">Uploads are capped at 10 MB per file.</span>
      </footer>
    </div>
  )
}
