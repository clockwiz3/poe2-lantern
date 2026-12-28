import { expect, test } from 'vitest'
import type { TabCheck, WealthState } from '../src/shared/types'
import { addGold, addTab, goldChange, tabChange } from '../src/shared/wealth'

const empty: WealthState = { gold: [], currency: [] }
const price = (name: string) => ({ 'Divine Orb': 1, 'Exalted Orb': 0.01 })[name] ?? 0
const tab = (time: number, items: Record<string, number>, unread: string[] = []): TabCheck => ({ time, items, unread })
const addTabs = (checks: TabCheck[], start: number | null = 100) => checks.reduce((s, c) => addTab(s, c, start), empty)

test('gold: the first and the latest check of the session are compared', () => {
  let s = empty
  for (const [time, amount] of [[50, 1], [110, 1000], [120, 500], [130, 1700]]) s = addGold(s, { time, amount }, 100)
  expect(s.gold.map((c) => c.time)).toEqual([110, 130])
  expect(goldChange(s.gold, 100)).toEqual({ time: 130, now: 1700, change: 700 })
  expect(goldChange(s.gold, 125)).toEqual({ time: 130, now: 1700, change: null })
  expect(goldChange(s.gold, 200)).toBeNull()
})

test('checks made before the log is read are kept', () => {
  let s = addGold(empty, { time: 110, amount: 5 }, null)
  s = addGold(s, { time: 120, amount: 7 }, null)
  s = addGold(s, { time: 130, amount: 9 }, 100)
  expect(goldChange(s.gold, 100)?.change).toBe(4)
})

test('stash: both checks are valued at the same prices', () => {
  const s = addTabs([tab(110, { 'Divine Orb': 2, 'Exalted Orb': 100, 'Orb of Chance': 1 }), tab(120, { 'Divine Orb': 5, 'Exalted Orb': 50 })])
  const c = tabChange(s.currency, 100, price)!
  expect(c.now).toBeCloseTo(5.5)
  expect(c.change).toBeCloseTo(2.5)
  expect(c.items.map((i) => [i.name, i.count])).toEqual([['Divine Orb', 3], ['Exalted Orb', -50], ['Orb of Chance', -1]])
})

test('a slot that could not be read is not a loss', () => {
  const s = addTabs([tab(110, { 'Divine Orb': 2 }), tab(120, {}, ['Divine Orb'])])
  expect(tabChange(s.currency, 100, price)).toMatchObject({ now: 2, change: 0, items: [] })
})

test('a slot missed by the first check counts from the next one', () => {
  const s = addTabs([tab(110, {}, ['Divine Orb']), tab(120, { 'Divine Orb': 9 }), tab(130, { 'Divine Orb': 10 })])
  expect(tabChange(s.currency, 100, price)).toMatchObject({ now: 10, change: 1 })
})
