// Photos on messages: what the server accepts, checked before uploading too.

export const PHOTO_TYPES = 'image/jpeg,image/png,image/gif,image/heic,image/heif'
export const PHOTO_MAX = 20 * 1024 * 1024

/** What's wrong with a photo before it's uploaded, or null. The server checks again. */
export function photoProblem(file: File): string | null {
  if (file.size > PHOTO_MAX) return `${file.name} is ${Math.round(file.size / 1e6)} MB: the most is 20 MB`
  if (file.type && !PHOTO_TYPES.split(',').includes(file.type)) return 'Use a JPEG, PNG, GIF or HEIC photo'
  return null
}
