import { useRef, useState } from 'react'
import { ApiError, del, putFile } from '../api.ts'
import { PHOTO_TYPES, photoProblem } from '../photos.ts'
import type { OutboxItem } from '../types.ts'

/** A message's photo: a preview, and add / change / remove while it can still change
 *  (unsent, a person on iMessage or SMS, the photo not gone yet). */
export default function PhotoBox({ item, onChanged }: {
  item: OutboxItem
  onChanged: (message?: string) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)    // a new preview after a change (no-store, but the URL is the same)
  const unsent = item.status === 'draft' || item.status === 'approved' || item.status === 'failed'
  const canChange = unsent && item.kind === 'person' && !item.whatsapp && item.send_via !== 'whatsapp'
    && !item.photo_sent

  async function act(action: () => Promise<unknown>, message: string) {
    setBusy(true)
    setError(null)
    try {
      await action()
      setVersion((v) => v + 1)
      onChanged(message)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  function picked(file: File | undefined) {
    if (input.current) input.current.value = ''
    if (!file) return
    const problem = photoProblem(file)
    if (problem) { setError(problem); return }
    void act(() => putFile(`/outbox/${item.id}/photo`, file),
      item.status === 'approved' ? 'Photo added: approve it again to send.' : 'Photo added.')
  }

  if (!item.photo && !canChange) return null
  return (
    <div className="photo-box">
      {item.photo && (
        <a href={`/outbox/${item.id}/photo`} target="_blank" rel="noreferrer" title="Open the photo">
          <img className="photo-thumb" src={`/outbox/${item.id}/photo?v=${version}`} alt="The photo sent before the text" />
        </a>
      )}
      <div className="small">
        {item.photo && <span className="muted">{item.photo_sent ? 'Photo sent; the text is still to go. ' : 'Goes before the text. '}</span>}
        {canChange && (
          <>
            <input ref={input} type="file" accept={PHOTO_TYPES} hidden aria-label="Choose a photo"
              onChange={(e) => picked(e.target.files?.[0])} />
            <button disabled={busy} onClick={() => input.current?.click()}>
              {item.photo ? 'Change photo' : 'Add photo'}
            </button>
            {item.photo && (
              <button className="danger-quiet" disabled={busy}
                onClick={() => act(() => del(`/outbox/${item.id}/photo`), 'Photo removed.')}>Remove photo</button>
            )}
          </>
        )}
      </div>
      {error && <p className="error small">{error}</p>}
    </div>
  )
}
