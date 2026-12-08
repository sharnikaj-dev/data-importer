import { useState } from 'react'
import type { FieldType, SchemaField, TargetSchema, TargetSchemaCreate } from '../types'
import { formatApiError } from '../api'
import { FieldTypeBadge } from './FieldTypeBadge'

interface SchemaSelectorProps {
  schemas: TargetSchema[]
  selectedId: number | null
  busy: string | null
  onSelect: (id: number) => void
  onCreate: (payload: TargetSchemaCreate) => Promise<boolean>
}

interface DraftField {
  id: number
  name: string
  type: FieldType
  required: boolean
  allowedValues: string
  regex: string
}

const FIELD_TYPES: Array<{ value: FieldType; label: string }> = [
  { value: 'string', label: 'Text' },
  { value: 'email', label: 'Email' },
  { value: 'number', label: 'Number' },
  { value: 'integer', label: 'Integer' },
  { value: 'date', label: 'Date' },
  { value: 'boolean', label: 'Boolean' },
]

let nextDraftId = 1

function emptyField(): DraftField {
  nextDraftId += 1
  return {
    id: nextDraftId,
    name: '',
    type: 'string',
    required: false,
    allowedValues: '',
    regex: '',
  }
}

export function SchemaSelector({
  schemas,
  selectedId,
  busy,
  onSelect,
  onCreate,
}: SchemaSelectorProps) {
  const [builderOpen, setBuilderOpen] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [fields, setFields] = useState<DraftField[]>([emptyField()])
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  function openBuilder() {
    setBuilderOpen(true)
    setName('')
    setDescription('')
    setFields([emptyField()])
    setFormError(null)
  }

  function updateField(id: number, patch: Partial<DraftField>) {
    setFields((current) =>
      current.map((field) => (field.id === id ? { ...field, ...patch } : field)),
    )
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)

    const trimmedName = name.trim()
    if (!trimmedName) {
      setFormError('Schema name is required.')
      return
    }

    const seen = new Set<string>()
    for (const field of fields) {
      const fieldName = field.name.trim()
      if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(fieldName)) {
        setFormError('Field names must start with a letter or underscore and use only letters, numbers, or underscores.')
        return
      }
      if (seen.has(fieldName.toLowerCase())) {
        setFormError(`Duplicate field name: ${fieldName}`)
        return
      }
      seen.add(fieldName.toLowerCase())
      if (field.regex.trim()) {
        try {
          new RegExp(field.regex.trim())
        } catch {
          setFormError(`Invalid regex for ${fieldName}.`)
          return
        }
      }
    }

    const payloadFields: SchemaField[] = fields.map((field) => {
      const allowedValues = field.allowedValues
        .split(',')
        .map((value) => value.trim())
        .filter(Boolean)
      return {
        name: field.name.trim(),
        type: field.type,
        required: field.required,
        ...(allowedValues.length > 0 ? { allowed_values: allowedValues } : {}),
        ...(field.regex.trim() ? { regex: field.regex.trim() } : {}),
      }
    })

    setSubmitting(true)
    try {
      const created = await onCreate({
        name: trimmedName,
        description: description.trim() || null,
        fields: payloadFields,
      })
      if (created) {
        setBuilderOpen(false)
        setFields([emptyField()])
      }
    } catch (error) {
      setFormError(formatApiError(error))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="panel" id="schema-panel" aria-labelledby="schema-heading">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Step 1</p>
          <h2 id="schema-heading">Choose a target schema</h2>
          <p className="panel-subtitle">
            Pick where your uploaded records should land, or define a custom shape.
          </p>
        </div>
        {!builderOpen && (
          <button type="button" className="button button-secondary" onClick={openBuilder}>
            <span aria-hidden="true">＋</span> Custom schema
          </button>
        )}
      </div>

      <div className="schema-grid">
        {schemas.map((schema) => {
          const selected = schema.id === selectedId
          return (
            <button
              type="button"
              key={schema.id}
              className={`schema-card ${selected ? 'selected' : ''}`}
              onClick={() => onSelect(schema.id)}
              aria-pressed={selected}
              disabled={Boolean(busy)}
            >
              <span className="schema-card-top">
                <span className="schema-title">{schema.name}</span>
                <span className="radio-mark" aria-hidden="true">
                  {selected && <span />}
                </span>
              </span>
              <span className="schema-description">
                {schema.description || 'Custom target schema'}
              </span>
              <span className="field-chip-list">
                {schema.fields.map((field) => (
                  <span className="field-chip" key={field.name}>
                    {field.name}
                    {field.required && <span className="required-dot">*</span>}
                  </span>
                ))}
              </span>
            </button>
          )
        })}
      </div>

      {builderOpen && (
        <form className="schema-builder" onSubmit={handleSubmit}>
          <div className="builder-header">
            <div>
              <h3>Create a custom schema</h3>
              <p>Define the fields and rules for clean records.</p>
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={() => setBuilderOpen(false)}
              aria-label="Close custom schema form"
            >
              ×
            </button>
          </div>

          <div className="builder-meta">
            <label className="form-field">
              <span>Schema name</span>
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="e.g. Subscription Events"
                maxLength={150}
                required
              />
            </label>
            <label className="form-field">
              <span>Description <em>optional</em></span>
              <input
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="What kind of records does this schema hold?"
                maxLength={1000}
              />
            </label>
          </div>

          <div className="builder-fields">
            <div className="builder-fields-head">
              <span>Target fields</span>
              <span className="muted">Required fields must be mapped before validation.</span>
            </div>
            {fields.map((field, index) => (
              <div className="builder-field-row" key={field.id}>
                <div className="builder-field-index">{index + 1}</div>
                <label className="form-field field-name">
                  <span>Field key</span>
                  <input
                    value={field.name}
                    onChange={(event) => updateField(field.id, { name: event.target.value })}
                    placeholder="e.g. customer_email"
                    required
                  />
                </label>
                <label className="form-field field-type">
                  <span>Type</span>
                  <select
                    value={field.type}
                    onChange={(event) =>
                      updateField(field.id, { type: event.target.value as FieldType })
                    }
                  >
                    {FIELD_TYPES.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="form-field field-allowed">
                  <span>Allowed values <em>optional</em></span>
                  <input
                    value={field.allowedValues}
                    onChange={(event) =>
                      updateField(field.id, { allowedValues: event.target.value })
                    }
                    placeholder="free, pro, enterprise"
                  />
                </label>
                <label className="form-field field-regex">
                  <span>Regex <em>optional</em></span>
                  <input
                    value={field.regex}
                    onChange={(event) => updateField(field.id, { regex: event.target.value })}
                    placeholder="^[A-Z0-9-]+$"
                  />
                </label>
                <label className="required-toggle">
                  <input
                    type="checkbox"
                    checked={field.required}
                    onChange={(event) =>
                      updateField(field.id, { required: event.target.checked })
                    }
                  />
                  Required
                </label>
                <button
                  type="button"
                  className="icon-button danger"
                  onClick={() =>
                    setFields((current) => current.filter((item) => item.id !== field.id))
                  }
                  disabled={fields.length === 1}
                  aria-label={`Remove field ${index + 1}`}
                >
                  ×
                </button>
              </div>
            ))}
          </div>

          {formError && (
            <p className="inline-error" role="alert">
              {formError}
            </p>
          )}

          <div className="builder-actions">
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setFields((current) => [...current, emptyField()])}
            >
              + Add field
            </button>
            <div className="builder-actions-right">
              <button
                type="button"
                className="button button-ghost"
                onClick={() => setBuilderOpen(false)}
              >
                Cancel
              </button>
              <button type="submit" className="button button-primary" disabled={submitting || Boolean(busy)}>
                {submitting ? 'Creating…' : 'Create schema'}
              </button>
            </div>
          </div>
        </form>
      )}

      <div className="type-legend" aria-label="Supported field types">
        {FIELD_TYPES.map((option) => (
          <span key={option.value} className="legend-item">
            <FieldTypeBadge type={option.value} /> {option.label}
          </span>
        ))}
      </div>
    </section>
  )
}
