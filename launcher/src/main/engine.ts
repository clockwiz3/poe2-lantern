import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { EventEmitter } from 'node:events'
import { appendFile, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { messages } from '../shared/i18n'
import { describe, lineToText } from '../shared/logText'
import type { EngineEvent, EngineState, LogData, LogEntry } from '../shared/types'
import { readConfig } from './config'
import { CONFIG_FILE, DATA_DIR, engineCommand, ICON_DIR } from './paths'
import { initialState, lineSplitter, reduce, toLog } from './state'

const LOG_LINES = 500
const LOG_FILE = join(DATA_DIR, 'logs', 'overlay.log')
const STOP_TIMEOUT_MS = 4000

export class Engine extends EventEmitter {
  state: EngineState = initialState()
  log: LogEntry[] = []
  private nextId = 1
  private child: ChildProcessWithoutNullStreams | null = null
  private task: Promise<unknown> = Promise.resolve()
  private stopping = false
  private restarting = false
  private restartWanted = false

  constructor(private options: () => { language: string; wealth: boolean }) {
    super()
    mkdirSync(join(DATA_DIR, 'logs'), { recursive: true })
    writeFileSync(LOG_FILE, '')
  }

  get running(): boolean {
    return this.child !== null
  }

  get active(): boolean {
    return this.restarting || (this.running && this.state.phase !== 'icons')
  }

  static iconsInstalled(): boolean {
    return existsSync(join(ICON_DIR, 'manifest.json'))
  }

  async start(): Promise<void> {
    if (this.running) return
    if (!Engine.iconsInstalled() && !(await this.downloadIcons())) return
    this.setState({ ...initialState(), phase: 'starting', prices: this.state.prices })
    this.addLog({ kind: 'start', threshold: currentThreshold() })
    this.task = this.launch([]).then((code) => this.finish(code))
  }

  async stop(): Promise<void> {
    if (!this.child) return
    this.stopping = true
    const child = this.child
    child.stdin.write('quit\n')
    const timer = setTimeout(() => child.kill(), this.state.phase === 'icons' ? 0 : STOP_TIMEOUT_MS)
    await this.task
    clearTimeout(timer)
  }

  async restart(): Promise<void> {
    this.restartWanted = true
    if (this.restarting) return
    this.restarting = true
    while (this.restartWanted) {
      this.restartWanted = false
      await this.stop()
      await this.start()
    }
    this.restarting = false
  }

  refreshPrices(): void {
    this.child?.stdin.write('refresh\n')
  }

  async updateIcons(): Promise<void> {
    if (this.state.phase === 'icons') return
    const wasRunning = this.running
    await this.stop()
    if ((await this.downloadIcons()) && wasRunning) await this.start()
  }

  private downloadIcons(): Promise<boolean> {
    const run = this.runDownload()
    this.task = run
    return run
  }

  private async runDownload(): Promise<boolean> {
    this.setState({ ...this.state, phase: 'icons', error: null, iconProgress: null })
    await this.launch(['icons'])
    const cancelled = this.stopping
    const ok = !cancelled && Engine.iconsInstalled() && !this.state.error
    const error = this.state.error ?? { kind: 'icons', message: '' }
    this.setState({
      ...this.state,
      iconProgress: null,
      phase: ok || cancelled ? 'stopped' : 'error',
      error: ok || cancelled ? null : error,
    })
    return ok
  }

  private launch(args: string[]): Promise<number> {
    const cmd = engineCommand()
    mkdirSync(DATA_DIR, { recursive: true })
    this.stopping = false
    const child = spawn(cmd.file, [...cmd.args, ...args, ...this.extraArgs(args), '--json'], {
      cwd: cmd.cwd,
      env: { ...process.env, RITUAL_DATA_DIR: DATA_DIR, PYTHONUTF8: '1' },
      windowsHide: true,
    })
    this.child = child
    child.stdin.on('error', () => {})
    child.stdout.setEncoding('utf8').on('data', lineSplitter((l) => this.onLine(l)))
    child.stderr.setEncoding('utf8').on('data', lineSplitter((l) => this.addLog({ kind: 'text', message: l })))
    return new Promise((resolve) => {
      child.on('error', (err) => {
        this.setState({ ...this.state, error: { kind: 'spawn', message: err.message } })
        this.addLog({ kind: 'error', message: err.message })
        this.child = null
        resolve(-1)
      })
      child.on('close', (code) => {
        this.child = null
        resolve(code ?? -1)
      })
    })
  }

  private extraArgs(args: string[]): string[] {
    const replay = process.env.RITUAL_REPLAY
    if (args.length) return []
    const { language, wealth } = this.options()
    return ['--language', language, ...(wealth ? ['--wealth'] : []), ...(replay ? ['--replay', replay] : [])]
  }

  private finish(code: number): void {
    const failed = !this.stopping && (code !== 0 || this.state.error !== null)
    this.setState({
      ...this.state,
      phase: failed ? 'error' : 'stopped',
      error: failed ? (this.state.error ?? { kind: 'exit', message: String(code) }) : null,
      game: null,
      combinationsOpen: false,
      pricesLoading: false,
    })
    this.addLog(failed && this.state.error?.kind === 'exit' ? { kind: 'error', message: `exit code ${code}` } : { kind: 'stop' })
  }

  private onLine(line: string): void {
    let event: EngineEvent
    try {
      event = JSON.parse(line)
    } catch {
      this.addLog({ kind: 'text', message: line })
      return
    }
    const entry = toLog(event)
    if (entry) this.addLog(entry)
    this.setState(reduce(this.state, event))
    if (event.event === 'gold' || event.event === 'stash') this.emit('wealth', event)
  }

  private setState(s: EngineState): void {
    if (s === this.state) return
    this.state = s
    this.emit('state', s)
  }

  private addLog(data: LogData): void {
    const entry = { id: this.nextId++, time: Date.now(), ...data }
    this.log.push(entry)
    if (this.log.length > LOG_LINES) this.log.shift()
    this.emit('log', entry)
    appendFile(LOG_FILE, lineToText(describe(entry, messages.en), messages.en) + '\n', () => {})
  }
}

function currentThreshold(): string {
  try {
    const { threshold, unit } = readConfig(readFileSync(CONFIG_FILE, 'utf8'))
    return `${threshold} ${unit}`
  } catch {
    return '?'
  }
}
