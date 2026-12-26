import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test, vi } from 'vitest'

vi.mock('electron', () => ({ app: {} }))
const { copyOldData } = await import('../src/main/migrate')

function folders() {
  const root = mkdtempSync(join(tmpdir(), 'lantern-'))
  const from = join(root, 'Ritual Overlay')
  const to = join(root, 'Lantern')
  mkdirSync(join(from, 'overlay', 'data', 'icons'), { recursive: true })
  mkdirSync(to)
  writeFileSync(join(from, 'launcher.json'), '{"language":"ru"}')
  writeFileSync(join(from, 'overlay', 'config.yaml'), 'league: Standard')
  writeFileSync(join(from, 'overlay', 'data', 'icons', 'manifest.json'), '{}')
  return { from, to }
}

test('settings and icons move to the new name once, the old ones stay', () => {
  const { from, to } = folders()
  expect(copyOldData(from, to)).toBe(true)
  expect(readFileSync(join(to, 'launcher.json'), 'utf8')).toBe('{"language":"ru"}')
  expect(existsSync(join(to, 'overlay', 'data', 'icons', 'manifest.json'))).toBe(true)
  expect(existsSync(join(from, 'overlay', 'config.yaml'))).toBe(true)

  writeFileSync(join(to, 'overlay', 'config.yaml'), 'league: new')
  expect(copyOldData(from, to)).toBe(false)
  expect(readFileSync(join(to, 'overlay', 'config.yaml'), 'utf8')).toBe('league: new')
})

test('a copy that was cut short is made again', () => {
  const { from, to } = folders()
  mkdirSync(join(to, 'overlay.part'))
  expect(copyOldData(from, to)).toBe(true)
  expect(existsSync(join(to, 'overlay.part'))).toBe(false)
  expect(readFileSync(join(to, 'overlay', 'config.yaml'), 'utf8')).toBe('league: Standard')
})

test('a new user has nothing to move', () => {
  const { from, to } = folders()
  expect(copyOldData(join(from, 'missing'), to)).toBe(false)
})
