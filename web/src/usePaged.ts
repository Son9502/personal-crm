import { useState } from 'react'
import { defaultPageSize } from './prefs.ts'

/** Page sizes to choose from; 0 means All (everything on one page). */
export const PAGE_SIZES = [10, 25, 50, 100, 0] as const

/** This list's own choice if you picked one, else the default from Settings (25 to start). */
function savedSize(key: string): number {
  try {
    const saved = localStorage.getItem(`pageSize:${key}`)
    const n = Number(saved)
    return saved !== null && (PAGE_SIZES as readonly number[]).includes(n) ? n : defaultPageSize()
  } catch {
    return defaultPageSize()
  }
}

export interface Paged<T> {
  rows: T[]
  page: number
  pages: number
  /** 0 = All. */
  size: number
  total: number
  first: number
  last: number
  setPage: (page: number) => void
  setSize: (size: number) => void
}

/** One page of `items`. The page size is remembered per list (`key`); the page goes back
 *  to 1 whenever `resetOn` changes (a new filter or sort), without an effect. */
export function usePaged<T>(items: T[], key: string, resetOn: unknown = null): Paged<T> {
  const [size, setSizeState] = useState(() => savedSize(key))
  const [at, setAt] = useState<{ reset: unknown; page: number }>({ reset: resetOn, page: 1 })
  const per = size || Math.max(1, items.length)
  const pages = Math.max(1, Math.ceil(items.length / per))
  const page = Math.min(Object.is(at.reset, resetOn) ? at.page : 1, pages)
  const start = (page - 1) * per
  return {
    rows: items.slice(start, start + per),
    page, pages, size, total: items.length,
    first: items.length ? start + 1 : 0,
    last: Math.min(start + per, items.length),
    setPage: (p) => setAt({ reset: resetOn, page: Math.min(Math.max(1, p), pages) }),
    setSize: (n) => {
      setSizeState(n)
      setAt({ reset: resetOn, page: 1 })
      try { localStorage.setItem(`pageSize:${key}`, String(n)) } catch { /* storage off */ }
    },
  }
}
