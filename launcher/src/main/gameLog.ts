import { execFile } from 'node:child_process'
import { EventEmitter } from 'node:events'
import { createReadStream } from 'node:fs'
import { readFile, stat } from 'node:fs/promises'
import { join } from 'node:path'
import { promisify } from 'node:util'
import type { SessionState } from '../shared/types'
import { SessionReader } from './session'
import { lineSplitter } from './state'

const POLL_MS = 2000
const TAIL_BYTES = 16 * 1024 * 1024
const LOG = join('logs', 'Client.txt')

export function steamLibraries(vdf: string): string[] {
  return [...vdf.matchAll(/"path"\s+"([^"]+)"/g)].map((m) => m[1].replaceAll('\\\\', '\\'))
}

async function steamFolder(): Promise<string> {
  try {
    const { stdout } = await promisify(execFile)('reg', ['query', 'HKCU\\Software\\Valve\\Steam', '/v', 'SteamPath'], { windowsHide: true })
    return /REG_SZ\s+(.+?)\s*$/m.exec(stdout)?.[1] ?? ''
  } catch {
    return ''
  }
}

async function usualPlaces(): Promise<string[]> {
  if (process.platform !== 'win32') return []
  const programs = process.env['ProgramFiles(x86)'] ?? 'C:\\Program Files (x86)'
  const steam = (await steamFolder()) || join(programs, 'Steam')
  const vdf = await readFile(join(steam, 'steamapps', 'libraryfolders.vdf'), 'utf8').catch(() => '')
  return [
    ...new Set([steam, ...steamLibraries(vdf)].map((dir) => join(dir, 'steamapps', 'common', 'Path of Exile 2', LOG))),
    join(programs, 'Grinding Gear Games', 'Path of Exile 2', LOG),
  ]
}

async function newest(files: string[]): Promise<string | null> {
  const found = await Promise.all(
    files.map(async (file) => ({ file, time: await stat(file).then((s) => (s.isFile() ? s.mtimeMs : 0), () => 0) })),
  )
  const best = found.sort((a, b) => b.time - a.time)[0]
  return best?.time ? best.file : null
}

export class GameLog extends EventEmitter {
  state: SessionState = { status: 'off', session: null }
  private wanted: string | null = null
  private file: string | null = null
  private offset = 0
  private reader = new SessionReader()
  private split = lineSplitter((l) => this.reader.feed(l))
  private timer: NodeJS.Timeout | undefined
  private places: Promise<string[]> | null = null
  private generation = 0

  follow(enabled: boolean, chosen: string): void {
    const wanted = enabled ? chosen : null
    if (wanted === this.wanted) return
    this.wanted = wanted
    this.generation++
    this.file = null
    clearTimeout(this.timer)
    this.set({ status: enabled ? 'reading' : 'off', session: null })
    if (enabled) void this.poll(this.generation)
  }

  private async poll(generation: number): Promise<void> {
    try {
      await this.read(generation)
    } catch {
      if (generation === this.generation) this.lose()
    }
    if (generation === this.generation) this.timer = setTimeout(() => void this.poll(generation), POLL_MS)
  }

  private async read(generation: number): Promise<void> {
    if (!this.file) {
      const file = await newest(this.wanted ? [this.wanted] : await (this.places ??= usualPlaces()))
      if (generation !== this.generation) return
      if (!file) return this.lose()
      this.file = file
      this.offset = -1
    }
    const { size } = await stat(this.file)
    if (generation !== this.generation || size === this.offset) return
    if (this.offset < 0 || size < this.offset) {
      this.offset = Math.max(0, size - TAIL_BYTES)
      this.reader = new SessionReader()
      this.split = lineSplitter((l) => this.reader.feed(l))
    }
    if (size > this.offset) {
      const chunks = createReadStream(this.file, { start: this.offset, end: size - 1, highWaterMark: 1024 * 1024 })
      const decoder = new TextDecoder()
      for await (const chunk of chunks) {
        if (generation !== this.generation) return
        this.split(decoder.decode(chunk as Buffer, { stream: true }))
      }
      this.offset = size
    }
    this.set({ status: 'ready', session: this.reader.snapshot() })
  }

  private lose(): void {
    this.file = null
    if (this.state.status !== 'missing') this.set({ status: 'missing', session: null })
  }

  private set(state: SessionState): void {
    this.state = state
    this.emit('state', state)
  }
}
