import { app, BrowserWindow, dialog, globalShortcut, ipcMain, Menu, nativeImage, net, protocol, shell, Tray } from 'electron'
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { messages } from '../shared/i18n'
import type { OverlayConfig, Phase, Preferences, RouteRequest } from '../shared/types'
import { readConfig, writeConfig } from './config'
import { Engine } from './engine'
import { GameLog } from './gameLog'
import { cachedPrices, catalog, iconLibrary, leagues } from './library'
import { CONFIG_EXAMPLE, CONFIG_FILE, DATA_DIR, ICON_DIR, IMAGE_DIR, ROUTE_IMAGE, WEALTH_FILE } from './paths'
import { adoptOldData } from './migrate'
import { Updater } from './updater'
import { Wealth } from './wealth'
import { loadPreferences, movePreferences, savePreferences } from './preferences'

const GITHUB = 'https://github.com/clockwiz3/poe2-lantern'

app.disableHardwareAcceleration()

protocol.registerSchemesAsPrivileged([{ scheme: 'item-icon', privileges: { standard: true, secure: true } }])

if (!app.requestSingleInstanceLock() || process.argv.includes('--quit')) app.quit()
else void app.whenReady().then(main)

async function main(): Promise<void> {
  const moved = adoptOldData()
  let prefs = loadPreferences()
  if (moved) movePreferences(prefs)
  let win: BrowserWindow | null = null
  let quitting = false
  const engine = new Engine(() => ({ language: prefs.language, wealth: prefs.sessionStats && prefs.wealth }))
  engine.state.prices = await cachedPrices()
  const updater = new Updater(() => engine.state.game !== null)

  const gameLog = new GameLog()
  const wealth = new Wealth(WEALTH_FILE, () => gameLog.state.session?.start ?? null)

  ensureConfig()
  Menu.setApplicationMenu(null)
  protocol.handle('item-icon', (req) => {
    const url = new URL(req.url)
    if (url.host === 'route') return net.fetch(pathToFileURL(ROUTE_IMAGE).href)
    const file = url.pathname.slice(1)
    if (!/^[0-9a-f]{16}\.\w{3,4}$/.test(file)) return new Response(null, { status: 404 })
    return net.fetch(pathToFileURL(join(ICON_DIR, file)).href)
  })

  const send = (channel: string, data: unknown) => win?.webContents.send(channel, data)

  function showWindow(): void {
    if (win) {
      if (win.isMinimized()) win.restore()
      win.show()
      win.focus()
      return
    }
    win = new BrowserWindow({
      width: 1200,
      height: 800,
      minWidth: 960,
      minHeight: 600,
      show: false,
      title: 'Lantern',
      icon: join(IMAGE_DIR, 'window.png'),
      backgroundColor: '#111B1D',
      titleBarStyle: 'hidden',
      titleBarOverlay: { color: '#111B1D', symbolColor: '#9DB3B2', height: 51 },
      webPreferences: { preload: join(__dirname, '../preload/index.js') },
    })
    win.once('ready-to-show', () => win?.show())
    win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
    win.webContents.on('will-navigate', (e) => e.preventDefault())
    win.on('closed', () => {
      win = null
      if (!prefs.closeToTray && !quitting) app.quit()
    })
    const dev = process.env.ELECTRON_RENDERER_URL
    if (dev && !app.isPackaged) void win.loadURL(dev)
    else void win.loadFile(join(__dirname, '../renderer/index.html'))
  }

  const tray = new Tray(nativeImage.createFromPath(join(IMAGE_DIR, 'tray.png')))
  tray.on('click', showWindow)

  function updateTray(): void {
    const t = messages[prefs.language]
    const { phase } = engine.state
    const text = phase === 'watching' || phase === 'open' ? t.tray.running : t.phase[phase][0]
    tray.setToolTip(`Lantern: ${text}`)
    tray.setContextMenu(
      Menu.buildFromTemplate([
        { label: text, enabled: false },
        { type: 'separator' },
        { label: t.tray.open, click: showWindow },
        engine.state.phase !== 'stopped' && engine.state.phase !== 'error'
          ? { label: t.tray.stop, click: () => void engine.stop() }
          : { label: t.tray.start, click: () => void engine.start() },
        { type: 'separator' },
        ...(updater.state.status === 'ready'
          ? [{ label: t.update.install(updater.state.version), click: () => void installUpdate() }]
          : []),
        { label: t.tray.quit, click: () => app.quit() },
      ]),
    )
  }

  let page: 'route' | null = null
  engine.on('snapshot', () => {
    page = 'route'
    showWindow()
    win?.moveTop()
    send('page', page)
  })

  let boundKey = ''
  function bindKey(): void {
    const key = engine.state.game ? prefs.routeKey : ''
    if (key === boundKey) return
    if (boundKey) globalShortcut.unregister(boundKey)
    boundKey = key
    let taken = false
    try {
      taken = key !== '' && !globalShortcut.register(key, () => engine.takeSnapshot())
    } catch {
      taken = true
    }
    engine.setKeyTaken(taken)
  }

  let trayPhase: Phase | null = null
  engine.on('state', (s) => {
    send('state', s)
    bindKey()
    if (s.phase !== trayPhase) {
      trayPhase = s.phase
      updateTray()
      updater.downloadIfIdle()
    }
  })
  engine.on('log', (entry) => send('log', entry))
  updater.on('state', (s) => {
    send('update', s)
    if (s.status === 'ready') updateTray()
  })
  gameLog.on('state', (s) => send('session', s))
  engine.on('wealth', (e) => wealth.add(e))
  wealth.on('state', (s) => send('wealth', s))
  gameLog.follow(prefs.sessionStats, prefs.gameLog)
  updateTray()

  async function installUpdate(): Promise<void> {
    await engine.stop()
    updater.install()
  }

  ipcMain.handle('state:get', () => engine.state)
  ipcMain.handle('log:get', () => engine.log)
  ipcMain.handle('overlay:start', () => engine.start())
  ipcMain.handle('overlay:stop', () => engine.stop())
  ipcMain.handle('prices:refresh', () => engine.refreshPrices())
  ipcMain.handle('icons:update', () => engine.updateIcons())
  ipcMain.handle('icons:info', iconLibrary)
  ipcMain.handle('catalog:get', catalog)
  ipcMain.handle('leagues:get', leagues)
  ipcMain.handle('version:get', () => app.getVersion())
  ipcMain.handle('update:get', () => updater.state)
  ipcMain.handle('update:check', () => updater.check())
  ipcMain.handle('update:download', () => updater.download())
  ipcMain.handle('update:install', installUpdate)
  ipcMain.handle('config:get', () => readConfig(readFileSync(CONFIG_FILE, 'utf8')))
  ipcMain.handle('config:save', (_e, c: OverlayConfig) => {
    writeFileSync(CONFIG_FILE, writeConfig(readFileSync(CONFIG_FILE, 'utf8'), c))
    if (engine.active) void engine.restart()
  })
  ipcMain.handle('route:get', () => engine.route)
  ipcMain.handle('route:plan', (_e, r: RouteRequest) => engine.planRoute(r))
  ipcMain.handle('route:reset', () => engine.resetRoute())
  ipcMain.handle('page:get', () => {
    const wanted = page
    page = null
    return wanted
  })
  ipcMain.handle('prefs:get', () => prefs)
  ipcMain.handle('prefs:save', (_e, p: Preferences) => {
    const reads = (x: Preferences) => x.sessionStats && x.wealth
    const changed = p.language !== prefs.language || reads(p) !== reads(prefs)
    prefs = p
    savePreferences(p)
    gameLog.follow(p.sessionStats, p.gameLog)
    updateTray()
    bindKey()
    if (changed && engine.active) void engine.restart()
  })
  ipcMain.handle('session:get', () => gameLog.state)
  ipcMain.handle('wealth:get', () => wealth.state)
  ipcMain.handle('session:pick', async () => {
    const options: Electron.OpenDialogOptions = {
      filters: [{ name: 'Client.txt', extensions: ['txt'] }],
      properties: ['openFile'],
    }
    const { filePaths } = win ? await dialog.showOpenDialog(win, options) : await dialog.showOpenDialog(options)
    return filePaths[0] ?? null
  })
  ipcMain.handle('open', async (_e, target: string) => {
    if (target === 'config') await shell.openPath(CONFIG_FILE)
    if (target === 'folder') await shell.openPath(DATA_DIR)
    if (target === 'github') await shell.openExternal(GITHUB)
  })

  app.on('second-instance', (_e, argv) => {
    if (argv.includes('--quit')) app.quit()
    else showWindow()
  })
  app.on('window-all-closed', () => {})
  app.on('before-quit', (e) => {
    quitting = true
    if (!engine.running) return
    e.preventDefault()
    void engine.stop().then(() => app.quit())
  })

  if (!process.argv.includes('--hidden')) showWindow()
  if (prefs.startOverlay && Engine.iconsInstalled()) void engine.start()
}

function ensureConfig(): void {
  mkdirSync(DATA_DIR, { recursive: true })
  if (!existsSync(CONFIG_FILE)) copyFileSync(CONFIG_EXAMPLE, CONFIG_FILE)
}
