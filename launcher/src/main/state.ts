import type { EngineEvent, EngineState, LogData } from '../shared/types'

export const initialState = (): EngineState => ({
  phase: 'stopped',
  error: null,
  game: null,
  prices: null,
  pricesError: null,
  pricesLoading: false,
  iconProgress: null,
  roll: null,
  rolls: 0,
  combinations: null,
  combinationsOpen: false,
  route: { map: null, plan: null, error: null, keyTaken: false },
})

export function reduce(s: EngineState, e: EngineEvent): EngineState {
  switch (e.event) {
    case 'ready':
      return s.phase === 'starting' ? { ...s, phase: 'waiting' } : s
    case 'game':
      return e.found
        ? { ...s, phase: 'watching', game: { width: e.width ?? 0, height: e.height ?? 0 } }
        : { ...s, phase: 'waiting', game: null, combinationsOpen: false }
    case 'prices':
      return {
        ...s,
        prices: { count: e.count, league: e.league, updated: e.updated, rates: e.rates },
        pricesError: null,
        pricesLoading: e.cached && s.pricesLoading,
      }
    case 'prices_error':
      return { ...s, pricesError: e.message, pricesLoading: false }
    case 'prices_loading':
      return { ...s, pricesLoading: true }
    case 'roll': {
      const isNewRoll = e.reason === 'opened' || e.reason === 'reroll'
      return {
        ...s,
        phase: 'open',
        roll: { items: e.items, unknown: e.unknown, ms: e.ms },
        rolls: s.rolls + (isNewRoll ? 1 : 0),
      }
    }
    case 'closed':
      return { ...s, phase: 'watching' }
    case 'combinations':
      return { ...s, combinations: { rows: e.rows, ms: e.ms }, combinationsOpen: true }
    case 'combinations_closed':
      return { ...s, combinationsOpen: false }
    case 'route_map': {
      const { event: _, ...map } = e
      return { ...s, route: { ...s.route, map, plan: map.fresh ? null : s.route.plan, error: null } }
    }
    case 'route_plan': {
      const { event: _, ...plan } = e
      return { ...s, route: { ...s.route, plan } }
    }
    case 'route_error':
      return { ...s, route: { ...s.route, error: e.kind } }
    case 'icons_progress':
      return { ...s, iconProgress: { done: e.done, total: e.total } }
    case 'error':
      return { ...s, error: { kind: e.kind, message: e.message } }
    default:
      return s
  }
}

export function toLog(e: EngineEvent): LogData | null {
  switch (e.event) {
    case 'log':
      return { kind: 'text', message: e.text }
    case 'ready':
      return { kind: 'ready', icons: e.icons }
    case 'game':
      return { kind: 'game', found: e.found, width: e.width, height: e.height }
    case 'prices':
      return { kind: 'prices', cached: e.cached, count: e.count, league: e.league, exalted: e.rates.exalted ?? 0 }
    case 'prices_error':
      return { kind: 'pricesError', message: e.message }
    case 'icons_done':
      return { kind: 'icons', total: e.total, added: e.new, failed: e.failed }
    case 'roll':
      return { kind: 'roll', reason: e.reason, items: e.items, unknown: e.unknown, ms: e.ms }
    case 'closed':
      return { kind: 'closed' }
    case 'combinations':
      return { kind: 'combinations', reason: e.reason, rows: e.rows, ms: e.ms }
    case 'route_map':
      return { kind: 'route', remnants: e.remnants.length, charges: e.charges.length }
    case 'route_error':
      return e.kind === 'crash' ? { kind: 'error', message: e.message ?? '' } : null
    case 'error':
      return { kind: 'error', message: e.message }
    default:
      return null
  }
}

export function lineSplitter(onLine: (line: string) => void): (chunk: string) => void {
  let rest = ''
  return (chunk) => {
    const parts = (rest + chunk).split(/\r?\n/)
    rest = parts.pop() ?? ''
    for (const p of parts) if (p) onLine(p)
  }
}
