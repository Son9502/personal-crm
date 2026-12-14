import { useEffect, useState } from 'react'
import { get } from './api.ts'

/** Who has a photo (contact id -> photo id), fetched once and shared by every list that
 *  shows a face by a name: drafts, Today. forgetPhotoIds() after a photo changes. */
let cache: Promise<Map<number, number>> | null = null
const listeners = new Set<() => void>()

function load(): Promise<Map<number, number>> {
  cache ??= get<Record<string, number>>('/contacts/photo-ids')
    .then((r) => new Map(Object.entries(r).map(([k, v]) => [Number(k), v])))
    .catch(() => { cache = null; return new Map<number, number>() })
  return cache
}

export function forgetPhotoIds(): void {
  cache = null
  for (const f of listeners) f()
}

export function usePhotoIds(): Map<number, number> {
  const [ids, setIds] = useState<Map<number, number>>(() => new Map())
  useEffect(() => {
    let live = true
    const refresh = () => { void load().then((m) => { if (live) setIds(m) }) }
    refresh()
    listeners.add(refresh)
    return () => { live = false; listeners.delete(refresh) }
  }, [])
  return ids
}
