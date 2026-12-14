import { useState } from 'react'
import { post } from '../api.ts'
import { forgetPhotoIds } from '../photoIds.ts'
import { useAction } from '../useAction.ts'

interface Result {
  cards: number; added: number; updated: number; same: number; kept: number; unmatched: number; failed: number
  names: string[]; dry_run: boolean
}

/** Bring in pictures from the Contacts app for the people you have (by number or email). */
export default function PhotosFromContacts() {
  const [result, setResult] = useState<Result | null>(null)
  const act = useAction()

  async function go(dryRun: boolean) {
    const r = await act.run(() => post<Result>(`/contacts/photos/from-contacts${dryRun ? '?dry_run=true' : ''}`, {}))
    if (r) { setResult(r); if (!r.dry_run) forgetPhotoIds() }
  }

  const changes = result ? result.added + result.updated : 0
  return (
    <section className="card stack section-gap">
      <h2>Photos from the Contacts app</h2>
      <p className="muted small">Each card’s picture goes to the person here with one of its numbers or emails. People
        without a photo get one, and photos that came from Contacts before are refreshed; a photo you chose yourself is
        never replaced. Kept small and encrypted with the rest of Carmen. Contacts is asked card by card, so it takes
        about 15 seconds per 300 cards.</p>
      <div className="actions">
        <button disabled={act.busy} onClick={() => go(true)}>{act.busy ? 'Asking Contacts…' : 'Check first'}</button>
        <button className="primary" disabled={act.busy} onClick={() => go(false)}>Bring in photos</button>
      </div>
      {act.error && <p className="error">{act.error}</p>}
      {result && (
        <div role="status" className="stack">
          <p className={result.dry_run ? '' : 'ok'}>
            {result.cards} card(s) with a picture. {result.dry_run ? 'Would add' : 'Added'} {result.added}
            {result.updated > 0 && <>, {result.dry_run ? 'would update' : 'updated'} {result.updated}</>}
            {result.same > 0 && <>, {result.same} unchanged</>}
            {result.kept > 0 && <>, {result.kept} kept (you chose theirs)</>}
            {result.unmatched > 0 && <>, {result.unmatched} not anyone here</>}
            {result.failed > 0 && <>, {result.failed} couldn’t be read</>}.
          </p>
          {changes > 0 && (
            <details className="small">
              <summary>{result.dry_run ? 'Who would get one' : 'Who got one'} ({changes})</summary>
              <p>{result.names.join(', ')}</p>
            </details>
          )}
          {result.dry_run && changes > 0 && <p className="muted small">Nothing changed yet: press
            {' '}<strong>Bring in photos</strong>.</p>}
        </div>
      )}
    </section>
  )
}
