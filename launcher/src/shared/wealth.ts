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
  gain: boolean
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

interface Side {
  time: number
  items: Map<string, number>
}

interface Visit {
  last: number
  gold: number
  added: Side
  taken: Side
}

function apply(visit: Visit, step: Step): void {
  const { added, taken } = visit
  visit.last = step.time
  visit.gold += step.gold
  for (const { name, count } of step.items) {
    if (count > 0 && taken.items.get(name) === count) {
      taken.items.delete(name)
      continue
    }
    const side = count > 0 ? added : taken
    side.items.set(name, (side.items.get(name) ?? 0) + Math.abs(count))
    side.time = step.time
  }
}

function row(side: Side, gain: boolean, price: Price): Entry {
  const items = [...side.items]
    .map(([name, count]) => ({ name, count: gain ? count : -count }))
    .map((i) => ({ ...i, div: i.count * price(i.name) }))
    .sort((a, b) => Math.abs(b.div) - Math.abs(a.div))
  return { time: side.time, gain, gold: 0, div: items.reduce((sum, i) => sum + i.div, 0), items }
}

export function history(s: WealthState, start: number, price: Price): Entry[] {
  const gold = s.gold.filter((c) => c.time >= start)
  const tabs = s.currency.filter((c) => c.time >= start)
  const steps: Step[] = [
    ...gold.slice(1).map((c, i) => ({ time: c.time, gold: c.amount - gold[i].amount, items: [] })),
    ...tabs.slice(1).map((c, i) => ({ time: c.time, gold: 0, items: counts(tabs[i], c) })),
  ]
  const visits: Visit[] = []
  for (const step of steps.filter((step) => step.gold || step.items.length).sort((a, b) => a.time - b.time)) {
    let visit = visits.at(-1)
    if (!visit || step.time - visit.last > VISIT_MS) {
      visit = { last: step.time, gold: 0, added: { time: 0, items: new Map() }, taken: { time: 0, items: new Map() } }
      visits.push(visit)
    }
    apply(visit, step)
  }
  const rows: Entry[] = []
  let carried = 0
  for (const { gold, added, taken } of visits) {
    carried += gold
    const sides = [row(taken, false, price), row(added, true, price)].filter((r) => r.items.length)
    if (!sides.length) continue
    const target = sides.find((r) => r.gain === carried > 0) ?? sides[0]
    target.gold = carried
    carried = 0
    rows.push(...sides.sort((a, b) => a.time - b.time))
  }
  return rows.reverse()
}
