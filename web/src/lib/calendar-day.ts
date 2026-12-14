const DAY_MS = 24 * 60 * 60 * 1000

export function offsetCalendarDate(daysAgo: number, now = new Date()): string {
  const date = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()))
  date.setUTCDate(date.getUTCDate() - daysAgo)
  return date.toISOString().slice(0, 10)
}

export function calendarDaysAgo(date: string, now = new Date()): number {
  return (Date.parse(`${offsetCalendarDate(0, now)}T00:00:00Z`) - Date.parse(`${date}T00:00:00Z`)) / DAY_MS
}
