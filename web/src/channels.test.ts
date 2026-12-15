import { expect, test } from 'vitest'
import { serviceText } from './channels.ts'

const person = {
  kind: 'person' as const, handle: '+12065550101', service: null, detected_service: null,
  send_via: 'messages' as const, service_counts: null,
}

test.each([
  ['picked from history, with why', { detected_service: 'imessage', service_counts: { imessage: 120, sms: 10 } },
    'auto: iMessage (120 of 130 messages this year)'],
  ['SMS from history', { detected_service: 'sms', service_counts: { imessage: 2, sms: 31 } },
    'auto: SMS (31 of 33 messages this year)'],
  ['RCS goes as SMS', { detected_service: 'rcs', service_counts: { imessage: 0, sms: 1 } },
    'auto: SMS (1 of 1 message this year)'],
  ['never messaged, or not counted yet: no counts claimed', {}, 'auto: iMessage'],
  ['history, but not this year', { detected_service: 'sms', service_counts: { imessage: 0, sms: 0 } },
    'auto: SMS (no messages with them this year)'],
  ['an email can only take iMessage', { handle: 'noor@example.com', detected_service: 'sms',
    service_counts: { imessage: 0, sms: 4 } }, 'auto: iMessage (0 of 4 messages this year)'],
  ['set by you wins', { service: 'sms', detected_service: 'imessage' }, 'SMS (set by you)'],
  ['WhatsApp', { send_via: 'whatsapp', service: 'sms' }, 'WhatsApp (one tap)'],
] as const)('%s', (_, fields, expected) => {
  expect(serviceText({ ...person, ...fields } as Parameters<typeof serviceText>[0])).toBe(expected)
})

test('a group chat has none (its id says how it goes)', () => {
  expect(serviceText({ ...person, kind: 'group' })).toBeNull()
})
