import { app } from 'electron'
import { EventEmitter } from 'node:events'
import { autoUpdater } from 'electron-updater'
import type { UpdateState } from '../shared/types'

const FIRST_CHECK_MS = 15_000
const CHECK_EVERY_MS = 6 * 3600_000

export class Updater extends EventEmitter {
  state: UpdateState = { status: 'idle' }

  constructor(private readonly gameRunning: () => boolean) {
    super()
    if (!app.isPackaged) return
    autoUpdater.autoDownload = false
    autoUpdater.autoInstallOnAppQuit = true
    autoUpdater.logger = null
    autoUpdater.on('update-not-available', () => this.set({ status: 'latest' }))
    autoUpdater.on('update-available', (info) => {
      this.set({ status: 'available', version: info.version })
      this.downloadIfIdle()
    })
    autoUpdater.on('download-progress', (p) => {
      const percent = Math.floor(p.percent)
      if (this.state.status === 'downloading' && percent !== this.state.percent) this.set({ ...this.state, percent })
    })
    autoUpdater.on('update-downloaded', (info) => this.set({ status: 'ready', version: info.version }))
    autoUpdater.on('error', (e) => this.set({ status: 'error', message: e.message.split('\n')[0] }))
    setTimeout(() => this.check(), FIRST_CHECK_MS)
    setInterval(() => this.check(), CHECK_EVERY_MS)
  }

  check(): void {
    if (!app.isPackaged || ['checking', 'downloading', 'ready'].includes(this.state.status)) return
    this.set({ status: 'checking' })
    autoUpdater.checkForUpdates().catch(() => {})
  }

  downloadIfIdle(): void {
    if (!this.gameRunning()) this.download()
  }

  download(): void {
    if (this.state.status !== 'available') return
    this.set({ status: 'downloading', version: this.state.version, percent: 0 })
    autoUpdater.downloadUpdate().catch(() => {})
  }

  install(): void {
    if (this.state.status === 'ready') autoUpdater.quitAndInstall(true, true)
  }

  private set(s: UpdateState): void {
    this.state = s
    this.emit('state', s)
  }
}
