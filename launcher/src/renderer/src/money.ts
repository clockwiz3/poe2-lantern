import type { Currency, Unit } from '../../shared/types'

export function toDiv(amount: number, unit: Unit, rates: Record<string, number>): number | null {
  if (unit === 'div') return amount
  const rate = rates[unit === 'ex' ? 'exalted' : 'chaos']
  return rate ? amount / rate : null
}

const round = (n: number) => (n >= 10 ? n.toFixed(0) : n >= 1 ? n.toFixed(1) : String(Number(n.toPrecision(2))))

export function priceLabel(div: number, mode: Currency, rates: Record<string, number>): string {
  const size = Math.abs(div)
  const unit = mode !== 'auto' ? mode : size >= 1 || !rates.exalted ? 'div' : 'ex'
  const rate = unit === 'div' ? 1 : rates[unit === 'ex' ? 'exalted' : 'chaos']
  if (!rate) return `${round(size)} div`
  return `${size ? round(size * rate) : 0} ${unit}`
}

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
