import { useEffect, useMemo, useRef, useState } from 'react'
import type { RowError, SchemaField, Summary, ValidationRow } from '../types'
import { formatApiError } from '../api'
import { formatCell, pluralize } from '../utils'
import { FieldTypeBadge } from './FieldTypeBadge'

interface ValidationGridProps {
  fields: SchemaField[]
  rows: ValidationRow[]
  summary: Summary
  mapping: Record<string, string>
  onUpdateRow: (rowId: number, targetField: string, value: string | null) => Promise<void>
  onEditMapping: () => void
}

type Filter = 'all' | 'invalid' | 'valid'

const PAGE_SIZE = 50

function cellValue(
  row: ValidationRow,
  field: SchemaField,
  mapping: Record<string, string>,
): string {
  const mapped = row.mapped_data[field.name]
  if (mapped !== null && mapped !== undefined) {
    return formatCell(mapped)
  }
  const source = mapping[field.name]
  if (!source) {
    return ''
  }
  return formatCell(row.raw_data[source])
}

export function ValidationGrid({
  fields,
  rows,
  summary,
  mapping,
  onUpdateRow,
  onEditMapping,
}: ValidationGridProps) {
  const [filter, setFilter] = useState<Filter>('all')
  const [page, setPage] = useState(1)

  const filteredRows = useMemo(() => {
    if (filter === 'invalid') {
      return rows.filter((row) => !row.is_valid)
    }
    if (filter === 'valid') {
      return rows.filter((row) => row.is_valid)
    }
    return rows
  }, [filter, rows])

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE))

  useEffect(() => {
    setPage(1)
  }, [filter])

  useEffect(() => {
    if (page > totalPages) {
      setPage(totalPages)
    }
  }, [page, totalPages])

  const pageRows = filteredRows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)
  const startRow = filteredRows.length === 0 ? 0 : (page - 1) * PAGE_SIZE + 1
  const endRow = Math.min(page * PAGE_SIZE, filteredRows.length)

  return (
    <section className="panel" id="review-panel" aria-labelledby="review-heading">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Step 4</p>
          <h2 id="review-heading">Review, fix, and export</h2>
          <p className="panel-subtitle">
            Click any mapped cell to edit it. Saving revalidates that row and updates job totals.
          </p>
        </div>
        <button type="button" className="button button-secondary button-small" onClick={onEditMapping}>
          Edit mapping
        </button>
      </div>

      <div className="summary-grid">
        <div className="stat-card neutral">
          <span className="stat-label">Total rows</span>
          <strong>{summary.total_rows}</strong>
        </div>
        <div className="stat-card valid">
          <span className="stat-label">Valid rows</span>
          <strong>{summary.valid_rows}</strong>
        </div>
        <div className="stat-card invalid">
          <span className="stat-label">Rows needing fixes</span>
          <strong>{summary.invalid_rows}</strong>
        </div>
        <div className="stat-card rate">
          <span className="stat-label">Pass rate</span>
          <strong>
            {summary.total_rows === 0
              ? '0%'
              : `${Math.round((summary.valid_rows / summary.total_rows) * 100)}%`}
          </strong>
        </div>
      </div>

      {summary.errors_by_field.length > 0 && (
        <div className="error-summary">
          <span className="error-summary-label">Errors by field</span>
          <div className="error-summary-list">
            {summary.errors_by_field.map((entry) => (
              <span className="error-count-pill" key={entry.field}>
                {entry.field}
                <strong>{entry.count}</strong>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="grid-toolbar">
        <div className="segmented" role="group" aria-label="Filter validation rows">
          <button
            type="button"
            className={filter === 'all' ? 'active' : ''}
            onClick={() => setFilter('all')}
          >
            All <span>{rows.length}</span>
          </button>
          <button
            type="button"
            className={filter === 'invalid' ? 'active' : ''}
            onClick={() => setFilter('invalid')}
          >
            Needs fixes <span>{summary.invalid_rows}</span>
          </button>
          <button
            type="button"
            className={filter === 'valid' ? 'active' : ''}
            onClick={() => setFilter('valid')}
          >
            Valid <span>{summary.valid_rows}</span>
          </button>
        </div>
        <div className="grid-legend">
          <span><i className="legend-swatch invalid" /> Invalid cell</span>
          <span><i className="legend-swatch valid" /> Valid row</span>
        </div>
      </div>

      <div className="table-scroll validation-scroll">
        <table className="validation-table">
          <thead>
            <tr>
              <th className="row-number sticky-col">Row</th>
              {fields.map((field) => (
                <th key={field.name}>
                  <span className="grid-field-name">{field.name}</span>
                  <span className="grid-field-meta">
                    <FieldTypeBadge type={field.type} />
                    {field.required && <span className="required-mark">*</span>}
                  </span>
                </th>
              ))}
              <th className="row-status-col">Status</th>
            </tr>
          </thead>
          <tbody>
            {pageRows.map((row) => (
              <tr key={row.id} className={row.is_valid ? 'row-valid' : 'row-invalid'}>
                <td className="row-number sticky-col">{row.row_number}</td>
                {fields.map((field) => {
                  const errors = row.errors.filter((error) => error.field === field.name)
                  const mapped = Boolean(mapping[field.name])
                  return (
                    <td key={field.name} className={errors.length > 0 ? 'cell-invalid' : ''}>
                      <EditableCell
                        row={row}
                        field={field}
                        value={cellValue(row, field, mapping)}
                        errors={errors}
                        editable={mapped}
                        onSave={(value) => onUpdateRow(row.id, field.name, value)}
                      />
                    </td>
                  )
                })}
                <td className="row-status-col">
                  {row.is_valid ? (
                    <span className="row-status valid">Valid</span>
                  ) : (
                    <span className="row-status invalid">
                      {row.errors.length} {pluralize(row.errors.length, 'error')}
                    </span>
                  )}
                </td>
              </tr>
            ))}
            {pageRows.length === 0 && (
              <tr>
                <td className="empty-grid" colSpan={fields.length + 2}>
                  {filter === 'invalid'
                    ? 'No invalid rows — everything looks clean.'
                    : filter === 'valid'
                      ? 'No valid rows yet.'
                      : 'No rows available.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="grid-footer">
        <span className="pagination-info">
          {filteredRows.length === 0
            ? '0 rows'
            : `Showing ${startRow}–${endRow} of ${filteredRows.length} rows`}
        </span>
        <div className="pagination-controls">
          <button
            type="button"
            className="button button-ghost button-small"
            onClick={() => setPage((current) => Math.max(1, current - 1))}
            disabled={page <= 1}
          >
            ← Previous
          </button>
          <span className="page-indicator">
            Page {page} of {totalPages}
          </span>
          <button
            type="button"
            className="button button-ghost button-small"
            onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
            disabled={page >= totalPages}
          >
            Next →
          </button>
        </div>
      </div>
    </section>
  )
}

interface EditableCellProps {
  row: ValidationRow
  field: SchemaField
  value: string
  errors: RowError[]
  editable: boolean
  onSave: (value: string | null) => Promise<void>
}

function EditableCell({ row, field, value, errors, editable, onSave }: EditableCellProps) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(value)
  const [saving, setSaving] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const cancelRef = useRef(false)
  const inFlightRef = useRef(false)

  useEffect(() => {
    if (editing) {
      inputRef.current?.focus()
      inputRef.current?.select()
    }
  }, [editing])

  if (!editable) {
    return (
      <span className="cell-unmapped" title="This optional field is not mapped to a source column">
        Not mapped
      </span>
    )
  }

  function beginEdit() {
    if (saving) {
      return
    }
    cancelRef.current = false
    setDraft(value)
    setLocalError(null)
    setEditing(true)
  }

  async function commit() {
    if (inFlightRef.current || !editing) {
      return
    }
    if (draft === value) {
      setEditing(false)
      return
    }

    inFlightRef.current = true
    setSaving(true)
    setLocalError(null)
    try {
      await onSave(draft === '' ? null : draft)
      setEditing(false)
    } catch (error) {
      setLocalError(formatApiError(error))
    } finally {
      inFlightRef.current = false
      setSaving(false)
    }
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') {
      event.preventDefault()
      inputRef.current?.blur()
    }
    if (event.key === 'Escape') {
      event.preventDefault()
      cancelRef.current = true
      setEditing(false)
    }
  }

  if (editing) {
    return (
      <div className="cell-editor">
        <input
          ref={inputRef}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => {
            if (cancelRef.current) {
              cancelRef.current = false
              return
            }
            void commit()
          }}
          onKeyDown={handleKeyDown}
          disabled={saving}
          aria-label={`Edit ${field.name} for row ${row.row_number}`}
          aria-invalid={errors.length > 0}
        />
        <div className="cell-editor-actions">
          {saving ? (
            <span className="cell-saving"><span className="spinner tiny" /> Saving</span>
          ) : (
            <>
              <button
                type="button"
                className="cell-action save"
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => void commit()}
              >
                Save
              </button>
              <button
                type="button"
                className="cell-action"
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => {
                  cancelRef.current = true
                  setEditing(false)
                }}
              >
                Cancel
              </button>
            </>
          )}
        </div>
        {localError && <span className="cell-error-text">{localError}</span>}
      </div>
    )
  }

  const errorMessage = errors.map((error) => error.message).join(' ')

  return (
    <button
      type="button"
      className={`cell-display ${errors.length > 0 ? 'invalid' : ''}`}
      onClick={beginEdit}
      title={errorMessage || `Click to edit ${field.name}`}
      aria-label={
        errorMessage
          ? `${field.name}: ${errorMessage}. Click to edit.`
          : `${field.name}: ${value || 'empty'}. Click to edit.`
      }
    >
      <span className="cell-value">{value === '' ? '—' : value}</span>
      {errorMessage && <span className="cell-error-text">{errorMessage}</span>}
    </button>
  )
}
