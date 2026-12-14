/** A contact's photo, or their initials in a colour of their own when they have none. */
export default function Avatar({ id, name, photoId, kind = 'person', size = 40 }: {
  id: number; name: string; photoId: number | null | undefined; kind?: 'person' | 'group'; size?: number
}) {
  const style = { width: size, height: size, fontSize: Math.round(size * 0.4) }
  if (photoId) {
    return <img className="avatar" style={style} src={`/contacts/${id}/photo?v=${photoId}`} alt="" loading="lazy" />
  }
  const words = name.replace(/[^\p{L}\p{N}\s]/gu, ' ').split(/\s+/).filter(Boolean)
  const initials = kind === 'group' ? '#' : (words.length > 1 ? words[0][0] + words[words.length - 1][0] : (words[0] ?? '?').slice(0, 2))
  return (
    <span className="avatar avatar-initials" aria-hidden="true"
      style={{ ...style, ['--avatar-hue' as string]: String((id * 47) % 360) }}>
      {initials.toUpperCase()}
    </span>
  )
}
