export type Status = 'draft' | 'approved' | 'sent' | 'skipped' | 'failed' | 'unknown'
export type Source = 'personal' | 'tag' | 'pool' | 'default'

export interface OutboxItem {
  id: number
  send_on: string
  status: Status
  body: string
  error: string | null
  attempted_at: string | null
  sent_at: string | null
  source: Source | null
  note: string | null
  contact_id: number
  name: string
  kind: 'person' | 'group'
  label: string | null
  holiday_id: number | null
  tag_choices: string[]
}

export interface BulkRow {
  id: number
  send_on: string
  status: Status
  body: string
  source: Source | null
  note: string | null
  name: string
  label: string | null
}

export interface BulkResult {
  matched: BulkRow[]
  left_out: BulkRow[]
  changed: number
}

export interface Holiday {
  id: number
  name: string
  next: string | null
}

export interface Tag {
  id: number
  name: string
  members: number
}

export interface PlanResult {
  created: OutboxItem[]
  warnings: string[]
}
