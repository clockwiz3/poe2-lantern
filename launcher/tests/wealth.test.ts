import { expect, test } from 'vitest'
import type { TabCheck, WealthState } from '../src/shared/types'
import { addGold, addTab, goldChange, history, itemChange, tabChange } from '../src/shared/wealth'

const empty: WealthState = { gold: [], currency: [] }
const price = (name: string) => ({ 'Divine Orb': 1, 'Exalted Orb': 0.01 })[name] ?? 0
const tab = (time: number, items: Record<string, number>, unread: string[] = []): TabCheck => ({ time, items, unread })
const addTabs = (checks: TabCheck[], start: number | null = 100) => checks.reduce((s, c) => addTab(s, c, start), empty)

test('gold: the first and the latest check of the session are compared', () => {
  let s = empty
  for (const [time, amount] of [[50, 1], [110, 1000], [120, 500], [130, 1700]]) s = addGold(s, { time, amount }, 100)
  expect(s.gold.map((c) => c.time)).toEqual([110, 120, 130])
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
  expect(history(s, 100, price).map((r) => r.items.map((i) => [i.name, i.count]))).toEqual([
    [['Divine Orb', 3]],
    [['Exalted Orb', -50], ['Orb of Chance', -1]],
  ])
})

test('a slot that could not be read is not a loss', () => {
  const s = addTabs([tab(110, { 'Divine Orb': 2 }), tab(120, {}, ['Divine Orb'])])
  expect(tabChange(s.currency, 100, price)).toMatchObject({ now: 2, change: null })
  expect(history(s, 100, price)).toEqual([])
})

test('a slot missed by the first check counts from the next one', () => {
  const s = addTabs([tab(110, {}, ['Divine Orb']), tab(120, { 'Divine Orb': 9 }), tab(130, { 'Divine Orb': 10 })])
  expect(tabChange(s.currency, 100, price)).toMatchObject({ now: 10, change: 1 })
})

const min = 60_000
const story = (gold: [number, number][], tabs: TabCheck[]) =>
  history(gold.reduce((s, [time, amount]) => addGold(s, { time, amount }, 0), tabs.reduce((s, c) => addTab(s, c, 0), empty)), 0, price)

test('history: changes of one stash visit are merged, the latest visit first', () => {
  const rows = story(
    [[min, 100], [20 * min, 150], [60 * min, 90]],
    [tab(min, { 'Divine Orb': 5 }), tab(20.5 * min, { 'Divine Orb': 7 }), tab(21 * min, { 'Divine Orb': 7, 'Exalted Orb': 10 }), tab(40 * min, { 'Exalted Orb': 10 })],
  )
  expect(rows.map((r) => [r.time / min, r.gold, r.items.map((i) => i.count)])).toEqual([
    [40, 0, [-7]],
    [21, 50, [2, 10]],
  ])
  expect(rows[1].div).toBeCloseTo(2.1)
})

test('history: something taken and put back in one visit leaves no row', () => {
  expect(story([], [tab(min, { 'Divine Orb': 5 }), tab(9 * min, {}), tab(10 * min, { 'Divine Orb': 5 })])).toEqual([])
})

test('history: what was added and what was spent in one visit are two rows', () => {
  const rows = story(
    [[min, 1000], [10.2 * min, 400]],
    [
      tab(min, { 'Divine Orb': 5, 'Exalted Orb': 100 }),
      tab(10 * min, { 'Divine Orb': 17, 'Exalted Orb': 140 }),
      tab(11 * min, { 'Divine Orb': 7, 'Exalted Orb': 140 }),
    ],
  )
  expect(rows.map((r) => [r.time / min, r.gain, r.gold, r.items.map((i) => [i.name, i.count])])).toEqual([
    [11, false, -600, [['Divine Orb', -10]]],
    [10, true, 0, [['Divine Orb', 12], ['Exalted Orb', 40]]],
  ])
})

test('history: an exchange seen by one check is two rows, the gain on top', () => {
  const rows = story([], [tab(min, { 'Exalted Orb': 300 }), tab(9 * min, { 'Divine Orb': 3 })])
  expect(rows.map((r) => r.items.map((i) => [i.name, i.count]))).toEqual([[['Divine Orb', 3]], [['Exalted Orb', -300]]])
})

test('history: divines bought right after spending some do not hide the spending', () => {
  const rows = story([], [
    tab(min, { 'Divine Orb': 10, 'Exalted Orb': 600 }),
    tab(9 * min, { 'Exalted Orb': 600 }),
    tab(10 * min, { 'Divine Orb': 6 }),
  ])
  expect(rows.map((r) => r.items.map((i) => [i.name, i.count]))).toEqual([
    [['Divine Orb', 6]],
    [['Divine Orb', -10], ['Exalted Orb', -600]],
  ])
})

test('history: gold alone makes no row and is added to the next one', () => {
  const gold: [number, number][] = [[min, 100], [10 * min, 150], [20 * min, 170], [40 * min, 50]]
  expect(story(gold, [])).toEqual([])
  const rows = story(gold, [tab(min, {}), tab(30 * min, { 'Divine Orb': 1 })])
  expect(rows.map((r) => [r.time / min, r.gold])).toEqual([[30, 70]])
})

test('a long session keeps its first check', () => {
  let s = empty
  for (let i = 0; i < 1000; i++) s = addGold(s, { time: i, amount: i }, 0)
  expect(s.gold.length).toBe(300)
  expect(goldChange(s.gold, 0)?.change).toBe(999)
})

test('divines are counted apart from the value of the tab', () => {
  const s = addTabs([tab(110, { 'Divine Orb': 158, 'Exalted Orb': 100 }), tab(120, { 'Divine Orb': 204, 'Exalted Orb': 300 })])
  expect(itemChange(s.currency, 100, 'Divine Orb')).toEqual({ time: 120, now: 204, change: 46 })
  expect(tabChange(s.currency, 100, price)).toMatchObject({ now: 207, change: 48 })
  expect(itemChange(addTabs([tab(110, { 'Exalted Orb': 1 })]).currency, 100, 'Divine Orb')?.now).toBe(0)
  expect(itemChange(addTabs([tab(110, {}, ['Divine Orb'])]).currency, 100, 'Divine Orb')).toBeNull()
})
