import { useRef, useState } from 'react'
import { ApiError, del, putFile } from '../api.ts'
import { ATTACHMENT_TYPES, WORDS, attachmentProblem, capitalWord, kindOf } from '../attachments.ts'
import type { AttachmentKind, OutboxItem } from '../types.ts'
import MediaPlayer from './MediaPlayer.tsx'

/** The attachment itself: a photo thumbnail, a video or audio player, or a link to the PDF. */
function Preview({ id, kind, name, version }: { id: number; kind: AttachmentKind; name: string | null; version: number }) {
  const url = `/outbox/${id}/attachment`
  const src = `${url}?v=${version}`   // a new preview after a change (no-store, but the URL is the same)
  if (kind === 'photo') {
    return (
      <a href={url} target="_blank" rel="noreferrer" title="Open the photo">
        <img className="attachment-thumb" src={src} alt="The photo sent before the text" />
      </a>
    )
  }
  if (kind === 'video' || kind === 'audio') {
    return <MediaPlayer key={src} src={src} kind={kind} label={`${name ?? `The ${WORDS[kind]}`}, sent before the text`} />
  }
  return <a className="attachment-file" href={src} target="_blank" rel="noreferrer">📄 {name ?? 'Open the PDF'}</a>
}

/** A message's attachment: a preview, and add / change / remove while it can still change
 *  (unsent, a person on iMessage or SMS, the attachment not gone yet). */
export default function AttachmentBox({ item, onChanged }: {
  item: OutboxItem
  onChanged: (message?: string) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  const unsent = item.status === 'draft' || item.status === 'approved' || item.status === 'failed'
  const canChange = unsent && item.kind === 'person' && !item.whatsapp && item.send_via !== 'whatsapp'
    && !item.attachment_sent
  const kind = item.attachment ?? null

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
    const problem = attachmentProblem(file)
    if (problem) { setError(problem); return }
    const word = capitalWord(kindOf(file) ?? 'photo')
    void act(() => putFile(`/outbox/${item.id}/attachment`, file),
      item.status === 'approved' ? `${word} added: approve it again to send.` : `${word} added.`)
  }

  if (!kind && !canChange) return null
  return (
    <div className="attachment-box">
      {kind && <Preview id={item.id} kind={kind} name={item.attachment_name ?? null} version={version} />}
      <div className="small">
        {kind && (
          <span className="muted">
            {item.attachment_name && kind !== 'pdf' && <span className="attachment-name">{item.attachment_name}</span>}
            {item.attachment_sent ? `${capitalWord(kind)} sent; the text is still to go. ` : 'Goes before the text. '}
          </span>
        )}
        {canChange && (
          <>
            <input ref={input} type="file" accept={ATTACHMENT_TYPES} hidden aria-label="Choose a file to attach"
              onChange={(e) => picked(e.target.files?.[0])} />
            <button disabled={busy} onClick={() => input.current?.click()}
              title="A photo, video, audio file or PDF">
              {kind ? `Change ${WORDS[kind]}` : 'Attach a file'}
            </button>
            {kind && (
              <button className="danger-quiet" disabled={busy || !item.body.trim()}
                title={item.body.trim() ? undefined : 'It\'s all this message has: write some text first, or skip it'}
                onClick={() => act(() => del(`/outbox/${item.id}/attachment`), `${capitalWord(kind)} removed.`)}>
                Remove {WORDS[kind]}
              </button>
            )}
          </>
        )}
      </div>
      {error && <p className="error small">{error}</p>}
    </div>
  )
}
