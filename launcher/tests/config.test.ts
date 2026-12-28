import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { readConfig, writeConfig } from '../src/main/config'

const example = readFileSync(new URL('../../config.example.yaml', import.meta.url), 'utf8')

test('reads the shipped example', () => {
  expect(readConfig(example)).toEqual({
    threshold: 10, unit: 'chaos', league: 'auto', currency: 'auto',
    watch: ['Omen of Light'], ignore: [], showDeferred: false, showInScreenshots: false, refreshMinutes: 30,
    expedition: true, rumours: true, expeditionCurrency: 'auto',
  })
})

test('saving without changes keeps the file, comments included', () => {
  const out = writeConfig(example, readConfig(example))
  const squash = (s: string) => s.replace(/\s+/g, '')
  expect(squash(out)).toBe(squash(example))
})

test('changes survive a round trip and keep unknown keys', () => {
  const c = { ...readConfig(example), threshold: 0.5, unit: 'div' as const, showDeferred: true, expedition: false, rumours: false, ignore: ["Coward's Legacy"], watch: [] }
  const out = writeConfig(example, c)
  expect(readConfig(out)).toEqual(c)
  expect(out).toContain('min_listings: 3')
  expect(out).toContain('idle: 10')
})

test('old highlight_div is replaced, not duplicated', () => {
  const old = 'league: auto\nthresholds:\n  highlight_div: 0.5 # mine\n'
  const c = readConfig(old)
  expect([c.threshold, c.unit]).toEqual([0.5, 'div'])
  const out = writeConfig(old, c)
  expect(out).not.toContain('highlight_div')
  expect(out).toContain('highlight: 0.5 div')
})

test('visible outlines force a compatible capture backend', () => {
  const c = { ...readConfig('capture_backend: dxgi'), showInScreenshots: true }
  expect(writeConfig('capture_backend: dxgi', c)).toContain('capture_backend: auto')
})

test('an empty file works', () => {
  const c = readConfig('')
  expect(readConfig(writeConfig('', c))).toEqual(c)
})

test('a broken file is not overwritten', () => {
  expect(() => writeConfig('a: [1', readConfig(example))).toThrow()
})
