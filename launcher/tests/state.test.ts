import { expect, test } from 'vitest'
import { initialState, lineSplitter, reduce, toLog } from '../src/main/state'
import { messages } from '../src/shared/i18n'
import { describe, filterLines, lineToText, toLines } from '../src/shared/logText'
import type { Combination, EngineEvent, LogEntry, RollItem, RollReason } from '../src/shared/types'

const run = (events: EngineEvent[]) =>
  events.reduce(reduce, { ...initialState(), phase: 'starting' as const })
const roll = (reason: RollReason): EngineEvent => ({ event: 'roll', reason, items: [], unknown: 0, ms: 20 })

test('a normal session', () => {
  const game: EngineEvent = { event: 'game', found: true, width: 2560, height: 1440 }
  expect(run([{ event: 'ready', icons: 5 }]).phase).toBe('waiting')
  expect(run([game, { event: 'ready', icons: 5 }]).phase).toBe('watching')
  const s = run([game, roll('opened'), roll('reroll'), roll('change'), roll('prices')])
  expect([s.phase, s.rolls]).toEqual(['open', 2])
  const closed = reduce(s, { event: 'closed' })
  expect(closed.phase).toBe('watching')
  expect(closed.roll).not.toBeNull()
})

test('good prices clear the error', () => {
  const s = run([
    { event: 'prices_error', message: 'x' },
    { event: 'prices', cached: false, count: 1, league: 'L', updated: 1, rates: {} },
  ])
  expect([s.pricesError, s.prices?.league]).toEqual([null, 'L'])
})

test('lines split across chunks', () => {
  const lines: string[] = []
  const feed = lineSplitter((l) => lines.push(l))
  feed('{"a"')
  feed(':1}\r\n{"b":2}\n{"c"')
  expect(lines).toEqual(['{"a":1}', '{"b":2}'])
})

test('the price spinner stops on fresh prices, not on cached ones', () => {
  const prices = (cached: boolean): EngineEvent => ({ event: 'prices', cached, count: 1, league: 'L', updated: 1, rates: {} })
  const loading = run([prices(true), { event: 'prices_loading' }])
  expect(loading.pricesLoading).toBe(true)
  expect(reduce(loading, prices(false)).pricesLoading).toBe(false)
  expect(reduce(loading, { event: 'prices_error', message: 'x' }).pricesLoading).toBe(false)
})

const item = (name: string, reason: RollItem['reason'], label: string | null = '1 ex'): RollItem => ({
  name, reason, label, div: label && 0.003, highlighted: reason === 'always' || reason === 'threshold',
} as RollItem)
let id = 0
const entry = (e: EngineEvent): LogEntry => ({ id: ++id, time: 0, ...toLog(e)! })
const rolled = (items: RollItem[], unknown = 0) => entry({ event: 'roll', reason: 'reroll', items, unknown, ms: 30 })

test('a roll as plain text', () => {
  const e = rolled([item('Cracklecreep', 'always'), item('Omen of Light', 'deferred', null)], 1)
  const text = lineToText(describe(e, messages.en), messages.en)
  expect(text).toContain('ritual  roll  3 items  1 not recognised  30 ms')
  expect(text).toMatch(/\* +1 ex  Cracklecreep \(always highlight\)\n +no price  Omen of Light \(deferred\)$/)
})

test('equal rolls in a row are joined, also when the window was closed in between', () => {
  const a = [item('Cracklecreep', 'always')]
  const log = [rolled(a), entry({ event: 'closed' }), rolled(a), rolled([item('Grip of Winter', 'below')]), rolled(a)]
  const lines = toLines(log, messages.ru)
  expect(lines.map((l) => l.repeat)).toEqual([2, 1, 1])
  expect(lines[0].note).toBe('повторился 2 раза')
  expect(lines[0].id).toBe(log[0].id)
})

test('log filters', () => {
  const lines = toLines([
    entry({ event: 'prices_error', message: 'timeout' }),
    rolled([item('Cracklecreep', 'always'), item('Grip of Winter', 'below')]),
    rolled([item('Legionstride', 'below')]),
  ], messages.en)
  const find = (want: object) =>
    filterLines(lines, messages.en, { filter: 'all', module: 'all', query: '', ...want })
      .map((l) => [l.kind, ...l.items.map((i) => i.name)])
  expect(find({ filter: 'hit' })).toEqual([['roll', 'Cracklecreep']])
  expect(find({ filter: 'fail' })).toEqual([['fail']])
  expect(find({ module: 'ritual' })).toHaveLength(2)
  expect(find({ query: 'legion' })).toEqual([['roll', 'Legionstride']])
  expect(find({ query: 'timeout' })).toEqual([['fail']])
})

const row = (name: string | null, div: number | null, best = false) =>
  ({ name, item: name, runes: ['Adaptive', name ? 'Oath' : null], div, label: div && `${div} div`, best }) as Combination
const list = (reason: 'opened' | 'scroll', rows: Combination[]): EngineEvent => ({ event: 'combinations', reason, rows, ms: 12 })

test('the list of combinations opens and closes without touching the Ritual roll', () => {
  const game: EngineEvent = { event: 'game', found: true, width: 2560, height: 1440 }
  const s = run([game, list('opened', [row('Chaos Orb', 1, true)])])
  expect([s.phase, s.combinationsOpen, s.combinations?.rows.length]).toEqual(['watching', true, 1])
  const closed = reduce(s, { event: 'combinations_closed' })
  expect([closed.combinationsOpen, closed.combinations?.rows.length]).toEqual([false, 1])
})

test('scrolling updates the logged list, dearest rewards first', () => {
  const first = [row('Chaos Orb', 1, true)]
  const all = [row('Chaos Orb', 1), row(null, null), row('Perfect Chaos Orb', 2, true)]
  const lines = toLines([entry(list('opened', first)), entry(list('scroll', all)), entry(list('opened', first))], messages.en)
  expect(lines.map((l) => l.items.length)).toEqual([3, 1])
  expect(lines[0].items.map((i) => i.name)).toEqual(['Perfect Chaos Orb', 'Chaos Orb', 'Adaptive + ?'])
  expect(lines[0].note).toBe('1 not recognised')
})
