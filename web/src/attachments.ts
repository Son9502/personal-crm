// Attachments on messages (a photo, video, audio file or PDF): what the server accepts,
// checked before uploading too. The server knows a file by its bytes and checks again.
import type { AttachmentKind } from './types.ts'

const MB = 1024 * 1024

const KIND_OF: Record<string, AttachmentKind> = {
  'image/jpeg': 'photo', 'image/png': 'photo', 'image/gif': 'photo', 'image/heic': 'photo', 'image/heif': 'photo',
  'video/mp4': 'video', 'video/quicktime': 'video', 'video/x-m4v': 'video',
  'audio/mp4': 'audio', 'audio/x-m4a': 'audio', 'audio/m4a': 'audio', 'audio/mpeg': 'audio', 'audio/mp3': 'audio',
  'audio/wav': 'audio', 'audio/x-wav': 'audio', 'audio/wave': 'audio', 'audio/aac': 'audio', 'audio/x-caf': 'audio',
  'audio/amr': 'audio',
  'application/pdf': 'pdf',
}

/** For a file input's accept: the types, plus extensions for browsers that don't know them. */
export const ATTACHMENT_TYPES = [...Object.keys(KIND_OF), '.heic', '.m4a', '.caf', '.amr'].join(',')

export const MAX_BYTES: Record<AttachmentKind, number> = { photo: 20 * MB, video: 100 * MB, audio: 25 * MB, pdf: 25 * MB }

export const WORDS: Record<AttachmentKind, string> = { photo: 'photo', video: 'video', audio: 'audio file', pdf: 'PDF' }

const BY_EXTENSION: Record<string, AttachmentKind> = {
  jpg: 'photo', jpeg: 'photo', png: 'photo', gif: 'photo', heic: 'photo', heif: 'photo',
  mp4: 'video', mov: 'video', m4v: 'video',
  m4a: 'audio', mp3: 'audio', wav: 'audio', aac: 'audio', caf: 'audio', amr: 'audio',
  pdf: 'pdf',
}

/** What kind a picked file looks like, or null if it isn't one Carmen can send. */
export function kindOf(file: File): AttachmentKind | null {
  if (file.type && KIND_OF[file.type]) return KIND_OF[file.type]
  return BY_EXTENSION[file.name.split('.').pop()?.toLowerCase() ?? ''] ?? null
}

/** What's wrong with a file before it's uploaded, or null. The server checks again. */
export function attachmentProblem(file: File): string | null {
  const kind = kindOf(file)
  if (!kind) return 'Use a photo (JPEG, PNG, GIF, HEIC), video (MP4, MOV), audio (M4A, MP3, WAV, AAC) or PDF'
  if (file.size > MAX_BYTES[kind]) {
    return `${file.name} is ${Math.round(file.size / 1e6)} MB: the most for a ${WORDS[kind]} is ${MAX_BYTES[kind] / MB} MB`
  }
  return null
}

/** "photo" → "Photo", "PDF" stays. */
export function capitalWord(kind: AttachmentKind): string {
  const w = WORDS[kind]
  return w.charAt(0).toUpperCase() + w.slice(1)
}
