const escapeText = value => value.replaceAll('\\', '\\\\')
  .replaceAll(',', '\\,').replaceAll(';', '\\;').replace(/\r?\n/g, '\\n')

const utc = value => new Date(value).toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z'

function fold(line) {
  const encode = new TextEncoder()
  const parts = ['']
  let length = 0
  for (const character of line) {
    const bytes = encode.encode(character).length
    if (length + bytes > 75) {
      parts.push(' ')
      length = 1
    }
    parts[parts.length - 1] += character
    length += bytes
  }
  return parts.join('\r\n')
}

export function calendarFile(stops, lead) {
  const stamp = utc(new Date())
  const events = stops.flatMap(stop => {
    const details = [...stop.materials, stop.contact, stop.phone, stop.note].filter(Boolean).join('\n')
    return [
      'BEGIN:VEVENT',
      `UID:${crypto.randomUUID()}@luojia-campus.local`,
      `DTSTAMP:${stamp}`,
      `DTSTART:${utc(stop.arrival)}`,
      `DTEND:${utc(stop.end)}`,
      `SUMMARY:${escapeText(stop.title)}`,
      `LOCATION:${escapeText(`${stop.place} ${stop.address}`)}`,
      `DESCRIPTION:${escapeText(details)}`,
      'BEGIN:VALARM',
      `TRIGGER:-PT${lead}M`,
      'ACTION:DISPLAY',
      `DESCRIPTION:${escapeText(`准备${stop.title}`)}`,
      'END:VALARM',
      'END:VEVENT',
    ]
  })
  return [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Luojia Campus//Errands//ZH',
    'CALSCALE:GREGORIAN',
    ...events,
    'END:VCALENDAR',
    '',
  ].map(fold).join('\r\n')
}
