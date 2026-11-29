import { useState } from 'react'
import { ApiError } from './api.ts'

/** Run an async action with a busy flag and a readable error message. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run<T>(action: () => Promise<T>): Promise<T | undefined> {
    setBusy(true)
    setError(null)
    try {
      return await action()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong')
      return undefined
    } finally {
      setBusy(false)
    }
  }

  return { run, busy, error, setError }
}
