import { useEffect, useState } from 'react'
import { get } from './api.ts'

/** Every contact tag's name (GET /tags), for the picker; [] until loaded or on an error. */
export function useTagNames(): string[] {
  const [names, setNames] = useState<string[]>([])
  useEffect(() => {
    get<{ name: string }[]>('/tags').then((rows) => setNames(rows.map((r) => r.name))).catch(() => {})
  }, [])
  return names
}

/** Every event label's name (GET /events/labels), most used first. */
export function useLabelNames(): string[] {
  const [names, setNames] = useState<string[]>([])
  useEffect(() => {
    get<{ name: string }[]>('/events/labels').then((rows) => setNames(rows.map((r) => r.name))).catch(() => {})
  }, [])
  return names
}
