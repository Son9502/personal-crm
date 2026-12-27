export interface Looked { tool: string; args: Record<string, unknown> }
export interface AskReply { answer: string; looked_up: Looked[]; people: { id: number; name: string }[]; model: string }
export interface Turn extends AskReply { question: string }

export const EXAMPLES = [
  'Who should I reach out to?',
  'What’s coming up this week?',
  'Who haven’t I talked to in two months?',
  'What should I get Maya for her birthday?',
]

const TOOL_WORDS: Record<string, string> = {
  find_people: 'found', about_person: 'looked up', who_to_reach_out_to: 'who’s due',
  coming_up: 'what’s coming up', people_in_tag: 'the tag', not_in_touch: 'who you’ve lost touch with',
  list_tags: 'your tags',
}

/** "who's due, what's coming up (7 days), looked up Maya": what it checked, in plain words. */
export function lookedUp(items: Looked[]): string {
  return items.map(({ tool, args }) => {
    const word = TOOL_WORDS[tool] ?? tool
    const detail = args.name ?? args.tag ?? (args.days !== undefined ? `${String(args.days)} days` : args.id)
    return detail === undefined || detail === '' ? word : `${word} (${String(detail)})`
  }).join(', ')
}

