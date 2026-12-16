import { useId } from 'react'
import { PAGE_SIZES, type Paged } from '../usePaged.ts'

/** "1–25 of 140", first / previous / next / last (first and last from 3 pages up), and how
 *  many per page (10, 25, 50, 100 or All). Hidden for lists of 10 or fewer. */
export default function Pager<T>({ paged, noun = 'results' }: { paged: Paged<T>; noun?: string }) {
  const id = useId()
  if (paged.total <= PAGE_SIZES[0]) return null
  return (
    <nav className="pager small" aria-label={`Pages of ${noun}`}>
      <span className="muted">{paged.first}–{paged.last} of {paged.total} {noun}</span>
      {paged.pages > 1 && (
        <span className="actions">
          {paged.pages > 2 && <button type="button" disabled={paged.page <= 1} onClick={() => paged.setPage(1)}
            aria-label="First page">« First</button>}
          <button type="button" disabled={paged.page <= 1} onClick={() => paged.setPage(paged.page - 1)}
            aria-label="Previous page">‹ Prev</button>
          <span className="muted">Page {paged.page} of {paged.pages}</span>
          <button type="button" disabled={paged.page >= paged.pages} onClick={() => paged.setPage(paged.page + 1)}
            aria-label="Next page">Next ›</button>
          {paged.pages > 2 && <button type="button" disabled={paged.page >= paged.pages}
            onClick={() => paged.setPage(paged.pages)} aria-label="Last page">Last »</button>}
        </span>
      )}
      <span className="pager-size">
        <label htmlFor={id} className="muted">Show</label>
        <select id={id} value={paged.size} onChange={(e) => paged.setSize(Number(e.target.value))}>
          {PAGE_SIZES.map((n) => <option key={n} value={n}>{n || 'All'}</option>)}
        </select>
        {paged.size > 0 && <span className="muted">per page</span>}
      </span>
    </nav>
  )
}
