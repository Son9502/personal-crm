export type Status = 'draft' | 'approved' | 'sent' | 'skipped' | 'failed' | 'unknown'
export type Source = 'personal' | 'tag' | 'pool' | 'default'
export type AttachmentKind = 'photo' | 'video' | 'audio' | 'pdf'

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
  /** Someone with a time zone: it goes out at your daily run time there. */
  local_send?: LocalSend | null
  /** Sends spread out (Settings): the window here, for people without a time zone. */
  send_window?: { from: string; until: string } | null
  send_via: 'messages' | 'whatsapp'
  /** Sent from WhatsApp by you (one-tap send); null for Messages. */
  sent_via: 'whatsapp' | null
  /** The contact's time zone, if they have one. */
  timezone?: string | null
  /** What's attached, sent before the text (GET /outbox/{id}/attachment), or null. */
  attachment?: AttachmentKind | null
  /** Its file name, which they see too ("Invite.pdf"). */
  attachment_name?: string | null
  /** The attachment went; only the text is left to send. */
  attachment_sent?: boolean
  /** status 'unknown' that's really still going: being sent now (an attachment can take a
   *  minute), or its attachment is with Messages and the text follows once it's confirmed. */
  progress?: 'sending' | 'photo_pending' | null
  /** Its own send time ("HH:MM"), if you gave it one. */
  send_at?: string | null
  /** A send time of its own (own) or its holiday's: when it goes (their clock, and here). */
  send_time?: { at: string; until: string | null; timezone: string | null; your_time: string; own: boolean } | null
  /** One-tap send: links that open WhatsApp with the message filled in. */
  whatsapp?: {
    app_link: string | null; web_link: string | null; due: boolean
    /** When Carmen texts you to send it (your time, ISO), and when it did (UTC). */
    nudge_at?: string | null; nudged_at?: string | null
  } | null
}

export interface LocalSend {
  timezone: string
  their_time: string      // "09:05", their clock
  their_until: string | null   // with sends spread out: the end of the window there
  your_time: string       // ISO with offset: the same moment here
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
  rule: 'fixed' | 'weekday' | 'listed'
  when: string
  next: string | null
  greeting: string | null
  lead_days: number
  tags: string[]
  listed_dates: string[]
  contacts?: number
  /** "HH:MM": its messages go at this time on the day, not at the daily run. */
  send_at?: string | null
  /** All at exactly send_at, not spread out over the send_spread setting. */
  send_exact?: boolean
  /** The one-off command that wakes the Mac 5 minutes before (you run it). */
  wake_command?: string | null
}

export interface HolidayDetail extends Omit<Holiday, 'contacts'> {
  contacts: { occasion_id: number; source: 'direct' | 'tag'; lead_days: number;
    contact_id: number; name: string }[]
  excluded: { id: number; name: string }[]
}

export interface Tag {
  id: number
  name: string
  members: number
  holidays: string[]
  /** Reach out to members at least this often (days); null = not set. */
  every_days: number | null
  /** Tidy-up waits longer before suggesting to archive its people. */
  protected: number
  /** 0: no reach-out reminders for its people (unless they have their own interval). */
  reach_out: number
}

export interface TagChanges {
  added: number
  removed: number
  retired: number
}

export type Scope = 'personal' | 'tag' | 'pool'

export interface WrittenMessage {
  id: number
  holiday_id: number
  holiday: string
  scope: Scope
  contact_id: number | null
  contact: string | null
  tag_id: number | null
  tag: string | null
  year: number | null
  body: string
}

export interface PlanResult {
  created: OutboxItem[]
  warnings: string[]
}

export interface SendStatus {
  paused: boolean
  dry_run: boolean
  /** crm demo: made-up people; nothing is ever sent or read. */
  demo?: boolean
  /** A local Ollama model is set up (plain-words summaries, Improve). */
  llm?: boolean
  /** Ask Carmen can be used (a local model, not the demo), and with which model. */
  ask?: boolean
  ask_model?: string | null
}

export interface Contact {
  id: number
  name: string
  nickname: string | null
  kind: 'person' | 'group'
  handle: string
  notes: string | null
  service: 'imessage' | 'sms' | null
  detected_service: 'imessage' | 'sms' | 'rcs' | null
  /** whatsapp: one-tap send (you send each approved message from WhatsApp yourself). */
  send_via: 'messages' | 'whatsapp'
  /** Archived by the tidy-up (or by you): no drafts or reminders; null = active. */
  archived_at: string | null
  timezone: string | null
  wants_personal: number
  /** 1: their about line, reminders and catch-ups stay out of Improve → Personalize. */
  llm_private?: number
  /** What you call them, "bro, king": {term} is one of them */
  terms?: string | null
  occasions: number
  last_contact: string | null
  tags: string[]
  /** Sent + received over the timeframe asked for (default the last 3 months). */
  recent_messages: number
  /** Other numbers / emails they use; activity counts all of them. */
  other_handles: string[]
  /** Set by hand or from a vCard; null = split from the name (see first / last). */
  first_name: string | null
  last_name: string | null
  first: string | null
  last: string | null
  /** This contact is you (CRM_MY_HANDLE, or marked): no drafts, reminders or report. */
  is_me: boolean
  /** Their photo's id (changes when the photo does): /contacts/{id}/photo. null: none. */
  photo_id: number | null
  /** upload: you chose it; contacts: from the Contacts app (a later import may refresh it). */
  photo_source: 'upload' | 'contacts' | null
  /** They have a birthday on file. */
  has_birthday?: boolean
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
  /** An anniversary shared from a partner's (it follows theirs). */
  shared_from: number | null
  shared_from_contact?: { id: number; name: string } | null
}

/** One of a person's numbers or emails, with what it is (Mobile, Home, Work…). */
export interface HandleInfo {
  handle: string
  label: string | null
  /** The one messages go to. */
  main: boolean
  kind: 'phone' | 'email'
}

export interface ContactDetail extends Omit<Contact, 'occasions' | 'recent_messages'> {
  /** Each number and email with its name, the one messages go to first ([] for a group
   *  chat). New, so an older server may not send it. */
  handles?: HandleInfo[]
  /** A person whose main handle is a phone number: one-tap WhatsApp send is possible. */
  whatsapp_ok: boolean
  /** Their one-to-one messages either way in the last year, by service (RCS as SMS):
   *  why "auto" picked iMessage or SMS. null before the first sync. */
  service_counts: { imessage: number; sms: number } | null
  /** Most of your messages with them this year were on WhatsApp: offer to switch. */
  whatsapp_suggestion: WhatsAppSuggestion | null
  /** Where, when and through whom you met (null if nothing's known, or a group chat). */
  how_met: HowMet | null
  /** The latest of Messages and WhatsApp. */
  last_sent_at: string | null
  last_received_at: string | null
  /** WhatsApp alone; null if never on WhatsApp (or WhatsApp isn't on this Mac). */
  whatsapp_last_sent_at: string | null
  whatsapp_last_received_at: string | null
  /** From this Mac's call history; counts are for the last `months` months. */
  calls: CallSummary
  /** For the time zone box (people only): their number's country's zones, if it isn't
   *  yours, then common ones. */
  timezone_choices: TimezoneChoices | null
  occasions: Occasion[]
  keep_in_touch: KeepInTouch
  latest_note: NoteRef | null
}

export interface KeepInTouch {
  /** Their own interval: 0 = never remind me, null = go by their tags. */
  own_every_days: number | null
  /** The interval in effect, and where it comes from ("their own" or a tag's name). */
  every_days: number | null
  every_from: string | null
  every_text: string
  snoozed_until: string | null
  due: boolean
  /** Only in touch around holidays and their own occasions (see DueRow.holiday_only). */
  holiday_only: string | null
  summary: string | null
  due_in: number | null
}

export interface NoteRef {
  id: number
  day: string
  body: string
}

/** GET /notes: notes across everyone, newest first. */
export interface RecentNotes {
  total: number
  rows: (NoteRef & { contact_id: number; name: string })[]
}

/** A note, or a logged call / catch-up (type: touch). */
export interface TimelineItem {
  type: 'note' | 'touch'
  id: number
  day: string
  body: string | null
  kind: 'call' | 'in-person' | 'other' | null
}

export type TimelineType = 'event' | 'message' | 'note' | 'touch' | 'call' | 'texts' | 'gift' | 'reminder'
  | 'milestone' | 'contact'

/** One thing on a contact's timeline (GET /contacts/{id}/timeline). */
export interface HowMet {
  place: string | null
  /** "2019", "2019-06" or "2019-06-14": as precise as you remember. */
  on: string | null
  note: string | null
  /** Who introduced you ("You" can't be). */
  through: { id: number; name: string } | null
  event: { id: number; name: string; day: string; place: string | null } | null
}

export interface TimelineEntry {
  type: TimelineType
  id: number | null
  /** YYYY-MM-DD; a month of texting sits at its last day (or today). */
  day: string
  title: string
  body: string | null
  /** Messages: sent, skipped, failed or unknown. */
  status?: string
  attachment?: string | null
  /** Texting: YYYY-MM. */
  month?: string
  kind?: string | null
  /** Events: you met them there. */
  met?: boolean
  upcoming?: boolean
  time?: string | null
  /** When you met (kind "met"): only the year or month may be known; day is its first day. */
  precision?: 'year' | 'month' | 'day'
}

export interface TimelineData {
  items: TimelineEntry[]
  counts: Record<TimelineType, number>
  types: TimelineType[]
}

export interface Reminder {
  id: number
  contact_id: number
  name: string
  body: string
  due_on: string
  done_at: string | null
  /** Negative: overdue. */
  days_left: number
}

export interface DueRow {
  id: number
  name: string
  kind: 'person' | 'group'
  tags: string[]
  /** Their photo (see Contact.photo_id). */
  photo_id: number | null
  due: boolean
  reasons: string[]
  never_in_touch: boolean
  days_since: number | null
  last_in_touch: string | null
  overdue_by: number | null
  due_in: number | null
  every_days: number | null
  every_from: string | null
  usual_gap: number | null
  /** "only in touch around Christmas and their birthday: 4 of 4 days this year": you're
   *  only in touch around holidays and their own occasions, so they're nudged in between. */
  holiday_only: string | null
  snoozed_until: string | null
  latest_note: NoteRef | null
  you_start: number | null
  who_starts: string | null
  open_reminders: number
  summary: string | null
}

export interface SendResult {
  outcome: 'sent' | 'dry run' | 'failed' | 'unknown'
  status: Status
  error: string | null
}

export interface ActivityMonth {
  month: string
  /** Messages and WhatsApp together. */
  sent: number
  received: number
  /** How many of that month's messages (either way) were on WhatsApp. */
  whatsapp: number
}

export interface ReportPerson {
  id: number
  name: string
  kind: 'person' | 'group'
  tags: string[]
  sent: number
  received: number
  total: number
  /** How many of `total` were on WhatsApp (the rest: Messages). */
  whatsapp: number
  /** Calls that connected, either way, in the period (not part of `total`). */
  calls: number
  active_months: number
  trend: number[]
  last_contact: string | null
  days_since: number | null
  /** Typical days between days in touch (last year); null without enough history. */
  usual_gap: number | null
  slipping: boolean
  overdue_by: number | null
  /** "usually every 9 days; it's been 30 days" */
  rhythm: string
  /** Percent of conversations you started; null with too few to tell. */
  you_start: number | null
  latest_note: NoteRef | null
}

export interface Report {
  months: string[]
  tag: string | null
  last_synced: string | null
  /** Contacts added after the last Messages sync (no activity counted yet). */
  added_since_sync: number
  people: ReportPerson[]
  totals: { contacts: number; in_touch: number; quiet: number; slipping: number; sent: number;
    received: number; whatsapp: number; calls: number }
  /** Month by month, for the graph. */
  monthly: { month: string; sent: number; received: number; calls: number }[]
  /** Averages over the people you were in touch with in the period. */
  averages: { you_start: number | null; sent_per_month: number | null; received_per_month: number | null;
    calls_per_month: number | null }
}

/** Up to three people side by side (GET /report/compare). */
export interface CompareData {
  months: string[]
  last_synced: string | null
  people: { id: number; name: string; kind: 'person' | 'group'; photo_id: number | null; total: number; calls: number
    monthly: { month: string; sent: number; received: number; total: number; whatsapp: number; calls: number }[] }[]
}

export interface TagReport {
  months: string[]
  last_synced: string | null
  tags: { name: string; members: number; in_touch: number; reached_30d: number; quiet: string[];
    median_gap: number | null; slipping: string[];
    sent: number; received: number }[]
}

export interface Chat {
  id: string
  group: boolean
  name: string
  named: boolean
  members: string[]
  /** Members' phone numbers / emails as Messages has them. */
  handles: string[]
  last: string | null
  contact: { id: number; name: string } | null
}

export interface Rhythm {
  usual_gap?: number | null
  active_days?: number
  silence?: number
  slipping?: boolean
  overdue_by?: number | null
  text: string
}

export interface Patterns {
  sent: number
  received: number
  starts: { you: number; them: number }
  reply_minutes: { you: number | null; them: number | null }
  hours: number[]
  weekdays: number[]
  kinds: Record<string, { sent: number; received: number }>
  group: boolean
  since: string
  computed_at: string
}

/** Someone in a group chat: what they did in that chat only. */
export interface GroupMember {
  handle: string
  contact: { id: number; name: string } | null
  starts: number
  messages: number
  current: boolean
}

export interface PatternsResponse {
  patterns: Patterns | null
  members: GroupMember[]
  summary: string
  ai_summary: string | null
  you_start: number | null
  busiest_period: string | null
  weekend_share: number | null
}

export type CalendarKind = 'birthday' | 'anniversary' | 'occasion' | 'holiday' | 'event' | 'message' | 'reminder'
  | 'reach_out'

/** One thing on the calendar (GET /calendar). Which fields are set depends on the kind. */
export interface CalendarEvent {
  day: string
  kind: CalendarKind
  title: string
  contact_id?: number
  name?: string
  /** Your own date ("You"): nothing is drafted for it. */
  me?: boolean
  /** A couple's shared anniversary, shown once: the other partner. */
  with?: { contact_id: number; name: string }
  detail?: string | null
  draft_on?: string          // birthday, anniversary, occasion, holiday: when the draft is made
  occasion_id?: number
  holiday_id?: number
  people?: number            // holiday: how many get it; event: how many were there
  event_id?: number
  time?: string | null       // event: HH:MM it starts
  ends?: string | null
  labels?: string[]           // event: its own labels
  outbox_id?: number
  status?: string            // message
  reminder_id?: number
  done?: boolean
  overdue?: boolean
  due_now?: boolean          // reach_out: due today, not later
  relation_id?: number       // birthday of a relative who isn't a contact
  gift_ideas?: number        // birthday: ideas not given yet
}

export interface CalendarResponse {
  start: string
  end: string
  today: string
  events: CalendarEvent[]
}

/** Someone's relative: another contact (other_id) or just a name. */
export interface Relative {
  id: number
  contact_id: number
  relation: 'partner' | 'child' | 'parent' | 'sibling' | 'other'
  label: string | null
  word: string
  other_id: number | null
  name: string
  birthday: string | null
  next_birthday: string | null
  turns: number | null
  share_anniversary: boolean | null
}

export interface GiftIdea {
  id: number
  contact_id: number
  body: string
  given_on: string | null
  created_at: string
}

export interface CallSummary {
  last_call_at: string | null
  last_outgoing_at: string | null
  last_incoming_at: string | null
  months: number
  outgoing: number
  incoming: number
  missed: number
  minutes: number
}

export interface ZoneChoice { zone: string; label: string }

export interface TimezoneChoices {
  suggested: { code: string; country: string; zones: ZoneChoice[] } | null
  common: ZoneChoice[]
}

/** GET /today: one occasion today and what's happening about it. */
export interface TodayOccasion {
  kind: 'birthday' | 'anniversary' | 'occasion' | 'holiday'
  title: string
  name?: string
  contact_id?: number
  detail?: string | null
  relative?: boolean        // a relative who isn't a contact: no text is ever planned
  /** sent · sending · waiting · failed · unknown · skipped · none (people only) */
  plan?: string
  plan_text: string
  act: boolean              // may need you: nothing goes out unless you do something
  outbox_id?: number | null
  holiday_id?: number
  people?: number
}

export interface TodayOverview {
  day: string
  occasions: TodayOccasion[]
  drafts_waiting: number
  whatsapp_due: number
  reminders: Reminder[]
  reach_out: { id: number; name: string; summary: string }[]
  reach_out_total: number
  coming_up: CalendarEvent[]
}

/** GET /time-zones/fill: people abroad with no time zone. */
/** Someone you mostly talk to on WhatsApp, still sent to through Messages (last 12 months). */
export interface WhatsAppSuggestion {
  id: number
  name: string
  whatsapp: number
  messages: number
}

export interface ZoneFillPlan {
  /** Their country has one time zone: safe to set. */
  fill: { id: number; name: string; handle: string; country: string; zone: string; label: string }[]
  /** Several time zones: pick one. */
  choose: { id: number; name: string; handle: string; country: string; code: string }[]
  /** The same people by country, most first, with the country's zones. */
  countries: { code: string; country: string; zones: { zone: string; label: string }[]
    people: { id: number; name: string; handle: string }[] }[]
}

/** An event in the list (GET /events). */
export interface EventRow {
  id: number
  name: string
  day: string
  /** HH:MM */
  starts_at: string | null
  ends_at: string | null
  /** After today: who's going, not who was there. */
  upcoming: boolean
  has_follow_up: boolean
  place: string | null
  notes: string | null
  calendar_uid: string | null
  people: number
  met: number
  names: string[]
  /** A few of them for the list (people you met and with photos first). */
  faces?: { id: number; name: string; photo_id: number | null }[]   // up to 4, met there first
  /** Its own labels (Work, Family), by name; new, so an older server may not send them. */
  labels?: string[]
}

export interface EventPerson {
  id: number
  name: string
  met: number
  note: string | null
  is_me: number
  /** Their message after the event, once drafted. */
  outbox_id: number | null
  status: string | null
}

/** One event with who was there (GET /events/{id}). */
export interface EventDetail {
  id: number
  name: string
  day: string
  starts_at: string | null
  ends_at: string | null
  upcoming: boolean
  /** The message after it ({first} {last} {name} {event}), drafted the day after. */
  follow_up: string | null
  /** When the message after goes: the day after, or today once that's passed. */
  follow_up_on: string
  place: string | null
  notes: string | null
  calendar_uid: string | null
  created_at: string
  people: EventPerson[]
  /** Its own labels (Work, Family), by name. */
  labels?: string[]
}

/** What giving everyone at an event a tag did (POST /events/{id}/tag). */
export interface EventTagResult {
  tagged: number
  already: number
  /** Holidays the tag gave them. */
  added: number
}

/** One event from the Calendar app, as it would come in (POST /events/calendar/preview). */
export interface CalendarItem {
  /** Calendar's id and the day: what makes it "in already". */
  key: string
  title: string
  day: string
  starts_at: string | null
  ends_at: string | null
  all_day: boolean
  place: string | null
  calendar: string | null
  /** Attendees who are your contacts. */
  people: { id: number; name: string; how: 'email' | 'name' }[]
  /** Attendees who aren't, and their names (up to 20). */
  others: number
  other_names: string[]
  event_id: number | null
}

export type LinkKind = 'family' | 'friends' | 'close' | 'work' | 'acquaintances' | 'other'

export interface Suggestion {
  a: { id: number; name: string }
  b: { id: number; name: string }
  /** "both in Book club", "both at Jo's party", "both tagged Coworkers" */
  reasons: string[]
  /** The likely link: work for a tag like "Coworkers", else friends. */
  kind: LinkKind
}

/** One person's connections (GET /contacts/{id}/connections). */
export interface ContactConnections {
  met_through: { id: number; name: string; note: string | null; event: { id: number; name: string; day: string } | null } | null
  introduced: { id: number; name: string; note: string | null }[]
  /** id is null for a family link from Family & gifts (edit it there). */
  links: { id: number | null; other: { id: number; name: string; me: boolean }; kind: LinkKind; word: string; note: string | null }[]
  /** The named circles they're in. */
  circles: { id: number; name: string }[]
  suggestions: Suggestion[]
}

/** A circle you named yourself (GET /circles). */
export interface NamedCircle {
  id: number
  name: string
  members: { id: number; name: string; archived: boolean }[]
}

export type GraphEdgeKind = 'met' | LinkKind | 'member' | 'at' | 'you'

export interface GraphNode {
  /** A contact id; "e<id>" for an event; "you" when no contact is marked as you. */
  id: number | string
  name: string
  kind: 'me' | 'person' | 'group' | 'event'
  /** Events only. */
  day?: string
  /** People only: their photo (see Contact.photo_id). */
  photo_id?: number | null
  tags: string[]
  about: string | null
  links: number
  introduced: number
}

export interface GraphEdge {
  a: number | string
  b: number
  kind: GraphEdgeKind
  word: string
  note: string | null
  /** "met" only: the event you met them at. */
  event?: { id: number; name: string; day: string } | null
}

/** The connections graph (GET /connections). */
export interface ConnectionsGraph {
  nodes: GraphNode[]
  edges: GraphEdge[]
  /** Your named circles (kind custom, with circle_id) first, then the ones found on their own. */
  circles: { key: string; kind: 'custom' | 'family' | 'through' | 'group' | 'event' | 'tag'; name: string; id: number | string; circle_id?: number; members: number[] }[]
  most_connected: { id: number; name: string; links: number } | null
  connector: { id: number; name: string; introduced: number } | null
  people: number
  links: number
  suggestions: Suggestion[]
}
