import { ref, shallowReactive, shallowRef } from 'vue'
import type { CatalogItem, EngineState, IconLibrary, LogEntry, OverlayConfig, Preferences, SessionState, UpdateState, WealthState } from '../../shared/types'

const api = window.ritual

export const engine = shallowRef<EngineState>(null!)
export const config = ref<OverlayConfig>(null!)
export const prefs = ref<Preferences>(null!)
export const library = shallowRef<IconLibrary | null>(null)
export const catalog = shallowRef<CatalogItem[]>([])
export const icons = shallowRef(new Map<string, string>())
export const uniques = shallowRef(new Set<string>())
export const log = shallowReactive<LogEntry[]>([])
export const session = shallowRef<SessionState>({ status: 'reading', session: null })
export const wealth = shallowRef<WealthState>({ gold: [], currency: [] })
export const divs = shallowRef(new Map<string, number>())
export const update = shallowRef<UpdateState>({ status: 'idle' })
export const module = ref<'ritual' | 'expedition'>('ritual')
export type Tab = 'home' | 'route' | 'settings' | 'log'
export const tab = ref<Tab>('home')
export const now = ref(Date.now())

async function loadLibrary(): Promise<void> {
  library.value = await api.getIconLibrary()
  catalog.value = await api.getCatalog()
  icons.value = new Map(catalog.value.filter((c) => c.icon).map((c) => [c.name, `item-icon://icons/${c.icon}`]))
  divs.value = new Map(catalog.value.map((c) => [c.name, c.div ?? 0]))
  uniques.value = new Set(catalog.value.filter((c) => c.unique).map((c) => c.name))
}

function showPage(page: 'route'): void {
  module.value = 'expedition'
  tab.value = page
}

export async function initStore(): Promise<void> {
  api.onState((s) => {
    const before = engine.value
    engine.value = s
    if ((before?.phase === 'icons' && s.phase !== 'icons') || before?.prices?.updated !== s.prices?.updated)
      void loadLibrary()
  })
  api.onLog((entry) => {
    log.push(entry)
    if (log.length > 500) log.shift()
  })
  api.onUpdate((s) => (update.value = s))
  api.onPage(showPage)
  api.onSession((s) => {
    session.value = s
    now.value = Date.now()
  })
  api.onWealth((s) => (wealth.value = s))
  engine.value = await api.getState()
  update.value = await api.getUpdate()
  session.value = await api.getSession()
  wealth.value = await api.getWealth()
  config.value = await api.getConfig()
  prefs.value = await api.getPreferences()
  log.push(...(await api.getLog()))
  const page = await api.getPage()
  if (page) showPage(page)
  await loadLibrary()
  setInterval(() => (now.value = Date.now()), 30_000)
}

export async function reloadConfig(): Promise<OverlayConfig> {
  return (config.value = await api.getConfig())
}

export async function saveConfig(c: OverlayConfig): Promise<void> {
  await api.saveConfig(c)
  await reloadConfig()
}

export function itemClass(name: string): string {
  if (uniques.value.has(name)) return 'ln-unique'
  return name.startsWith('Omen ') ? 'ln-omen' : ''
}

export async function savePrefs(p: Partial<Preferences>): Promise<void> {
  prefs.value = { ...prefs.value, ...p }
  await api.savePreferences({ ...prefs.value })
}

export async function pickGameLog(): Promise<void> {
  const gameLog = await api.pickGameLog()
  if (gameLog) await savePrefs({ gameLog })
}
