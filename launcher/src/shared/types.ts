export type Phase =
  | 'stopped'
  | 'icons'
  | 'starting'
  | 'waiting'
  | 'watching'
  | 'open'
  | 'error'

export type Reason = 'threshold' | 'always' | 'below' | 'deferred' | 'ignored' | 'unpriced' | 'best'

export interface RollItem {
  name: string
  div: number | null
  label: string | null
  highlighted: boolean
  reason: Reason
}

export interface Roll {
  items: RollItem[]
  unknown: number
  ms: number
}

export interface Combination {
  name: string | null
  item: string | null
  runes: (string | null)[]
  div: number | null
  label: string | null
  best: boolean
}

export interface CombinationList {
  rows: Combination[]
  ms: number
}

export interface Prices {
  count: number
  league: string
  updated: number
  rates: Record<string, number>
}

export type RouteRole = 'maybe' | 'must' | 'first' | 'last' | 'avoid' | 'skip'

export type Point = [number, number]

export interface RouteMark {
  x: number
  y: number
  role: RouteRole
}

export interface RouteMap {
  id: number
  at: number
  fresh: boolean
  width: number
  height: number
  zoom: number
  remnants: Point[]
  start: Point | null
  charges: Point[]
}

export interface RouteRequest {
  id: number
  at: number
  request: number
  remnants: RouteMark[]
  start: Point | null
  charges: Point[]
  walls: Point[][]
  total: number
  range: number | null
  radius: number
}

export type RouteProblem = 'start' | 'walls' | 'blocked' | 'order' | 'charges'

export interface RoutePlan {
  request: number
  problem: RouteProblem | null
  range?: number
  measured?: boolean
  blast?: number
  placed?: Point[]
  legs?: Point[][]
  points?: Point[]
  hit?: number[]
  blocked?: number[]
  needed?: number | null
  left?: number
}

export interface RouteState {
  map: RouteMap | null
  plan: RoutePlan | null
  error: 'game' | 'map' | 'crash' | null
  keyTaken: boolean
}

export type VisitKind = 'map' | 'safe' | 'other'

export interface Visit {
  start: number
  end: number | null
  kind: VisitKind
  run: number | null
}

export interface Session {
  start: number
  last: number
  runs: { name: string; level: number }[]
  visits: Visit[]
  deaths: { time: number; run: number | null }[] | null
}

export interface SessionState {
  status: 'off' | 'missing' | 'reading' | 'ready'
  session: Session | null
}

export interface GoldCheck {
  time: number
  amount: number
}

export interface TabCheck {
  time: number
  items: Record<string, number>
  unread: string[]
}

export interface WealthState {
  gold: GoldCheck[]
  currency: TabCheck[]
}

export interface EngineState {
  phase: Phase
  error: { kind: string; message: string } | null
  game: { width: number; height: number } | null
  prices: Prices | null
  pricesError: string | null
  pricesLoading: boolean
  iconProgress: { done: number; total: number } | null
  combinationsOpen: boolean
  route: RouteState
}

export type RollReason = 'opened' | 'reroll' | 'change' | 'prices'

export type LogEntry = { id: number; time: number } & LogData
export type LogData =
  | { kind: 'start'; threshold: string }
  | { kind: 'stop' }
  | { kind: 'ready'; icons: number }
  | { kind: 'game'; found: boolean; width?: number; height?: number }
  | { kind: 'prices'; cached: boolean; count: number; league: string; exalted: number }
  | { kind: 'pricesError'; message: string }
  | { kind: 'icons'; total: number; added: number; failed: number }
  | ({ kind: 'roll'; reason: RollReason } & Roll)
  | { kind: 'closed' }
  | ({ kind: 'combinations'; reason: 'opened' | 'scroll' | 'prices' } & CombinationList)
  | { kind: 'route'; remnants: number; charges: number }
  | { kind: 'gold'; amount: number }
  | { kind: 'stash'; items: number; unread: number }
  | { kind: 'error'; message: string }
  | { kind: 'text'; message: string }

export type EngineEvent =
  | { event: 'log'; text: string }
  | { event: 'ready'; icons: number }
  | { event: 'game'; found: boolean; width?: number; height?: number }
  | ({ event: 'prices'; cached: boolean } & Prices)
  | { event: 'prices_loading' }
  | { event: 'prices_error'; message: string }
  | ({ event: 'roll'; reason: RollReason } & Roll)
  | { event: 'closed' }
  | ({ event: 'combinations'; reason: 'opened' | 'scroll' | 'prices' } & CombinationList)
  | { event: 'combinations_closed' }
  | ({ event: 'route_map' } & RouteMap)
  | ({ event: 'route_plan' } & RoutePlan)
  | { event: 'route_error'; kind: 'game' | 'map' | 'crash'; message?: string }
  | { event: 'gold'; amount: number }
  | { event: 'stash'; tab: 'currency'; items: Record<string, number>; unread: string[]; unknown: number }
  | { event: 'icons_progress'; done: number; total: number; failed: number }
  | { event: 'icons_done'; total: number; new: number; failed: number; league: string }
  | { event: 'error'; kind: string; message: string }

export type Unit = 'chaos' | 'ex' | 'div'

export type Currency = 'auto' | 'div' | 'ex' | 'chaos'

export interface OverlayConfig {
  threshold: number
  unit: Unit
  league: string
  currency: Currency
  watch: string[]
  ignore: string[]
  showDeferred: boolean
  showInScreenshots: boolean
  refreshMinutes: number
  expedition: boolean
  rumours: boolean
  expeditionCurrency: Currency
}

export interface Preferences {
  language: 'ru' | 'en'
  startOverlay: boolean
  launchAtLogin: boolean
  closeToTray: boolean
  routeKey: string
  routeCharges: number
  routeRadius: number
  sessionStats: boolean
  wealth: boolean
  gameLog: string
}

export interface IconLibrary {
  count: number
  league: string
  updated: string
}

export interface CatalogItem {
  name: string
  div: number | null
  icon: string | null
  unique: boolean
}

export type UpdateState =
  | { status: 'idle' | 'checking' | 'latest' }
  | { status: 'available'; version: string }
  | { status: 'downloading'; version: string; percent: number }
  | { status: 'ready'; version: string }
  | { status: 'error'; message: string }

export interface Api {
  getState(): Promise<EngineState>
  onState(cb: (s: EngineState) => void): void
  getLog(): Promise<LogEntry[]>
  onLog(cb: (entry: LogEntry) => void): void
  start(): Promise<void>
  stop(): Promise<void>
  refreshPrices(): Promise<void>
  updateIcons(): Promise<void>
  getConfig(): Promise<OverlayConfig>
  saveConfig(c: OverlayConfig): Promise<void>
  getPreferences(): Promise<Preferences>
  savePreferences(p: Preferences): Promise<void>
  getIconLibrary(): Promise<IconLibrary | null>
  getCatalog(): Promise<CatalogItem[]>
  getLeagues(): Promise<string[]>
  getVersion(): Promise<string>
  getUpdate(): Promise<UpdateState>
  onUpdate(cb: (s: UpdateState) => void): void
  checkUpdate(): Promise<void>
  downloadUpdate(): Promise<void>
  installUpdate(): Promise<void>
  getRoute(): Promise<RouteRequest | null>
  planRoute(r: RouteRequest): Promise<void>
  resetRoute(): Promise<void>
  onPage(cb: (page: 'route') => void): void
  getPage(): Promise<'route' | null>
  getSession(): Promise<SessionState>
  onSession(cb: (s: SessionState) => void): void
  pickGameLog(): Promise<string | null>
  getWealth(): Promise<WealthState>
  onWealth(cb: (s: WealthState) => void): void
  open(target: 'config' | 'folder' | 'github'): Promise<void>
}
