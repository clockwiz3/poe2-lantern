import type { Session, Visit } from './types'

const HOUR = 3_600_000

export interface RunSummary {
  index: number
  name: string
  level: number
  time: number
  deaths: number
}

export interface Summary {
  end: number
  total: number
  maps: number
  safe: number
  other: number
  perHour: number
  average: number
  runs: RunSummary[]
}

export const visitEnd = (v: Visit, end: number) => v.end ?? Math.max(end, v.start)

export function summarize(s: Session, end: number): Summary {
  const time = { map: 0, safe: 0, other: 0 }
  const runs = s.runs.map((r, index) => ({ ...r, index, time: 0, deaths: 0 }))
  for (const v of s.visits) {
    const spent = Math.max(0, visitEnd(v, end) - v.start)
    time[v.kind] += spent
    if (v.run !== null) runs[v.run].time += spent
  }
  for (const d of s.deaths ?? []) if (d.run !== null) runs[d.run].deaths++
  const total = time.map + time.safe + time.other
  return {
    end,
    total,
    maps: time.map,
    safe: time.safe,
    other: time.other,
    perHour: total ? (runs.length * HOUR) / total : 0,
    average: runs.length ? time.map / runs.length : 0,
    runs,
  }
}

export function hourTicks(start: number, end: number): number[] {
  const step = [0.25, 0.5, 1, 2, 3, 6].find((h) => (end - start) / (h * HOUR) <= 7) ?? 12
  const day = new Date(start)
  day.setHours(0, 0, 0, 0)
  const ticks = []
  for (let t = day.getTime(); t < end; t += step * HOUR) if (t >= start) ticks.push(t)
  return ticks
}

export function clock(ms: number): string {
  const s = Math.floor(ms / 1000)
  const tail = `${String(Math.floor(s / 60) % 60).padStart(s >= 3600 ? 2 : 1, '0')}:${String(s % 60).padStart(2, '0')}`
  return s >= 3600 ? `${Math.floor(s / 3600)}:${tail}` : tail
}
