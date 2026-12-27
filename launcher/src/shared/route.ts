import type { Point, RouteMap, RouteRequest, RouteRole } from './types'

export type RouteMarks = Omit<RouteRequest, 'request' | 'total' | 'radius'>

export function marksFor(map: RouteMap, last: RouteMarks | null): RouteMarks {
  if (last?.id !== map.id)
    return {
      id: map.id,
      at: map.at,
      remnants: map.remnants.map(([x, y]) => ({ x, y, role: 'maybe' })),
      start: map.start,
      charges: map.charges,
      walls: [],
      range: null,
    }
  if (last.at === map.at) return last
  return { ...last, at: map.at, start: last.start ?? map.start, charges: map.charges }
}

export function setRole(marks: RouteMarks, index: number, role: RouteRole): RouteMarks {
  const single = role === 'first' || role === 'last'
  return {
    ...marks,
    remnants: marks.remnants.map((m, i) => {
      if (i === index) return { ...m, role }
      return single && m.role === role ? { ...m, role: 'must' } : m
    }),
  }
}

export interface Box {
  x: number
  y: number
  w: number
  h: number
}

export function startBox(map: RouteMap): Box {
  const points: Point[] = [...map.remnants, ...map.charges, ...(map.start ? [map.start] : [])]
  if (points.length < 2) return { x: 0, y: 0, w: map.width, h: map.height }
  const pad = 130 * map.zoom
  const xs = points.map((p) => p[0])
  const ys = points.map((p) => p[1])
  const x = Math.max(0, Math.min(...xs) - pad)
  const y = Math.max(0, Math.min(...ys) - pad)
  return {
    x, y,
    w: Math.min(map.width, Math.max(...xs) + pad) - x,
    h: Math.min(map.height, Math.max(...ys) + pad) - y,
  }
}

export function zoomBox(box: Box, at: Point, by: number, map: RouteMap): Box {
  const w = Math.min(map.width * 1.5, Math.max(200, box.w * by))
  const k = w / box.w
  return { x: at[0] - (at[0] - box.x) * k, y: at[1] - (at[1] - box.y) * k, w, h: box.h * k }
}

export function acceleratorFor(e: Pick<KeyboardEvent, 'code' | 'ctrlKey' | 'altKey' | 'shiftKey'>): string | null {
  const key = /^F\d{1,2}$/.test(e.code) ? e.code : (/^(?:Key([A-Z])|Digit(\d))$/.exec(e.code)?.slice(1).find(Boolean) ?? null)
  if (!key) return null
  const held = [e.ctrlKey && 'Ctrl', e.altKey && 'Alt', e.shiftKey && 'Shift'].filter(Boolean)
  if (key.length === 1 && !e.ctrlKey && !e.altKey) return null
  return [...held, key].join('+')
}
