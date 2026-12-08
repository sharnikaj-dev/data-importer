import type { FieldType } from '../types'

const LABELS: Record<FieldType, string> = {
  string: 'Text',
  email: 'Email',
  number: 'Number',
  integer: 'Integer',
  date: 'Date',
  boolean: 'Boolean',
}

export function FieldTypeBadge({ type }: { type: FieldType }) {
  return <span className={`type-badge type-${type}`}>{LABELS[type]}</span>
}
