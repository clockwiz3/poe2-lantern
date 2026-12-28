import type { Messages } from './i18n'
import type { Combination, LogEntry, RollItem } from './types'

export type LogKind = keyof Messages['log']['kind']
export type LogModule = 'app' | 'ritual' | 'expedition'

export interface LogLine {
  id: number
  time: number
  module: LogModule
  kind: LogKind
  text: string
  note: string
  ms: number | null
  items: RollItem[]
  repeat: number
}

const asItem = (c: Combination): RollItem => ({
  name: c.name ?? c.runes.map((r) => r ?? '?').join(' + '),
  div: c.div,
  label: c.label,
  highlighted: c.best,
  reason: c.best ? 'best' : c.div === null ? 'unpriced' : 'below',
})

export const byPrice = (a: { div: number | null }, b: { div: number | null }): number => (b.div ?? -1) - (a.div ?? -1)

export function describe(e: LogEntry, t: Messages, repeat = 1): LogLine {
  const l = t.log
  const line = (kind: LogKind, text: string, note = '', more: Partial<LogLine> = {}): LogLine => ({
    id: e.id, time: e.time, module: 'app', kind, text, note, ms: null, items: [], repeat, ...more,
  })
  switch (e.kind) {
    case 'roll': {
      const notes = []
      if (e.unknown) notes.push(l.unknown(e.unknown))
      if (repeat > 1) notes.push(l.repeated(repeat))
      const text = l.items(e.items.length + e.unknown)
      return line('roll', text, notes.join(', '), { module: 'ritual', ms: e.ms, items: e.items })
    }
    case 'combinations': {
      const unknown = e.rows.filter((r) => r.name === null).length
      return line('list', l.combinations(e.rows.length), unknown ? l.unknown(unknown) : '', {
        module: 'expedition', ms: e.ms, items: e.rows.map(asItem).sort(byPrice),
      })
    }
    case 'route':
      return line('list', l.route, l.routeNote(e.remnants, e.charges), { module: 'expedition' })
    case 'closed':
      return line('info', l.closed, '', { module: 'ritual' })
    case 'start':
      return line('start', l.start, l.startNote(e.threshold))
    case 'ready':
      return line('start', l.ready, l.readyNote(e.icons))
    case 'stop':
      return line('stop', l.stop)
    case 'game':
      return e.found ? line('game', l.gameFound, `${e.width}×${e.height}`) : line('game', l.gameLost, l.gameLostNote)
    case 'prices':
      return line('price', e.cached ? l.pricesCached : l.prices, l.pricesNote(e.count, e.exalted.toFixed(0)))
    case 'pricesError':
      return line('fail', l.pricesError, e.message)
    case 'icons':
      return line('icons', l.icons, l.iconsNote(e.total, e.added, e.failed))
    case 'gold':
      return line('info', l.gold(e.amount.toLocaleString('ru-RU')))
    case 'stash':
      return line('info', l.stash, l.stashNote(e.items, e.unread))
    case 'error':
      return line('fail', l.error, e.message)
    case 'text':
      return line('info', e.message)
  }
}

const rollKey = (e: LogEntry) => (e.kind === 'roll' ? JSON.stringify([e.items, e.unknown]) : null)

export function toLines(log: readonly LogEntry[], t: Messages): LogLine[] {
  const groups: { entry: LogEntry; repeat: number }[] = []
  for (const entry of log) {
    if (entry.kind === 'closed') continue
    const last = groups[groups.length - 1]
    const key = rollKey(entry)
    if (key && last && rollKey(last.entry) === key) last.repeat++
    else if (entry.kind === 'combinations' && entry.reason !== 'opened' && last?.entry.kind === 'combinations')
      last.entry = entry
    else if ((entry.kind === 'gold' || entry.kind === 'stash') && last?.entry.kind === entry.kind) last.entry = entry
    else groups.push({ entry, repeat: 1 })
  }
  return groups.map((g) => describe(g.entry, t, g.repeat))
}

export type LogFilter = keyof Messages['log']['filters']

export function filterLines(
  lines: LogLine[], t: Messages, want: { filter: LogFilter; module: LogModule | 'all'; query: string },
): LogLine[] {
  const q = want.query.trim().toLowerCase()
  const out: LogLine[] = []
  for (const line of lines) {
    if (want.module !== 'all' && line.module !== want.module) continue
    let items = line.items
    if (want.filter === 'hit') {
      items = items.filter((i) => i.highlighted)
      if (!items.length) continue
    } else if (want.filter !== 'all' && line.kind !== want.filter) continue
    if (q && !`${line.text} ${line.note} ${t.log.kind[line.kind]}`.toLowerCase().includes(q)) {
      items = items.filter((i) => i.name.toLowerCase().includes(q))
      if (!items.length) continue
    }
    out.push({ ...line, items })
  }
  return out
}

export const clock = (ms: number): string => new Date(ms).toLocaleTimeString('ru-RU')

export function lineToText(line: LogLine, t: Messages): string {
  const head = [clock(line.time), t.log.source[line.module], t.log.kind[line.kind], line.text, line.note]
  if (line.ms !== null) head.push(`${line.ms} ${t.log.ms}`)
  const rows = line.items.map((i) => {
    const why = t.log.reason[i.reason]
    return `${i.highlighted ? '*' : ' '} ${(i.label ?? t.noPrice).padStart(10)}  ${i.name}` + (why ? ` (${why})` : '')
  })
  return [head.filter(Boolean).join('  '), ...rows.map((r) => ' '.repeat(10) + r)].join('\n')
}
