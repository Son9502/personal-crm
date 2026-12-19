/** A word-by-word diff, for showing what Improve → Fix typos changed. Spaces stay with the
 *  word before them; a word that's the same keeps the new text's spacing, so the parts that
 *  aren't deleted give back the new text exactly. */
export type DiffPart = { op: 'same' | 'add' | 'del'; text: string }

const words = (s: string) => s.match(/\S+\s*|\s+/g) ?? []

export function wordDiff(before: string, after: string): DiffPart[] {
  const a = words(before)
  const b = words(after)
  const key = (w: string) => w.trimEnd()
  // Longest common subsequence of words (spaces ignored), filled from the end.
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0))
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i][j] = key(a[i]) === key(b[j]) ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1])
    }
  }
  const out: DiffPart[] = []
  const push = (op: DiffPart['op'], text: string) => {
    const last = out[out.length - 1]
    if (last && last.op === op) last.text += text
    else out.push({ op, text })
  }
  let i = 0
  let j = 0
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && key(a[i]) === key(b[j])) { push('same', b[j]); i++; j++ }
    else if (j < b.length && (i >= a.length || lcs[i][j + 1] >= lcs[i + 1][j])) { push('add', b[j]); j++ }
    else { push('del', a[i]); i++ }
  }
  return out
}
