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
  occasion_id: number | null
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

export interface SendStatus {
  paused: boolean
  dry_run: boolean
}

export interface Contact {
  id: number
  name: string
  nickname: string | null
  kind: 'person' | 'group'
  handle: string
  notes: string | null
  service: 'imessage' | 'sms' | null
  detected_service: 'imessage' | 'sms' | null
  timezone: string | null
  wants_personal: number
  occasions: number
  last_contact: string | null
  tags: string[]
}

export type OccasionKind = 'birthday' | 'anniversary' | 'holiday' | 'custom'

export interface Occasion {
  id: number
  contact_id: number
  kind: OccasionKind
  label: string
  date: string | null
  next: string | null
  lead_days: number
  template: string | null
  holiday_id: number | null
  source: 'direct' | 'tag'
}

export interface ContactDetail extends Omit<Contact, 'occasions'> {
  last_sent_at: string | null
  last_received_at: string | null
  occasions: Occasion[]
}

export interface SendResult {
  outcome: 'sent' | 'dry run' | 'failed' | 'unknown'
  status: Status
  error: string | null
}
