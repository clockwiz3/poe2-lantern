import type { Session, VisitKind } from '../shared/types'

const TIME = /^(\d{4})\/(\d\d)\/(\d\d) (\d\d):(\d\d):(\d\d) /
const AREA = /^[^\]]*\] Generating level (\d+) area "([^"]+)" with seed (\d+)/
const SCENE = /^[^\]]*\] \[SCENE\] Set Source \[(.+)\]\s*$/
const SLAIN = /^[^\]]*\] : (\S+) has been slain\.\s*$/
const OTHER = /^[^\]]*\] : (\S+) has (?:joined|left) the area\.\s*$/
const OPENED = '***** LOG FILE OPENING *****'
const CLOSED = '] Closing game gracefully'

const BREAK_MS = 60 * 60_000
const MAP_LEVEL = 65

export function areaKind(id: string, level: number): VisitKind {
  if (/^(Map|ExpeditionLogBook)/.test(id)) return 'map'
  if (/hideout|town|hub|docks|caravan/i.test(id)) return 'safe'
  return level < MAP_LEVEL || /^(G|P|C_G)\d/.test(id) ? 'other' : 'map'
}

const startsMap = (id: string) => /^(Map|ExpeditionLogBook)/.test(id)

export class SessionReader {
  private session: Session | null = null
  private runs = new Map<string, number>()
  private run: number | null = null
  private unnamed: { id: string; run: number | null } | null = null
  private deaths: { name: string; time: number; run: number | null }[] = []
  private others = new Set<string>()
  private english = true
  private second = ''
  private last = 0

  feed(line: string): void {
    const stamp = line.slice(0, 20)
    if (stamp !== this.second) {
      const m = TIME.exec(stamp)
      if (!m) return
      const [y, mo, d, h, mi, s] = m.slice(1).map(Number)
      const time = new Date(y, mo - 1, d, h, mi, s).getTime()
      if (time - this.last > BREAK_MS || line.includes(OPENED)) this.leave()
      this.second = stamp
      this.last = time
    }
    if (line.includes(CLOSED)) return this.leave()

    let m = AREA.exec(line)
    if (m) return this.enter(m[2], Number(m[1]), m[3])
    m = SCENE.exec(line)
    if (m) return this.name(m[1])
    m = OTHER.exec(line)
    if (m) return void this.others.add(m[1])
    m = SLAIN.exec(line)
    if (m) this.deaths.push({ name: m[1], time: this.last, run: this.run })
  }

  snapshot(): Session | null {
    if (!this.session) return null
    const own = this.deaths.filter((d) => !this.others.has(d.name))
    return {
      ...this.session,
      last: this.playing() ? this.last : this.session.last,
      deaths: this.english ? own.map(({ time, run }) => ({ time, run })) : null,
    }
  }

  private playing(): boolean {
    return this.session?.visits.at(-1)?.end === null
  }

  private leave(): void {
    const visit = this.session?.visits.at(-1)
    if (!this.session || !visit || visit.end !== null) return
    visit.end = this.last
    this.session.last = this.last
    this.run = null
    this.unnamed = null
  }

  private enter(id: string, level: number, seed: string): void {
    if (!this.session || this.last - this.session.last > BREAK_MS && !this.playing()) {
      this.session = { start: this.last, last: this.last, runs: [], visits: [], deaths: null }
      this.runs.clear()
      this.run = null
      this.deaths = []
    }
    const kind = areaKind(id, level)
    if (kind !== 'map') this.run = null
    else if (this.run === null || startsMap(id)) this.run = this.findRun(id, level, seed)
    this.unnamed = { id, run: this.run }

    const { visits } = this.session
    const before = visits.at(-1)
    if (before?.end === null) {
      if (before.kind === kind && before.run === this.run) return
      before.end = this.last
    }
    visits.push({ start: this.last, end: null, kind, run: this.run })
  }

  private findRun(id: string, level: number, seed: string): number {
    const key = `${id} ${seed}`
    const known = this.runs.get(key)
    if (known !== undefined) return known
    const index = this.session!.runs.push({ name: '', level }) - 1
    this.runs.set(key, index)
    return index
  }

  private name(scene: string): void {
    if (!this.unnamed || scene === '(null)' || scene === '(unknown)') return
    const { id, run } = this.unnamed
    this.unnamed = null
    if (id.startsWith('Hideout')) this.english = scene.includes('Hideout')
    const known = run === null ? null : this.session!.runs[run]
    if (known && !known.name) known.name = scene
  }
}
