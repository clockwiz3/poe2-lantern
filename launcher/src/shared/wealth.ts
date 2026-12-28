import type { GoldCheck, TabCheck, WealthState } from './types'

const KEEP = 300
const VISIT_MS = 2 * 60_000

function keep<T extends { time: number }>(checks: T[], next: T, start: number | null, same: (a: T, b: T) => boolean): T[] {
  if (start === null) return [...checks, next].slice(-KEEP)
  const all = checks.filter((c) => c.time >= start)
  const last = all.at(-1)
  if (last && same(last, next)) return all
  return all.length < KEEP ? [...all, next] : [all[0], ...all.slice(2), next]
}

const counts = (from: TabCheck, to: TabCheck) => {
  const skip = new Set([...from.unread, ...to.unread])
  return [...new Set([...Object.keys(from.items), ...Object.keys(to.items)])]
    .filter((name) => !skip.has(name))
    .map((name) => ({ name, count: (to.items[name] ?? 0) - (from.items[name] ?? 0) }))
    .filter((i) => i.count)
}

const sameTab = (a: TabCheck, b: TabCheck) => a.unread.length === b.unread.length && !counts(a, b).length

export function addGold(s: WealthState, check: GoldCheck, start: number | null): WealthState {
  return { ...s, gold: keep(s.gold, check, start, (a, b) => a.amount === b.amount) }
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
  return { ...s, currency: keep(filled, next, start, sameTab) }
}

export interface Change {
  time: number
  now: number
  change: number | null
}

export interface ItemChange {
  name: string
  count: number
  div: number
}

export interface Entry {
  time: number
  gold: number
  div: number
  items: ItemChange[]
}

type Price = (name: string) => number

export function goldChange(checks: GoldCheck[], start: number): Change | null {
  const all = checks.filter((c) => c.time >= start)
  const last = all.at(-1)
  if (!last) return null
  return { time: last.time, now: last.amount, change: all.length > 1 ? last.amount - all[0].amount : null }
}

export function tabChange(checks: TabCheck[], start: number, price: Price): Change | null {
  const all = checks.filter((c) => c.time >= start)
  const last = all.at(-1)
  if (!last) return null
  const now = Object.entries(last.items).reduce((sum, [name, count]) => sum + count * price(name), 0)
  const change = all.length > 1 ? counts(all[0], last).reduce((sum, i) => sum + i.count * price(i.name), 0) : null
  return { time: last.time, now, change }
}

export function itemChange(checks: TabCheck[], start: number, name: string): Change | null {
  const all = checks.filter((c) => c.time >= start)
  const last = all.at(-1)
  if (!last || last.unread.includes(name)) return null
  const now = last.items[name] ?? 0
  const known = all.length > 1 && !all[0].unread.includes(name)
  return { time: last.time, now, change: known ? now - (all[0].items[name] ?? 0) : null }
}

interface Step {
  time: number
  gold: number
  items: { name: string; count: number }[]
}

function merge(a: Step, b: Step): Step {
  const total = new Map(a.items.map((i) => [i.name, i.count]))
  for (const i of b.items) total.set(i.name, (total.get(i.name) ?? 0) + i.count)
  const items = [...total].map(([name, count]) => ({ name, count })).filter((i) => i.count)
  return { time: b.time, gold: a.gold + b.gold, items }
}

const changed = (s: Step) => s.gold !== 0 || s.items.length > 0
const onlyGold = (a: Step, b: Step) => !a.items.length && !b.items.length && a.gold > 0 === b.gold > 0

export function history(s: WealthState, start: number, price: Price): Entry[] {
  const gold = s.gold.filter((c) => c.time >= start)
  const tabs = s.currency.filter((c) => c.time >= start)
  const steps: Step[] = [
    ...gold.slice(1).map((c, i) => ({ time: c.time, gold: c.amount - gold[i].amount, items: [] })),
    ...tabs.slice(1).map((c, i) => ({ time: c.time, gold: 0, items: counts(tabs[i], c) })),
  ]
  const visits: Step[] = []
  for (const step of steps.filter(changed).sort((a, b) => a.time - b.time)) {
    const last = visits.at(-1)
    if (last && step.time - last.time <= VISIT_MS) visits[visits.length - 1] = merge(last, step)
    else visits.push(step)
  }
  const rows: Step[] = []
  for (const visit of visits.filter(changed)) {
    const last = rows.at(-1)
    if (last && onlyGold(last, visit)) rows[rows.length - 1] = merge(last, visit)
    else rows.push(visit)
  }
  return rows.reverse().map((row) => {
    const items = row.items.map((i) => ({ ...i, div: i.count * price(i.name) })).sort((a, b) => Math.abs(b.div) - Math.abs(a.div))
    return { time: row.time, gold: row.gold, div: items.reduce((sum, i) => sum + i.div, 0), items }
  })
}
