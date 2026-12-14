import { useEffect, useRef, useState, type DragEvent, type ReactNode } from 'react'
import { del, putFile } from '../api.ts'
import { forgetPhotoIds } from '../photoIds.ts'
import { useAction } from '../useAction.ts'
import Avatar from './Avatar.tsx'
import PhotoCropper from './PhotoCropper.tsx'

/** The top of their page: their photo (Add / Change / Adjust / Remove) beside what's
 *  passed in (name and details). Drop a picture anywhere on it to use it. Every new picture
 *  goes through the cropper first, to choose which part shows. */
export default function ContactPhoto({ id, name, kind, photoId, source, onChange, children }: {
  id: number; name: string; kind: 'person' | 'group'; photoId: number | null; source: 'upload' | 'contacts' | null
  onChange: (message: string) => void; children?: ReactNode
}) {
  const input = useRef<HTMLInputElement | null>(null)
  const act = useAction()
  const [crop, setCrop] = useState<{ src: string; file: File | null } | null>(null)
  const [over, setOver] = useState(false)
  const depth = useRef(0)
  const first = name.split(' ')[0]

  // A picked or dropped file is shown from memory; let it go when the cropper closes.
  useEffect(() => () => { if (crop?.file) URL.revokeObjectURL(crop.src) }, [crop])

  function start(file: File | undefined) {
    if (input.current) input.current.value = ''
    if (!file) return
    if (!file.type.startsWith('image/') && !/\.(heic|heif|tiff?)$/i.test(file.name)) {
      act.setError('That isn’t a photo: use a JPEG, PNG, HEIC, GIF or TIFF')
      return
    }
    act.setError(null)
    setCrop({ src: URL.createObjectURL(file), file })
  }

  async function save(file: File, message: string) {
    if (await act.run(() => putFile(`/contacts/${id}/photo`, file))) {
      setCrop(null)
      forgetPhotoIds()
      onChange(message)
    }
  }

  async function remove() {
    if (!window.confirm(`Remove ${first}’s photo?`)) return
    if (await act.run(() => del(`/contacts/${id}/photo`))) { forgetPhotoIds(); onChange(`${first}’s photo is removed.`) }
  }

  const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer.types).includes('Files')
  const drop = {
    onDragEnter: (e: DragEvent) => { if (hasFiles(e)) { e.preventDefault(); depth.current += 1; setOver(true) } },
    onDragOver: (e: DragEvent) => { if (hasFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy' } },
    onDragLeave: (e: DragEvent) => {
      if (!hasFiles(e)) return
      depth.current = Math.max(0, depth.current - 1)
      if (depth.current === 0) setOver(false)
    },
    onDrop: (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      depth.current = 0
      setOver(false)
      start(Array.from(e.dataTransfer.files).find((f) => f.type.startsWith('image/') || /\.(heic|heif|tiff?)$/i.test(f.name))
        ?? e.dataTransfer.files[0])
    },
  }

  return (
    <div className={`contact-head${over ? ' photo-drop-on' : ''}`} {...drop}>
      <div className="contact-photo">
        <button type="button" className="avatar-button" title={photoId ? 'Change the photo (or drop one here)' : 'Add a photo (or drop one here)'}
          disabled={act.busy} onClick={() => input.current?.click()}>
          <Avatar id={id} name={name} photoId={photoId} kind={kind} size={76} />
        </button>
        <input ref={input} type="file" accept="image/*,.heic,.heif" hidden onChange={(e) => start(e.target.files?.[0])} />
        <div className="small contact-photo-actions">
          <button type="button" className="link" disabled={act.busy} onClick={() => input.current?.click()}>
            {photoId ? 'Change' : 'Add photo'}</button>
          {photoId && <button type="button" className="link" disabled={act.busy}
            onClick={() => setCrop({ src: `/contacts/${id}/photo?v=${photoId}`, file: null })}>Adjust</button>}
          {photoId && <button type="button" className="link" disabled={act.busy} onClick={remove}>Remove</button>}
        </div>
        {source === 'contacts' && <span className="muted small">from Contacts</span>}
        {act.error && !crop && <span className="error small">{act.error}</span>}
      </div>
      {children}
      {over && <div className="photo-drop-hint" aria-hidden="true">Drop to use as {first}’s photo</div>}
      {crop && (
        <PhotoCropper src={crop.src} name={first} busy={act.busy} error={act.error}
          onCancel={() => { setCrop(null); act.setError(null) }}
          onUse={(blob) => void save(new File([blob], 'photo.jpg', { type: 'image/jpeg' }), `${first}’s photo is set.`)}
          onUseAsIs={crop.file ? () => void save(crop.file as File, `${first}’s photo is set.`) : undefined} />
      )}
    </div>
  )
}
