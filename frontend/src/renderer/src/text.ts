export function count(number: number, thing: string): string {
  return `${number} ${thing}${number === 1 ? '' : 's'}`
}

export function fileSize(bytes: number): string {
  if (bytes >= 1_000_000_000) return `${(bytes / 1_000_000_000).toFixed(1)} GB`
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`
  if (bytes === 0) return '0 KB'
  return `${Math.max(1, Math.round(bytes / 1000))} KB`
}

/** "today", "yesterday", "on 15 August" or "on 15 August 2025". */
export function day(date: string): string {
  const then = new Date(date)
  const now = new Date()
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((midnight(now) - midnight(then)) / 86_400_000)
  if (days === 0) return 'today'
  if (days === 1) return 'yesterday'
  return `on ${then.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: then.getFullYear() === now.getFullYear() ? undefined : 'numeric'
  })}`
}

export function withoutType(fileName: string): string {
  return fileName.replace(/\.[^.]+$/, '')
}

export function duration(seconds: number): string {
  if (seconds < 60) return count(Math.max(1, seconds), 'second')
  if (seconds < 3600) return count(Math.round(seconds / 60), 'minute')
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.round((seconds % 3600) / 60)
  return minutes ? `${count(hours, 'hour')} ${count(minutes, 'minute')}` : count(hours, 'hour')
}

/** "31, 32 and 88", or "31, 32, 40, 41, 50, 51 and 12 more". */
export function shortList(numbers: number[], most = 6): string {
  const shown = numbers.slice(0, most).map(String)
  if (numbers.length > most) shown.push(`${numbers.length - most} more`)
  return new Intl.ListFormat('en-GB').format(shown)
}
