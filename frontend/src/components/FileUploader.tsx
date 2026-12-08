import { useRef, useState } from 'react'
import type { TargetSchema, UploadResponse } from '../types'
import { displayCell, pluralize } from '../utils'

interface FileUploaderProps {
  schema: TargetSchema
  upload: UploadResponse | null
  busy: string | null
  onUpload: (file: File) => Promise<void>
}

const MAX_BYTES = 10 * 1024 * 1024
const ACCEPTED_EXTENSIONS = ['.csv', '.xlsx']

export function FileUploader({ schema, upload, busy, onUpload }: FileUploaderProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)
  const uploading = busy === 'upload'

  async function acceptFile(file: File | undefined) {
    if (!file) {
      return
    }
    const extension = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      setLocalError('Upload a .csv or .xlsx file.')
      return
    }
    if (file.size > MAX_BYTES) {
      setLocalError('File exceeds the 10 MB limit.')
      return
    }
    if (file.size === 0) {
      setLocalError('The selected file is empty.')
      return
    }
    setLocalError(null)
    await onUpload(file)
    if (inputRef.current) {
      inputRef.current.value = ''
    }
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setDragging(false)
    if (uploading) {
      return
    }
    void acceptFile(event.dataTransfer.files[0])
  }

  return (
    <section className="panel" id="upload-panel" aria-labelledby="upload-heading">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Step 2</p>
          <h2 id="upload-heading">Upload your source file</h2>
          <p className="panel-subtitle">
            Target: <strong>{schema.name}</strong>. Maximum file size is 10 MB.
          </p>
        </div>
        {upload && (
          <span className="success-chip">
            <span aria-hidden="true">✓</span> File parsed
          </span>
        )}
      </div>

      {!upload ? (
        <div
          className={`dropzone ${dragging ? 'dragging' : ''} ${uploading ? 'busy' : ''}`}
          onDragOver={(event) => {
            event.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx"
            className="sr-only"
            onChange={(event) => void acceptFile(event.target.files?.[0])}
            disabled={uploading}
          />
          <div className="dropzone-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="28" height="28" fill="none">
              <path
                d="M12 16V4m0 0L7 9m5-5 5 5M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <p className="dropzone-title">
            {uploading ? 'Parsing your file…' : 'Drop a CSV or XLSX file here'}
          </p>
          <p className="dropzone-hint">Headers become source columns. Extra columns are ignored after mapping.</p>
          <button
            type="button"
            className="button button-primary"
            onClick={() => inputRef.current?.click()}
            disabled={uploading}
          >
            {uploading ? 'Uploading…' : 'Browse files'}
          </button>
        </div>
      ) : (
        <div className="upload-result">
          <div className="uploaded-file">
            <div className="file-badge" aria-hidden="true">
              {upload.job.original_filename.toLowerCase().endsWith('.xlsx') ? 'XLSX' : 'CSV'}
            </div>
            <div className="uploaded-file-meta">
              <strong>{upload.job.original_filename}</strong>
              <span>
                {upload.row_count} {pluralize(upload.row_count, 'row')} ·{' '}
                {upload.source_columns.length} detected{' '}
                {pluralize(upload.source_columns.length, 'column')}
                {upload.sheet_name ? ` · Sheet “${upload.sheet_name}”` : ''}
              </span>
            </div>
            <input
              ref={inputRef}
              type="file"
              accept=".csv,.xlsx"
              className="sr-only"
              onChange={(event) => void acceptFile(event.target.files?.[0])}
              disabled={uploading}
            />
            <button
              type="button"
              className="button button-secondary button-small"
              onClick={() => inputRef.current?.click()}
              disabled={uploading}
            >
              {uploading ? 'Uploading…' : 'Replace file'}
            </button>
          </div>

          <div className="source-columns">
            <span className="source-columns-label">Detected columns</span>
            <div className="column-chip-list">
              {upload.source_columns.map((column) => (
                <span className="column-chip" key={column}>
                  {column}
                </span>
              ))}
            </div>
          </div>

          <div className="preview-block">
            <div className="preview-heading">
              <span>Preview</span>
              <span className="muted">First {upload.preview.length} rows</span>
            </div>
            <div className="table-scroll compact">
              <table className="preview-table">
                <thead>
                  <tr>
                    <th className="row-number">#</th>
                    {upload.source_columns.map((column) => (
                      <th key={column}>{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {upload.preview.slice(0, 5).map((row) => (
                    <tr key={row.row_number}>
                      <td className="row-number">{row.row_number}</td>
                      {upload.source_columns.map((column) => (
                        <td key={column}>{displayCell(row.data[column])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <p className="upload-note">
            {upload.row_count} {pluralize(upload.row_count, 'row')} ready for column mapping.
          </p>
        </div>
      )}

      {localError && (
        <p className="inline-error" role="alert">
          {localError}
        </p>
      )}
    </section>
  )
}
