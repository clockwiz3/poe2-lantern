import { contextBridge, ipcRenderer } from 'electron'
import type { Api } from '../shared/types'

const call = (channel: string) => (...args: unknown[]) => ipcRenderer.invoke(channel, ...args)

const api: Api = {
  getState: call('state:get'),
  onState: (cb) => void ipcRenderer.on('state', (_e, s) => cb(s)),
  getLog: call('log:get'),
  onLog: (cb) => void ipcRenderer.on('log', (_e, entry) => cb(entry)),
  start: call('overlay:start'),
  stop: call('overlay:stop'),
  refreshPrices: call('prices:refresh'),
  updateIcons: call('icons:update'),
  getConfig: call('config:get'),
  saveConfig: call('config:save'),
  getPreferences: call('prefs:get'),
  savePreferences: call('prefs:save'),
  getIconLibrary: call('icons:info'),
  getCatalog: call('catalog:get'),
  getLeagues: call('leagues:get'),
  getVersion: call('version:get'),
  getUpdate: call('update:get'),
  onUpdate: (cb) => void ipcRenderer.on('update', (_e, s) => cb(s)),
  checkUpdate: call('update:check'),
  downloadUpdate: call('update:download'),
  installUpdate: call('update:install'),
  getRoute: call('route:get'),
  planRoute: call('route:plan'),
  resetRoute: call('route:reset'),
  onPage: (cb) => void ipcRenderer.on('page', (_e, page) => cb(page)),
  getPage: call('page:get'),
  getSession: call('session:get'),
  onSession: (cb) => void ipcRenderer.on('session', (_e, s) => cb(s)),
  getWealth: call('wealth:get'),
  onWealth: (cb) => void ipcRenderer.on('wealth', (_e, s) => cb(s)),
  pickGameLog: call('session:pick'),
  open: call('open'),
}

contextBridge.exposeInMainWorld('ritual', api)
