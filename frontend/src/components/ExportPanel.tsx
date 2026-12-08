import { useState } from 'react'
import type { ExportFormat, ImportJob, Summary } from '../types'
import { api, formatApiError } from '../api'
import { pluralize } from '../utils'

interface ExportPanelProps {
  job: ImportJob
  summary: Summary
}

export function ExportPanel({ job, summary }: ExportPanelProps) {
  const [onlyValid, setOnlyValid] = useState(true)
  const [downloading, setDownloading] = useState<ExportFormat | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lastDownload, setLastDownload] = useState<string | null>(null)

  const exportCount = onlyValid ? summary.valid_rows : summary.total_rows

  async function handleDownload(format: ExportFormat) {
    setDownloading(format)
    setError(null)
    setLastDownload(null)
    try {
      const { blob, filename } = await api.downloadExport(job.id, format, onlyValid)
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = filename
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      URL.revokeObjectURL(url)
      setLastDownload(filename)
    } catch (downloadError) {
      setError(formatApiError(downloadError))
    } finally {
      setDownloading(null)
    }
  }

  return (
    <section className="panel export-panel" aria-labelledby="export-heading">
      <div className="export-copy">
        <p className="eyebrow">Finish</p>
        <h2 id="export-heading">Export clean records</h2>
        <p className="panel-subtitle">
          Download target-schema records from <strong>{job.original_filename}</strong>. Export the
          valid subset or include invalid rows with diagnostics.
        </p>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={onlyValid}
            onChange={(event) => {
              setOnlyValid(event.target.checked)
              setLastDownload(null)
            }}
          />
          <span>
            <strong>Only export valid rows</strong>
            <em>
              {onlyValid
                ? `${summary.valid_rows} ${pluralize(summary.valid_rows, 'row')} will be exported.`
                : `All ${summary.total_rows} rows plus _row_number, _is_valid, and _errors columns.`}
            </em>
          </span>
        </label>

        <div className="export-stats">
          <span><strong>{exportCount}</strong> records</span>
          <span className="dot-separator" />
          <span>{job.schema_name ?? 'Target schema'}</span>
          <span className="dot-separator" />
          <span>UTF-8</span>
        </div>

        {summary.invalid_rows > 0 && onlyValid && (
          <p className="export-note">
            {summary.invalid_rows} invalid {pluralize(summary.invalid_rows, 'row')} will be left out.
            Use <strong>Edit mapping</strong> or fix cells before exporting.
          </p>
        )}

        <div className="export-actions">
          <button
            type="button"
            className="button button-primary button-large"
            onClick={() => void handleDownload('json')}
            disabled={downloading !== null}
          >
            {downloading === 'json' ? (
              <><span className="spinner" aria-hidden="true" /> Preparing JSON…</>
            ) : (
              <>
                <span className="download-icon" aria-hidden="true">↓</span>
                Download JSON
              </>
            )}
          </button>
          <button
            type="button"
            className="button button-secondary button-large"
            onClick={() => void handleDownload('csv')}
            disabled={downloading !== null}
          >
            {downloading === 'csv' ? (
              <><span className="spinner" aria-hidden="true" /> Preparing CSV…</>
            ) : (
              <>
                <span className="download-icon" aria-hidden="true">↓</span>
                Download CSV
              </>
            )}
          </button>
        </div>

        {lastDownload && (
          <p className="download-success" role="status">
            ✓ Downloaded <strong>{lastDownload}</strong>
          </p>
        )}
        {error && (
          <p className="inline-error" role="alert">
            {error}
          </p>
        )}
      </div>

      <div className="export-aside" aria-hidden="true">
        <div className="export-illustration">
          <div className="export-file">
            <span className="export-file-type">{onlyValid ? 'JSON' : 'CSV'}</span>
            <span className="export-file-lines" />
            <span className="export-file-lines short" />
            <span className="export-file-lines" />
            <span className="export-file-lines shorter" />
          </div>
          <div className="export-badge">✓ Validated</div>
        </div>
        <p>
          Phase 1 exports are generated synchronously from the stored import job and target schema.
        </p>
      </div>
    </section>
  )
}
