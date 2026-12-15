/** The top of a chart's y-axis: the smallest round number at or above the highest value,
 *  with room for the half-way gridline to be a whole number (charts draw lines at 0, half
 *  and the top). 7 -> 8, 21 -> 30, 31 -> 40, 41 -> 50, 160 -> 200; never under 4. */
export function niceMax(v: number): number {
  if (!(v > 4)) return 4
  const step = 10 ** Math.floor(Math.log10(v))
  for (const m of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) {
    const top = m * step
    if (top >= v && Number.isInteger(top / 2)) return top
  }
  return 10 * step
}
