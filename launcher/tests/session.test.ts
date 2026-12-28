import { mkdtempSync, appendFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test } from 'vitest'
import { GameLog, steamLibraries } from '../src/main/gameLog'
import { areaKind, SessionReader } from '../src/main/session'
import { clock, hourTicks, summarize } from '../src/shared/session'
import type { SessionState } from '../src/shared/types'

const at = (time: string, text: string, tag = 'INFO') => `2026/12/27 ${time} 180227421 3ef23181 [${tag} Client 23148] ${text}`
const area = (time: string, id: string, level: number, seed: number, scene: string) => [
  at(time, `Generating level ${level} area "${id}" with seed ${seed}`, 'DEBUG'),
  at(time, '[SCENE] Set Source [(null)]'),
  at(time, `[SCENE] Set Source [${scene}]`),
]
const home = (time: string) => area(time, 'HideoutMaze', 65, 1, 'Labyrinth Hideout')
const slain = (time: string, name: string) => at(time, `: ${name} has been slain.`)
const opened = (time: string) => `2026/12/27 ${time} ***** LOG FILE OPENING *****`
const closed = (time: string) => at(time, 'Closing game gracefully')

const read = (lines: string[]) => {
  const reader = new SessionReader()
  lines.forEach((l) => reader.feed(l))
  return reader.snapshot()!
}
const total = (lines: string[]) => {
  const s = read(lines)
  return summarize(s, s.last)
}
const MIN = 60_000

test('going back into a map continues it', () => {
  const sum = total([
    ...home('10:00:00'),
    ...area('10:05:00', 'MapSump', 79, 7, 'Sump'),
    slain('10:06:00', 'Exile'),
    ...home('10:10:00'),
    ...area('10:12:00', 'MapSump', 79, 7, 'Sump'),
    ...home('10:15:00'),
    ...area('10:20:00', 'ExpeditionLogBook_Tropical', 81, 9, 'Lush Isle'),
    closed('10:30:00'),
  ])
  expect(sum.runs.map((r) => [r.name, r.level, r.time / MIN, r.deaths])).toEqual([['Sump', 79, 8, 1], ['Lush Isle', 81, 10, 0]])
  expect([sum.total, sum.maps, sum.safe].map((x) => x / MIN)).toEqual([30, 18, 12])
  expect([sum.perHour, sum.average / MIN]).toEqual([4, 9])
})

test('a side area belongs to its map, the same area from the hideout is its own run', () => {
  const sum = total([
    ...area('10:00:00', 'MapSump', 79, 7, 'Sump'),
    ...area('10:05:00', 'Abyss_Depths3', 79, 3, 'Dark Domain'),
    ...area('10:07:00', 'MapSump', 79, 7, 'Sump'),
    ...home('10:10:00'),
    ...area('10:11:00', 'RitualLeagueBoss', 80, 4, 'Crux of Nothingness'),
    closed('10:15:00'),
  ])
  expect(sum.runs.map((r) => [r.name, r.time / MIN])).toEqual([['Sump', 10], ['Crux of Nothingness', 4]])
})

test('kinds of areas', () => {
  expect(areaKind('MapHideoutCanal_Claimable', 79)).toBe('map')
  expect(['HideoutMaze', 'G6_town', 'Abyss_Hub', 'IncursionHubEndgame'].map((id) => areaKind(id, 65))).toEqual(Array(4).fill('safe'))
  expect([areaKind('G6_5', 63), areaKind('G2_13', 75)]).toEqual(['other', 'other'])
})

test('party members and chat do not add deaths', () => {
  const s = read([
    ...home('10:00:00'),
    at('10:01:00', ': Friend has joined the area.'),
    slain('10:02:00', 'Friend'),
    at('10:03:00', '#Someone: : Exile has been slain.'),
    slain('10:04:00', 'Exile'),
  ])
  expect(s.deaths).toHaveLength(1)
})

test('deaths are unknown when the game is not in English', () => {
  expect(read(area('10:00:00', 'HideoutMaze', 65, 1, 'Убежище «Лабиринт»')).deaths).toBeNull()
})

test('a restart keeps the session, the time outside the game is not counted', () => {
  const sum = total([
    ...home('10:00:00'), closed('10:10:00'), opened('10:40:00'), ...home('10:41:00'), closed('10:51:00'),
  ])
  expect(sum.total / MIN).toBe(20)
})

test('a crash ends at the last line of the log', () => {
  const sum = total([...home('10:00:00'), at('10:05:00', 'x'), opened('10:20:00'), ...home('10:21:00'), closed('10:22:00')])
  expect(sum.total / MIN).toBe(6)
})

test('a new session starts after an hour without the game', () => {
  const s = read([...area('10:00:00', 'MapSump', 79, 7, 'Sump'), slain('10:01:00', 'Exile'), closed('10:10:00'), opened('12:00:00'), ...home('12:01:00')])
  expect([s.runs.length, s.deaths, s.visits.length, new Date(s.start).getHours()]).toEqual([0, [], 1, 12])
})

test('times and ticks', () => {
  expect([clock(65_000), clock(3_725_000)]).toEqual(['1:05', '1:02:05'])
  const start = new Date(2026, 11, 27, 12, 56).getTime()
  const hours = hourTicks(start, start + 165 * MIN).map((x) => new Date(x).toTimeString().slice(0, 5))
  expect(hours).toEqual(['13:00', '13:30', '14:00', '14:30', '15:00', '15:30'])
})

test('steam libraries', () => {
  expect(steamLibraries('"0" { "path"\t\t"C:\\\\Steam" } "1" { "path" "D:\\\\Games" }')).toEqual(['C:\\Steam', 'D:\\Games'])
})

test('the log is followed while the game writes it', async () => {
  const file = join(mkdtempSync(join(tmpdir(), 'lantern-')), 'Client.txt')
  writeFileSync(file, home('10:00:00').join('\r\n') + '\r\n')
  const log = new GameLog()
  const next = () => new Promise<SessionState>((r) => log.on('state', (s) => s.status === 'ready' && r(s)))
  const first = next()
  log.follow(true, file)
  expect((await first).session?.runs).toEqual([])
  const second = next()
  appendFileSync(file, area('10:05:00', 'MapSump', 79, 7, 'Sump').join('\r\n') + '\r\n')
  expect((await second).session?.runs).toEqual([{ name: 'Sump', level: 79 }])
  log.follow(false, '')
  expect(log.state).toEqual({ status: 'off', session: null })
})
