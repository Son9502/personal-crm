import { createContext } from 'react'
import type { Prefs, PrefsInfo } from './prefs.ts'

/** The settings and a way to change them (the Settings page). Changing them redraws the
 *  app, so every date and list picks up the new format. */
export const PrefsContext = createContext<{
  info: PrefsInfo | null
  save: (changes: Partial<Prefs>) => Promise<void>
  reset: () => Promise<void>
}>({ info: null, save: async () => {}, reset: async () => {} })
