import type { TargetSchema } from '../types'
import { FieldTypeBadge } from './FieldTypeBadge'

interface ColumnMapperProps {
  schema: TargetSchema
  sourceColumns: string[]
  rowCount: number
  mapping: Record<string, string>
  busy: string | null
  onMap: (targetField: string, sourceColumn: string | null) => void
  onClear: () => void
  onValidate: () => void
}

export function ColumnMapper({
  schema,
  sourceColumns,
  rowCount,
  mapping,
  busy,
  onMap,
  onClear,
  onValidate,
}: ColumnMapperProps) {
  const requiredUnmapped = schema.fields.filter(
    (field) => field.required && !mapping[field.name],
  )
  const mappedCount = schema.fields.filter((field) => mapping[field.name]).length
  const canValidate = requiredUnmapped.length === 0 && mappedCount > 0 && busy !== 'validate'

  return (
    <section className="panel" id="mapping-panel" aria-labelledby="mapping-heading">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Step 3</p>
          <h2 id="mapping-heading">Map columns to the schema</h2>
          <p className="panel-subtitle">
            Match each target field to one of the {sourceColumns.length} detected source columns.
          </p>
        </div>
        <button
          type="button"
          className="button button-ghost button-small"
          onClick={onClear}
          disabled={mappedCount === 0 || busy === 'validate'}
        >
          Clear mapping
        </button>
      </div>

      <div className="mapping-progress">
        <div>
          <strong>{mappedCount}</strong> of <strong>{schema.fields.length}</strong> fields mapped
        </div>
        <div className="progress-track" aria-hidden="true">
          <span style={{ width: `${(mappedCount / schema.fields.length) * 100}%` }} />
        </div>
      </div>

      {requiredUnmapped.length > 0 ? (
        <div className="callout warning" role="status">
          <span className="callout-icon" aria-hidden="true">!</span>
          <div>
            <strong>Required fields still unmapped</strong>
            <p>{requiredUnmapped.map((field) => field.name).join(', ')}</p>
          </div>
        </div>
      ) : (
        <div className="callout success" role="status">
          <span className="callout-icon" aria-hidden="true">✓</span>
          <div>
            <strong>All required fields are mapped</strong>
            <p>Optional fields can stay unmapped; they will export as empty values.</p>
          </div>
        </div>
      )}

      <div className="mapping-table-wrap">
        <table className="mapping-table">
          <thead>
            <tr>
              <th>Target field</th>
              <th>Rules</th>
              <th>Source column</th>
              <th aria-label="Mapping status" />
            </tr>
          </thead>
          <tbody>
            {schema.fields.map((field) => {
              const selectedSource = mapping[field.name] ?? ''
              const usedByOthers = new Set(
                Object.entries(mapping)
                  .filter(([target]) => target !== field.name)
                  .map(([, source]) => source),
              )
              return (
                <tr key={field.name} className={field.required && !selectedSource ? 'needs-mapping' : ''}>
                  <td>
                    <div className="target-field-name">
                      {field.name}
                      {field.required && <span className="required-mark">*</span>}
                    </div>
                    <div className="target-field-meta">
                      <FieldTypeBadge type={field.type} />
                      {field.required ? 'Required' : 'Optional'}
                    </div>
                  </td>
                  <td>
                    <div className="rule-list">
                      {field.allowed_values && field.allowed_values.length > 0 && (
                        <span className="rule-pill">
                          One of: {field.allowed_values.join(', ')}
                        </span>
                      )}
                      {field.regex && <span className="rule-pill mono">/{field.regex}/</span>}
                      {!field.allowed_values?.length && !field.regex && (
                        <span className="muted">Type check only</span>
                      )}
                    </div>
                  </td>
                  <td>
                    <select
                      className={`mapping-select ${selectedSource ? 'mapped' : ''}`}
                      value={selectedSource}
                      onChange={(event) => onMap(field.name, event.target.value || null)}
                      disabled={busy === 'validate'}
                      aria-label={`Source column for ${field.name}`}
                    >
                      <option value="">— Select a column —</option>
                      {sourceColumns.map((column) => (
                        <option
                          key={column}
                          value={column}
                          disabled={usedByOthers.has(column)}
                        >
                          {column}
                          {usedByOthers.has(column) ? ' (mapped)' : ''}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="mapping-status-cell">
                    {selectedSource ? (
                      <span className="mini-status valid" title="Mapped">✓</span>
                    ) : field.required ? (
                      <span className="mini-status missing" title="Required mapping missing">!</span>
                    ) : (
                      <span className="mini-status neutral" title="Not mapped">–</span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="panel-actions">
        <p className="actions-note">
          Invalid cells can be fixed inline after the first validation pass.
        </p>
        <button
          type="button"
          className="button button-primary button-large"
          onClick={onValidate}
          disabled={!canValidate}
        >
          {busy === 'validate' ? (
            <>
              <span className="spinner" aria-hidden="true" /> Validating {rowCount} rows…
            </>
          ) : (
            <>Run validation on {rowCount} rows →</>
          )}
        </button>
      </div>
    </section>
  )
}
