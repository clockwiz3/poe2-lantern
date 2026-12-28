import type { GoldCheck, TabCheck, WealthState } from './types'

const KEEP = 200

function keep<T extends { time: number }>(checks: T[], next: T, start: number | null): T[] {
  if (start === null) return [...checks, next].slice(-KEEP)
  const first = checks.find((c) => c.time >= start)
  return first ? [first, next] : [next]
}

export function addGold(s: WealthState, check: GoldCheck, start: number | null): WealthState {
  return { ...s, gold: keep(s.gold, check, start) }
}

export function addTab(s: WealthState, check: TabCheck, start: number | null): WealthState {
  const before = s.currency.filter((c) => start === null || c.time >= start)
  const latest = before.at(-1)
  const next = { ...check, items: { ...check.items } }
  next.unread = check.unread.filter((name) => {
    if (!latest || latest.unread.includes(name)) return true
    if (latest.items[name]) next.items[name] = latest.items[name]
    return false
  })
  const filled = before.map((c) => {
    const items = { ...c.items }
    const unread = c.unread.filter((name) => {
      if (next.unread.includes(name)) return true
      if (next.items[name]) items[name] = next.items[name]
      return false
    })
    return { ...c, items, unread }
  })
  return { ...s, currency: keep(filled, next, start) }
}

export interface GoldChange {
  time: number
  now: number
  change: number | null
}

export interface TabChange extends GoldChange {
  items: { name: string; count: number; div: number }[]
}

export function goldChange(checks: GoldCheck[], start: number): GoldChange | null {
  const all = checks.filter((c) => c.time >= start)
  const last = all.at(-1)
  if (!last) return null
  return { time: last.time, now: last.amount, change: all.length > 1 ? last.amount - all[0].amount : null }
}

export function tabChange(checks: TabCheck[], start: number, price: (name: string) => number): TabChange | null {
  const all = checks.filter((c) => c.time >= start)
  const last = all.at(-1)
  if (!last) return null
  const first = all[0]
  const now = Object.entries(last.items).reduce((sum, [name, count]) => sum + count * price(name), 0)
  if (all.length < 2) return { time: last.time, now, change: null, items: [] }
  const skip = new Set([...first.unread, ...last.unread])
  const items = [...new Set([...Object.keys(first.items), ...Object.keys(last.items)])]
    .filter((name) => !skip.has(name))
    .map((name) => ({ name, count: (last.items[name] ?? 0) - (first.items[name] ?? 0) }))
    .filter((i) => i.count)
    .map((i) => ({ ...i, div: i.count * price(i.name) }))
    .sort((a, b) => Math.abs(b.div) - Math.abs(a.div))
  return { time: last.time, now, change: items.reduce((sum, i) => sum + i.div, 0), items }
}
