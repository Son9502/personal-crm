import { useContext, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { todayIso } from '../dates.ts'
import { addMinutes, fmtClock, fmtDateTime, fmtDay, type Prefs } from '../prefs.ts'
import { PrefsContext } from '../prefsContext.ts'
import { useSendStatus } from '../status.ts'
import { useAction } from '../useAction.ts'
import PhoneSection from '../components/PhoneSection.tsx'
import { CleanupSection, StartOverSection } from '../components/CleanupSection.tsx'

/** Settings: how the app looks, how dates read, results per page, when the daily run
 *  happens, and exporting contacts as a .vcf file. Saved as soon as you change them. */

/** The sections, in the order the list on the left shows them. */
const SECTIONS = [
  { key: 'appearance', label: 'Appearance' },
  { key: 'dates', label: 'Dates and times' },
  { key: 'lists', label: 'Lists' },
  { key: 'reach-out', label: 'Reach-out reminders' },
  { key: 'daily-run', label: 'Daily run' },
  { key: 'suggestions', label: 'Suggestions' },
  { key: 'phone', label: 'Phone' },
  { key: 'export', label: 'Export' },
  { key: 'tidy-up', label: 'Tidy-up' },
  { key: 'clean-up', label: 'Clean up' },
  { key: 'start-over', label: 'Start over' },
] as const
type Section = typeof SECTIONS[number]['key']

const ACCENT_SWATCH: Record<string, string> = {
  green: '#2f6f5e', blue: '#2459a8', purple: '#6a3fa0', orange: '#a6501a', pink: '#a33a6b', gray: '#4a4d52',
}

function Choices({ name, label, value, options, onPick, busy, swatch }: {
  name: keyof Prefs
  label: string
  value: string
  /** Missing when the server is older than this page (not restarted yet): left out, not a crash. */
  options: { value: string; label: string }[] | undefined
  onPick: (key: keyof Prefs, value: string) => void
  busy: boolean
  swatch?: boolean
}) {
  if (!options) return null
  return (
    <fieldset className="choices">
      <legend>{label}</legend>
      {options.map((o) => (
        <label key={o.value} className={`choice${o.value === value ? ' on' : ''}`}>
          <input type="radio" name={name} value={o.value} checked={o.value === value} disabled={busy}
            onChange={() => onPick(name, o.value)} />
          {swatch && <span className="accent-dot" style={{ background: ACCENT_SWATCH[o.value] }} aria-hidden />}
          {o.label}
        </label>
      ))}
    </fieldset>
  )
}

/** Every 5 minutes from `earliest` to `latest` ("HH:MM"), plus `current` if it's off that
 *  grid (set with `crm settings`), so the list only offers times the app accepts. */
function runTimes(earliest: string, latest: string, current: string): string[] {
  const mins = (t: string) => { const [h, m] = t.split(':').map(Number); return h * 60 + m }
  const hhmm = (n: number) => `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`
  const out: string[] = []
  for (let n = mins(earliest); n <= mins(latest); n += 5) out.push(hhmm(n))
  if (!out.includes(current)) out.push(current)
  return out.sort()
}

function clearSavedPageSizes(): void {
  try {
    for (const key of Object.keys(localStorage)) if (key.startsWith('pageSize:')) localStorage.removeItem(key)
  } catch { /* storage off */ }
}

export default function Settings() {
  const { info, save, reset } = useContext(PrefsContext)
  const act = useAction()
  const [flash, setFlash] = useState<string | null>(null)
  const [runTime, setRunTime] = useState<string | null>(null)  // null: not being edited
  const [params, setParams] = useSearchParams()
  const asked = params.get('section')
  const section: Section = SECTIONS.some((x) => x.key === asked) ? asked as Section : 'appearance'
  const go = (key: Section) => { setFlash(null); setParams({ section: key }, { replace: true }) }

  const { llm } = useSendStatus()
  if (!info) return <main className="page"><h1>Settings</h1><p className="muted">Loading…</p></main>
  const v = info.values
  const run = info.daily_run
  const timeShown = runTime ?? v.daily_run_time

  async function pick(key: keyof Prefs, value: string) {
    if (key === 'page_size') clearSavedPageSizes()
    setFlash(null)
    if (await act.run(async () => { await save({ [key]: value }); return true })) setFlash('Saved.')
  }

  async function saveRunTime(e: React.FormEvent) {
    e.preventDefault()
    if (timeShown < run.early && !confirm(
      `The daily run is also when the day's birthday and holiday messages go out. ` +
      `Send them as early as ${fmtClock(timeShown)}?`)) return
    setFlash(null)
    if (await act.run(async () => { await save({ daily_run_time: timeShown }); return true })) {
      setRunTime(null)
      setFlash(`The daily run now happens at ${fmtClock(timeShown)}.`)
    }
  }

  function exportVcf(e: React.MouseEvent) {
    if (!confirm('The .vcf file is NOT encrypted: names, numbers, emails, birthdays and tags of everyone ' +
      'in the app. Save it somewhere private and delete it when you’re done. Download it?')) e.preventDefault()
  }

  async function resetAll() {
    if (!confirm('Put every setting back to its default (including the daily run time)?')) return
    clearSavedPageSizes()
    setFlash(null)
    if (await act.run(async () => { await reset(); return true })) {
      setRunTime(null)
      setFlash('Back to the defaults.')
    }
  }

  return (
    <main className="page settings">
      <div className="page-head">
        <div>
          <h1>Settings</h1>
          <p className="muted">Saved as soon as you change them, and the same in every browser.</p>
        </div>
      </div>
      {act.error && <p className="error">{act.error}</p>}
      {flash && !act.error && <p className="ok" role="status">{flash}</p>}

      <div className="settings-layout">
        <nav className="settings-nav" aria-label="Settings sections">
          {SECTIONS.map((x) => (
            <button key={x.key} type="button" className={section === x.key ? 'on' : ''}
              aria-current={section === x.key ? 'page' : undefined} onClick={() => go(x.key)}>{x.label}</button>
          ))}
        </nav>
        <div className="settings-body">
        {section === 'appearance' && (
          <section className="card stack">
            <h2>Appearance</h2>
            <Choices name="theme" label="Theme" value={v.theme} options={info.choices.theme} onPick={pick} busy={act.busy} />
            <Choices name="accent" label="Accent colour" value={v.accent} options={info.choices.accent}
              onPick={pick} busy={act.busy} swatch />
            <Choices name="font" label="Font" value={v.font} options={info.choices.font} onPick={pick} busy={act.busy} />
            <Choices name="text_size" label="Text size" value={v.text_size} options={info.choices.text_size}
              onPick={pick} busy={act.busy} />
            <p className="preview card">The quick brown fox: <button className="primary" type="button" tabIndex={-1}>A button</button>
              {' '}<span className="badge">a tag</span> <span className="muted">and some quieter text.</span></p>
          </section>
        )}
        {section === 'dates' && (
          <section className="card stack">
            <h2>Dates and times</h2>
            <Choices name="date_format" label="Dates" value={v.date_format} options={info.choices.date_format}
              onPick={pick} busy={act.busy} />
            <Choices name="time_format" label="Times" value={v.time_format} options={info.choices.time_format}
              onPick={pick} busy={act.busy} />
            <Choices name="week_start" label="Weeks start on (Calendar)" value={v.week_start}
              options={info.choices.week_start} onPick={pick} busy={act.busy} />
            <p className="muted small">Today is {fmtDay(todayIso())}; the daily run is at {fmtClock(v.daily_run_time)}.</p>
          </section>
        )}
        {section === 'lists' && (
          <section className="card stack">
            <h2>Lists</h2>
            <Choices name="page_size" label="Results per page to start with" value={v.page_size}
              options={info.choices.page_size} onPick={pick} busy={act.busy} />
            <p className="muted small">Changing this applies to every list, including ones where you'd picked a
              different number.</p>
            <Choices name="import_ticked" label="Importing contacts: start with" value={v.import_ticked}
              options={info.choices.import_ticked} onPick={pick} busy={act.busy} />
          </section>
        )}
        {section === 'reach-out' && (
          <section className="card stack">
            <h2>Reach-out reminders</h2>
            <Choices name="reach_out" label="“It’s been a while with …” reminders" value={v.reach_out}
              options={info.choices.reach_out} onPick={pick} busy={act.busy} />
            <p className="muted small">On: people past their interval (from a tag or their own) or well past your usual
              rhythm show up on <Link to="/reach-out">Reach out</Link>, in the digest and the menu bar. Turn them off for a
              tag on its page under Tags, or for one person on their page (Keep in touch → Off). Someone with their own
              interval still gets theirs when their tag is off. Your own follow-up reminders aren’t affected.</p>
          </section>
        )}
        {section === 'suggestions' && (
          <section className="card stack">
            <h2>Suggestions (Improve)</h2>
            <p className="muted small"><strong>Improve</strong> on a draft or in Write a message asks the model on this
              Mac (Ollama) to fix typos, suggest versions, or make it shorter, warmer or personal. Nothing changes until
              you pick one, and nothing leaves this Mac. {llm ? '' : 'Ollama isn’t set up yet: see Help → Improve.'}</p>
            <Choices name="personalize" label="Personalize may use" value={v.personalize}
              options={info.choices.personalize} onPick={pick} busy={act.busy} />
            <p className="muted small">Everything: their family, how you met, their age on a birthday, their about line,
              a reminder about them, and a call or event with them in the last few weeks. Only family and how you met:
              the first two. Never gift ideas, dated notes or anything from Messages. To keep one person’s about line, reminders
              and catch-ups out, tick “Keep … out of Improve suggestions” when editing them.</p>
            <Choices name="match_style" label="Match my style" value={v.match_style}
              options={info.choices.match_style} onPick={pick} busy={act.busy} />
            <p className="muted small">On: 3 versions, Shorter, Warmer and Personalize are shown up to five messages
              you’ve sent through Carmen (newest first, the last two years), so they sound like you. Every name in them
              is hidden first, and a suggestion that borrows from one is dropped. Not the built-in greetings, not
              messages to someone kept out of Improve, never anything from Messages. Fix typos doesn’t use them.</p>
            <Choices name="reword_drafts" label="Reword new default drafts automatically" value={v.reword_drafts}
              options={info.choices.reword_drafts} onPick={pick} busy={act.busy} />
            <p className="muted small">On: each new holiday or birthday draft that would get the built-in greeting is
              reworded by the model before you see it (as it was before, with CRM_OLLAMA_MODEL set). Off: drafts stay as
              written, and you ask with Improve when you want.</p>
          </section>
        )}
        {section === 'daily-run' && (
          <section className="card stack">
            <h2>Daily run</h2>
            <p>Every morning the app reads Messages and WhatsApp, makes new drafts, <strong>sends the day's approved
              messages</strong>, and texts you the digest. Choose when (between {fmtClock(run.earliest)} and
              {' '}{fmtClock(run.latest)}); it starts within 5 minutes of that time, or when the Mac wakes.</p>
            <form className="field inline" onSubmit={saveRunTime}>
              <label htmlFor="run-time" className="sr-only">Daily run time</label>
              <select id="run-time" value={timeShown} disabled={act.busy} onChange={(e) => setRunTime(e.target.value)}>
                {runTimes(run.earliest, run.latest, v.daily_run_time).map((t) => (
                  <option key={t} value={t}>{fmtClock(t)}</option>
                ))}
              </select>
              <button className="primary" disabled={act.busy || runTime === null || runTime === v.daily_run_time}>
                Save time</button>
              {timeShown < run.early && <span className="warn-text small">Early: messages go out then too.</span>}
            </form>
            <Choices name="send_spread" label="Spread the day's messages over" value={v.send_spread}
              options={info.choices.send_spread} onPick={pick} busy={act.busy} />
            <p className="muted small">
              {v.send_spread === '0'
                ? 'Off: everyone gets theirs at the daily run, at the same moment.'
                : `Each message goes at its own random minute between ${fmtClock(v.daily_run_time)} and ` +
                  `${fmtClock(addMinutes(v.daily_run_time, Number(v.send_spread)))} (for people with a time zone, ` +
                  'that window in their time), so people don’t all get theirs at once.'}
            </p>
            <Choices name="whatsapp_nudges" label="WhatsApp messages: text me when it’s time to send"
              value={v.whatsapp_nudges} options={info.choices.whatsapp_nudges} onPick={pick} busy={act.busy} />
            {v.whatsapp_nudges === 'on' && (
              <Choices name="nudge_night" label="When that’s late at night for me (10 PM to 7 AM)"
                value={v.nudge_night} options={info.choices.nudge_night} onPick={pick} busy={act.busy} />
            )}
            <p className="muted small">Carmen can’t send on WhatsApp, so for someone with a time zone, or a message
              with its own time (New Year’s at midnight), it texts you the link when it’s due there. Others stay in
              the morning digest. Once WhatsApp shows you messaged them, it’s marked sent.</p>
            <p className="muted small">Last scheduled run: {fmtDateTime(run.last_scheduled_run, 'not yet')}.
              If you set the daily job up before this setting existed, run <code>ops/install-daily.sh</code> once
              so it follows this time.</p>
          </section>
        )}
        {section === 'phone' && <PhoneSection />}
        {section === 'export' && (
          <section className="card stack">
            <h2>Export</h2>
            <p>Download everyone as a <strong>.vcf</strong> file for Apple Contacts, Google Contacts or a phone:
              names, nicknames, every number and email, birthdays, anniversaries, and tags as groups. Group chats
              aren't included. The file isn't encrypted.</p>
            <p><a className="button-link" href="/export/contacts.vcf" download onClick={exportVcf}>Download contacts (.vcf)</a></p>
            <p className="muted small">Everything else (CSV files, plus the same .vcf) comes from <code>crm export</code>,
              saved owner-only. To bring contacts in instead, see <Link to="/contacts/import">Import</Link>.</p>
          </section>
        )}
        {section === 'tidy-up' && (
          <section className="card stack">
            <h2>Tidy-up</h2>
            <p className="muted small">Once a month, <Link to="/suggestions">Suggestions</Link> lists people to archive
              (no contact for a while) and people to add (you talk, but they aren’t contacts).</p>
            <Choices name="tidy_archive_months" label="Suggest archiving after no contact for" value={v.tidy_archive_months}
              options={info.choices.tidy_archive_months} onPick={pick} busy={act.busy} />
            <Choices name="tidy_protected_months" label="…or, with a birthday, anniversary or protected tag"
              value={v.tidy_protected_months} options={info.choices.tidy_protected_months} onPick={pick} busy={act.busy} />
            <Choices name="tidy_add_min" label="Suggest adding after (in 3 months, both ways)" value={v.tidy_add_min}
              options={info.choices.tidy_add_min} onPick={pick} busy={act.busy} />
            <p className="muted small">Protect a tag (e.g. family) on its page under Tags. Those people never wait less than
              everyone else: a shorter time there counts as the first one.</p>
            <Choices name="erase_skipped_days" label="Erase skipped messages after their day by" value={v.erase_skipped_days}
              options={info.choices.erase_skipped_days} onPick={pick} busy={act.busy} />
            <p className="muted small">The daily run does it. Skipped messages still to come are always kept: they remember
              you skipped them, so they aren’t drafted again.</p>
          </section>
        )}
        {section === 'clean-up' && <CleanupSection />}
        {section === 'start-over' && <StartOverSection resetSettings={resetAll} busy={act.busy} />}
        </div>
      </div>
    </main>
  )
}
