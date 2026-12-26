import { net } from 'electron'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import type { CatalogItem, IconLibrary, Prices } from '../shared/types'
import { ICON_DIR, PRICES_FILE } from './paths'

interface Manifest {
  league: string
  updated: string
  icons: { names: string[]; file: string; kind: string }[]
}

async function readJson<T>(path: string): Promise<T | null> {
  try {
    return JSON.parse(await readFile(path, 'utf8'))
  } catch {
    return null
  }
}

const manifest = () => readJson<Manifest>(join(ICON_DIR, 'manifest.json'))

export async function iconLibrary(): Promise<IconLibrary | null> {
  const m = await manifest()
  return m && { count: m.icons.length, league: m.league, updated: m.updated }
}

export async function catalog(): Promise<CatalogItem[]> {
  const m = await manifest()
  const prices = await readJson<{ prices: Record<string, { div: number }> }>(PRICES_FILE)
  const items = new Map<string, CatalogItem>()
  for (const icon of m?.icons ?? [])
    for (const name of icon.names)
      items.set(name, { name, icon: icon.file, unique: icon.kind === 'unique', div: prices?.prices[name]?.div ?? null })
  return [...items.values()].sort((a, b) => (b.div ?? 0) - (a.div ?? 0))
}

export async function cachedPrices(): Promise<Prices | null> {
  const p = await readJson<Omit<Prices, 'count'> & { prices: object }>(PRICES_FILE)
  return p && { count: Object.keys(p.prices).length, league: p.league, updated: p.updated, rates: p.rates }
}

export async function leagues(): Promise<string[]> {
  try {
    const res = await net.fetch('https://poe.ninja/poe2/api/economy/leagues', {
      headers: { 'User-Agent': 'poe2-lantern (+https://github.com/clockwiz3/poe2-lantern)' },
    })
    const list = (await res.json()) as { id: string }[]
    return list.map((l) => l.id)
  } catch {
    return []
  }
}
