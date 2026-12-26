import type { Unit } from '../../shared/types'

export function toDiv(amount: number, unit: Unit, rates: Record<string, number>): number | null {
  if (unit === 'div') return amount
  const rate = rates[unit === 'ex' ? 'exalted' : 'chaos']
  return rate ? amount / rate : null
}

const round = (n: number) => (n >= 10 ? n.toFixed(0) : n >= 1 ? n.toFixed(1) : String(Number(n.toPrecision(2))))

export function inOtherUnits(amount: number, unit: Unit, rates: Record<string, number>): string[] | null {
  const div = toDiv(amount, unit, rates)
  if (div === null || !rates.exalted || !rates.chaos) return null
  const all: Record<Unit, string> = {
    div: `${round(div)} div`,
    ex: `${round(div * rates.exalted)} ex`,
    chaos: `${round(div * rates.chaos)} chaos`,
  }
  return (['div', 'ex', 'chaos'] as Unit[]).filter((u) => u !== unit).map((u) => all[u])
}
