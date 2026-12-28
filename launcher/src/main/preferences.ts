import { app } from 'electron'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import type { Preferences } from '../shared/types'

const FILE = join(app.getPath('userData'), 'launcher.json')

export function loadPreferences(): Preferences {
  const defaults: Preferences = {
    language: app.getLocale().startsWith('ru') ? 'ru' : 'en',
    startOverlay: true,
    launchAtLogin: false,
    closeToTray: true,
    routeKey: 'F7',
    routeCharges: 5,
    routeRadius: 40,
    sessionStats: true,
    wealth: true,
    gameLog: '',
  }
  try {
    return { ...defaults, ...JSON.parse(readFileSync(FILE, 'utf8')) }
  } catch {
    return defaults
  }
}

export function movePreferences(p: Preferences): void {
  if (app.isPackaged && process.platform === 'win32')
    app.setLoginItemSettings({ openAtLogin: false, name: 'electron.app.Ritual Overlay' })
  savePreferences(p)
}

export function savePreferences(p: Preferences): void {
  writeFileSync(FILE, JSON.stringify(p, null, 2))
  if (app.isPackaged)
    app.setLoginItemSettings({ openAtLogin: p.launchAtLogin, args: ['--hidden'] })
}
