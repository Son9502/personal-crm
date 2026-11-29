import { createContext, useContext } from 'react'
import type { SendStatus } from './types.ts'

export const StatusContext = createContext<SendStatus>({ paused: false, dry_run: false })
export const useSendStatus = () => useContext(StatusContext)
