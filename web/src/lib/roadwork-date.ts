export function formatRoadworkDate(value: string): string {
  if (!value) return '–'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    console.error('Invalid roadwork date:', value)
    return '–'
  }
  return new Intl.DateTimeFormat('de-DE', {
    timeZone: 'Europe/Berlin',
    day: '2-digit',
    month: '2-digit',
    year: '2-digit',
  }).format(date)
}
