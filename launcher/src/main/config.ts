import { parseDocument } from 'yaml'
import type { Currency, OverlayConfig, Unit } from '../shared/types'

const UNITS: Record<string, Unit> = {
  div: 'div', divine: 'div', d: 'div',
  ex: 'ex', exalted: 'ex', exalt: 'ex',
  c: 'chaos', chaos: 'chaos',
}

export function parseAmount(value: unknown): { threshold: number; unit: Unit } {
  const [num, unit = 'div'] = String(value).trim().toLowerCase().split(/\s+/)
  const threshold = Number(num)
  return Number.isFinite(threshold) && UNITS[unit]
    ? { threshold, unit: UNITS[unit] }
    : { threshold: 10, unit: 'chaos' }
}

const currency = (v: unknown): Currency => (['div', 'ex', 'chaos'].includes(v as string) ? (v as Currency) : 'auto')

const strings = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : [])

export function readConfig(yaml: string): OverlayConfig {
  const raw = parseDocument(yaml).toJS() ?? {}
  const th = raw.thresholds ?? {}
  return {
    ...parseAmount(th.highlight ?? th.highlight_div ?? '10 chaos'),
    league: String(raw.league ?? 'auto'),
    currency: currency(raw.show_currency),
    watch: strings(raw.watch),
    ignore: strings(raw.ignore),
    showDeferred: raw.show_deferred === true,
    showInScreenshots: raw.show_in_screenshots === true,
    refreshMinutes: Number(raw.refresh_minutes ?? 30),
    expedition: raw.expedition?.enabled !== false,
    rumours: raw.expedition?.rumours !== false,
    expeditionCurrency: currency(raw.expedition?.show_currency),
  }
}

export function writeConfig(yaml: string, c: OverlayConfig): string {
  const doc = parseDocument(yaml)
  if (doc.errors.length) throw new Error(doc.errors[0].message)
  const set = (path: string[], value: unknown) => {
    const old = doc.getIn(path)
    const oldJs = old && typeof old === 'object' && 'toJSON' in old ? (old as any).toJSON() : old
    if (JSON.stringify(oldJs) !== JSON.stringify(value)) doc.setIn(path, value)
  }
  set(['league'], c.league)
  set(['refresh_minutes'], c.refreshMinutes)
  set(['thresholds', 'highlight'], `${c.threshold} ${c.unit}`)
  doc.deleteIn(['thresholds', 'highlight_div'])
  set(['show_currency'], c.currency)
  set(['watch'], c.watch)
  set(['ignore'], c.ignore)
  set(['show_deferred'], c.showDeferred)
  set(['show_in_screenshots'], c.showInScreenshots)
  if (!doc.get('expedition')) doc.delete('expedition')
  set(['expedition', 'enabled'], c.expedition)
  set(['expedition', 'rumours'], c.rumours)
  set(['expedition', 'show_currency'], c.expeditionCurrency)
  const backend = doc.get('capture_backend')
  if (c.showInScreenshots && backend && backend !== 'window') set(['capture_backend'], 'auto')
  return doc.toString({ lineWidth: 0, flowCollectionPadding: false })
}
