import { expect, test } from 'vitest'
import { initialState, reduce } from '../src/main/state'
import { acceleratorFor, marksFor, setRole, startBox, zoomBox } from '../src/shared/route'
import type { RouteMap } from '../src/shared/types'

const map = (more: Partial<RouteMap> = {}): RouteMap => ({
  id: 1, at: 1, fresh: true, width: 2560, height: 1440, zoom: 1,
  remnants: [[1000, 500], [1200, 600]], start: [900, 700], charges: [], ...more,
})

test('a new map starts with fresh marks', () => {
  const old = setRole(marksFor(map(), null), 0, 'first')
  expect(marksFor(map({ id: 2 }), old).remnants.map((m) => m.role)).toEqual(['maybe', 'maybe'])
})

test('a second picture of the same map keeps the marks and brings the explosives', () => {
  const old = setRole(marksFor(map({ start: null }), null), 1, 'last')
  const next = marksFor(map({ at: 2, fresh: false, charges: [[950, 650]] }), old)
  expect(next.remnants[1].role).toBe('last')
  expect(next.charges).toEqual([[950, 650]])
  expect(next.start).toEqual([900, 700])
  expect(marksFor(map({ at: 2 }), next)).toBe(next)
})

test('only one remnant can be the first', () => {
  const marks = setRole(setRole(marksFor(map(), null), 0, 'first'), 1, 'first')
  expect(marks.remnants.map((m) => m.role)).toEqual(['must', 'first'])
})

test('the view starts at the icons and zooms around the cursor', () => {
  expect(startBox(map())).toEqual({ x: 770, y: 370, w: 560, h: 460 })
  const near = zoomBox({ x: 0, y: 0, w: 1000, h: 500 }, [500, 250], 0.5, map())
  expect(near).toEqual({ x: 250, y: 125, w: 500, h: 250 })
})

test('snapshot keys', () => {
  const press = (code: string, held: object = {}) =>
    acceleratorFor({ code, ctrlKey: false, altKey: false, shiftKey: false, ...held })
  expect(press('F7')).toBe('F7')
  expect(press('KeyM', { ctrlKey: true, shiftKey: true })).toBe('Ctrl+Shift+M')
  expect(press('KeyM')).toBeNull()
  expect(press('ShiftLeft', { shiftKey: true })).toBeNull()
})

test('a new map clears the old plan, a repeated one keeps it until the next answer', () => {
  let s = reduce(initialState(), { event: 'route_map', ...map() })
  s = reduce(s, { event: 'route_plan', request: 1, problem: null })
  s = reduce(s, { event: 'route_error', kind: 'game' })
  expect([s.route.plan?.request, s.route.error]).toEqual([1, 'game'])
  s = reduce(s, { event: 'route_map', ...map({ at: 2, fresh: false }) })
  expect([s.route.plan?.request, s.route.error]).toEqual([1, null])
  s = reduce(s, { event: 'route_map', ...map({ id: 3 }) })
  expect(s.route.plan).toBeNull()
})
