/** The message after an event, with its placeholders. */
export default function FollowUpField({ value, onChange, id }: { value: string; onChange: (v: string) => void; id: string }) {
  return (
    <div className="field">
      <label htmlFor={id}>Message after</label>
      <textarea id={id} rows={2} required maxLength={1000} value={value} onChange={(e) => onChange(e.target.value)} />
      <span className="muted small">
        <code>{'{first}'}</code> their first name (or nickname), <code>{'{last}'}</code>, <code>{'{name}'}</code>,{' '}
        <code>{'{event}'}</code> the event. Each one is a draft you approve (and can change) in Drafts.
      </span>
    </div>
  )
}
