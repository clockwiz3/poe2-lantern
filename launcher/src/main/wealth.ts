import { EventEmitter } from 'node:events'
import { mkdirSync, readFileSync, writeFile } from 'node:fs'
import { dirname } from 'node:path'
import type { EngineEvent, WealthState } from '../shared/types'
import { addGold, addTab } from '../shared/wealth'

export class Wealth extends EventEmitter {
  state: WealthState = { gold: [], currency: [] }

  constructor(private file: string, private sessionStart: () => number | null) {
    super()
    try {
      const { gold, currency } = JSON.parse(readFileSync(file, 'utf8'))
      if (Array.isArray(gold) && Array.isArray(currency)) this.state = { gold, currency }
    } catch {
      return
    }
  }

  add(e: Extract<EngineEvent, { event: 'gold' | 'stash' }>): void {
    const time = Date.now()
    const start = this.sessionStart()
    this.state =
      e.event === 'gold'
        ? addGold(this.state, { time, amount: e.amount }, start)
        : addTab(this.state, { time, items: e.items, unread: e.unread }, start)
    this.emit('state', this.state)
    mkdirSync(dirname(this.file), { recursive: true })
    writeFile(this.file, JSON.stringify(this.state), () => {})
  }
}
