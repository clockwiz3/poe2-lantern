<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { marksFor, setRole, startBox, zoomBox, type Box, type RouteMarks } from '../../../shared/route'
import type { Point, RouteRole } from '../../../shared/types'
import { t } from '../i18n'
import { engine, prefs, savePrefs } from '../store'

defineEmits<{ settings: [] }>()

const api = window.ritual
const TILT = 0.804
const roles: RouteRole[] = ['maybe', 'must', 'first', 'last', 'avoid', 'skip']

const marks = shallowRef<RouteMarks | null>(null)
const box = ref<Box>({ x: 0, y: 0, w: 1, h: 1 })
const request = ref(0)
const drawing = ref(false)
const stroke = ref<Point[]>([])
const menu = shallowRef<{ left: number; top: number; at: Point; mark: number; charge: number } | null>(null)
const canvas = ref<SVGSVGElement>()

const w = computed(() => t.value.route)
const route = computed(() => engine.value.route)
const map = computed(() => route.value.map)
const plan = computed(() => (route.value.plan?.request === request.value ? route.value.plan : null))
const shown = computed(() => (marks.value ? (plan.value ?? route.value.plan) : null))
const counting = computed(() => marks.value !== null && plan.value === null)
const key = computed(() => prefs.value.routeKey)
const picture = computed(() => map.value && `item-icon://route/${map.value.id}`)
const active = computed(() => engine.value.phase !== 'stopped' && engine.value.phase !== 'error')
const zoom = computed(() => map.value?.zoom ?? 1)
const hit = computed(() => new Set(shown.value?.hit ?? []))
const wanted = computed(() => marks.value?.remnants.filter((m) => m.role !== 'skip' && m.role !== 'avoid').length ?? 0)
const line = (points: Point[]) => points.map((p) => p.join(',')).join(' ')

const status = computed(() => {
  if (!key.value) return w.value.noKey
  if (route.value.keyTaken) return w.value.keyTaken(key.value)
  if (!active.value) return w.value.off
  if (!engine.value.game && !map.value) return w.value.waiting
  return map.value ? null : w.value.intro(key.value)
})

const problem = computed(() => {
  const p = plan.value
  if (!p?.problem) return null
  return p.problem === 'charges' ? w.value.short(p.needed ?? 0, p.left ?? 0) : w.value.problem[p.problem]
})

let ready = false
onMounted(async () => {
  const last = await api.getRoute()
  if (last) {
    const { request: _, total: __, radius: ___, ...rest } = last
    marks.value = rest
    request.value = last.request
  }
  ready = true
  takeMap()
})

function takeMap() {
  if (!ready) return
  const m = map.value
  if (!m) {
    marks.value = null
    return
  }
  const next = marksFor(m, marks.value)
  if (!marks.value || marks.value.id !== m.id || box.value.w === 1) box.value = startBox(m)
  menu.value = null
  if (next !== marks.value) change(next)
}
watch(map, takeMap)

let timer = 0
function change(next: RouteMarks) {
  marks.value = next
  menu.value = null
  request.value++
  clearTimeout(timer)
  timer = window.setTimeout(send, 150)
}
function send() {
  if (!marks.value) return
  void api.planRoute(JSON.parse(JSON.stringify({
    ...marks.value, request: request.value, total: prefs.value.routeCharges, radius: prefs.value.routeRadius,
  })))
}
onUnmounted(() => {
  if (!timer) return
  clearTimeout(timer)
  send()
})

function setTotal(e: Event) {
  const input = e.target as HTMLInputElement
  const n = Math.round(Number(input.value))
  if (!(n >= 1 && n <= 40)) {
    input.value = String(prefs.value.routeCharges)
    return
  }
  void savePrefs({ routeCharges: n })
  if (marks.value) change({ ...marks.value })
}

function place(e: { clientX: number; clientY: number }): Point {
  const at = new DOMPoint(e.clientX, e.clientY).matrixTransform(canvas.value!.getScreenCTM()!.inverse())
  return [Math.round(at.x * 10) / 10, Math.round(at.y * 10) / 10]
}

let grabbed: { x: number; y: number; box: Box; moved: boolean } | null = null

function down(e: PointerEvent) {
  if (e.button !== 0) return
  canvas.value!.setPointerCapture(e.pointerId)
  grabbed = { x: e.clientX, y: e.clientY, box: { ...box.value }, moved: false }
  if (drawing.value) stroke.value = [place(e)]
}

function move(e: PointerEvent) {
  if (!grabbed) return
  if (Math.hypot(e.clientX - grabbed.x, e.clientY - grabbed.y) > 4) grabbed.moved = true
  if (!grabbed.moved) return
  if (drawing.value) {
    stroke.value = [...stroke.value, place(e)]
    return
  }
  const scale = canvas.value!.getScreenCTM()!.a
  box.value = {
    ...grabbed.box,
    x: grabbed.box.x - (e.clientX - grabbed.x) / scale,
    y: grabbed.box.y - (e.clientY - grabbed.y) / scale,
  }
  menu.value = null
}

function up(e: PointerEvent) {
  const click = grabbed && !grabbed.moved
  grabbed = null
  if (drawing.value) {
    if (stroke.value.length > 1 && marks.value) {
      change({ ...marks.value, walls: [...marks.value.walls, stroke.value] })
      drawing.value = false
    }
    stroke.value = []
    return
  }
  if (click) openMenu(e)
}

function nearest(points: Point[], at: Point): number {
  let best = -1
  let least = 20 * zoom.value
  points.forEach((p, i) => {
    const far = Math.hypot(p[0] - at[0], p[1] - at[1])
    if (far < least) [best, least] = [i, far]
  })
  return best
}

function openMenu(e: PointerEvent) {
  if (!marks.value) return
  if (menu.value) {
    menu.value = null
    return
  }
  const at = place(e)
  const mark = nearest(marks.value.remnants.map((m) => [m.x, m.y]), at)
  const charge = mark < 0 ? nearest(marks.value.charges, at) : -1
  const area = canvas.value!.getBoundingClientRect()
  const high = mark < 0 ? 150 : 260
  menu.value = {
    at, mark, charge,
    left: Math.max(8, Math.min(e.clientX - area.left + 12, area.width - 240)),
    top: Math.max(8, Math.min(e.clientY - area.top + 12, area.height - high)),
  }
}

function wheel(e: WheelEvent) {
  if (!map.value) return
  menu.value = null
  box.value = zoomBox(box.value, place(e), e.deltaY > 0 ? 1.2 : 1 / 1.2, map.value)
}

const pick = (role: RouteRole) => change(setRole(marks.value!, menu.value!.mark, role))
const addRemnant = () => {
  const [x, y] = menu.value!.at
  change({ ...marks.value!, remnants: [...marks.value!.remnants, { x, y, role: 'must' }] })
}
const setStart = () => change({ ...marks.value!, start: menu.value!.at })
const addCharge = () => change({ ...marks.value!, charges: [...marks.value!.charges, menu.value!.at] })
const removeCharge = () => {
  const gone = menu.value!.charge
  change({ ...marks.value!, charges: marks.value!.charges.filter((_, i) => i !== gone) })
}
const undoWall = () => change({ ...marks.value!, walls: marks.value!.walls.slice(0, -1) })
</script>

<template>
  <section class="ln-view">
    <aside class="ln-status">
      <h1 class="ln-title">{{ w.title }}</h1>
      <p v-if="route.error" class="failed" role="alert">{{ w.error[route.error] }}</p>
      <p v-if="status" class="ln-muted">
        {{ status }}
        <button v-if="!key || route.keyTaken" class="ln-link" @click="$emit('settings')">{{ t.tabs.settings }}</button>
      </p>
      <p v-if="!map" class="ln-muted">{{ w.bright }}</p>
      <template v-if="map && marks">
        <div class="result" aria-live="polite">
          <p v-if="counting" class="ln-muted loading"><i class="spinner" />{{ w.counting }}</p>
          <p v-else-if="problem" class="failed">{{ problem }}</p>
          <template v-else-if="plan">
            <p class="takes">{{ w.takes(plan.hit!.length, wanted) }}</p>
            <p class="ln-muted">{{ w.uses(plan.points!.length, plan.left! - plan.points!.length) }}</p>
          </template>
        </div>
        <dl class="ln-params">
          <div>
            <dt><label for="total">{{ w.total }}</label></dt>
            <dd><input id="total" class="ln-field total" type="number" min="1" max="40" :value="prefs.routeCharges" @change="setTotal" /></dd>
          </div>
          <div v-if="marks.charges.length"><dt>{{ w.placed }}</dt><dd>{{ marks.charges.length }}</dd></div>
          <div v-if="shown?.range">
            <dt>{{ w.range }}</dt>
            <dd>{{ shown.measured ? w.rangeMeasured : w.rangeGuess }}</dd>
          </div>
        </dl>
        <p v-if="key" class="ln-muted">{{ marks.charges.length ? w.again(key) : w.first(key) }}</p>
        <p class="ln-muted">{{ w.hint }}</p>
        <div class="tools">
          <button class="ln-link" :aria-pressed="drawing" @click="drawing = !drawing">{{ drawing ? w.drawing : w.drawWall }}</button>
          <button v-if="marks.walls.length" class="ln-link" @click="undoWall">{{ w.undoWall }}</button>
          <button class="ln-link" @click="api.resetRoute()">{{ w.reset }}</button>
        </div>
      </template>
    </aside>

    <main class="map">
      <svg
        v-if="map && marks" ref="canvas" :viewBox="`${box.x} ${box.y} ${box.w} ${box.h}`" :class="{ drawing, stale: counting }"
        @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="grabbed = null" @wheel.prevent="wheel" @dragstart.prevent
      >
        <image :href="picture!" :width="map.width" :height="map.height" />
        <polyline v-for="(p, i) in marks.walls" :key="`w${i}`" class="wall" :points="line(p)" />
        <polyline v-if="stroke.length" class="wall" :points="line(stroke)" />
        <g class="route">
          <template v-if="shown?.points">
            <ellipse v-for="(p, i) in shown.points" :key="`b${i}`" class="blast" :cx="p[0]" :cy="p[1]" :rx="shown.blast" :ry="shown.blast! * TILT" />
            <polyline v-for="(p, i) in shown.legs" :key="`s${i}`" class="edge" :points="line(p)" />
            <polyline v-for="(p, i) in shown.legs" :key="`l${i}`" class="leg" :points="line(p)" />
          </template>
          <g v-for="(p, i) in shown?.placed ?? marks.charges" :key="`c${i}`" class="placed" :transform="`translate(${p}) scale(${zoom})`">
            <circle r="9" /><text>{{ i + 1 }}</text>
          </g>
          <template v-if="shown?.points">
            <g v-for="(p, i) in shown.points" :key="`p${i}`" class="point" :transform="`translate(${p}) scale(${zoom})`">
              <circle r="9" /><text>{{ (shown.placed?.length ?? 0) + i + 1 }}</text>
            </g>
          </template>
        </g>
        <g v-if="marks.start" class="start" :transform="`translate(${marks.start}) scale(${zoom})`"><rect x="-13" y="-13" width="26" height="26" rx="4" /></g>
        <g
          v-for="(m, i) in marks.remnants" :key="`r${i}`" :transform="`translate(${m.x},${m.y}) scale(${zoom})`"
          :class="['remnant', m.role, { hit: hit.has(i), blocked: shown?.blocked?.includes(i) }]"
        >
          <circle r="16" />
          <path v-if="m.role === 'avoid'" d="M-11 -11 11 11" />
          <text v-if="m.role === 'first' || m.role === 'last'" y="-24">{{ w.badge[m.role] }}</text>
          <text v-else-if="m.role === 'must'" y="-24">!</text>
          <title>{{ w.role[m.role] }}</title>
        </g>
      </svg>
      <div v-if="menu && marks" class="menu" role="menu" :style="{ left: `${menu.left}px`, top: `${menu.top}px` }">
        <template v-if="menu.mark >= 0">
          <button v-for="r in roles" :key="r" role="menuitemradio" :aria-checked="marks.remnants[menu.mark].role === r" @click="pick(r)">{{ w.role[r] }}</button>
        </template>
        <button v-else-if="menu.charge >= 0" role="menuitem" @click="removeCharge">{{ w.removeCharge }}</button>
        <template v-else>
          <button role="menuitem" @click="addRemnant">{{ w.addRemnant }}</button>
          <button role="menuitem" @click="setStart">{{ w.setStart }}</button>
          <button role="menuitem" @click="addCharge">{{ w.addCharge }}</button>
        </template>
      </div>
    </main>
  </section>
</template>

<style scoped>
.ln-status { overflow-y: auto; }
.failed { color: var(--ln-event-fail); }
.result { min-height: 76px; margin-top: 18px; }
.takes { font-size: 20px; font-weight: 600; }
.loading { display: flex; align-items: center; gap: 8px; }
.ln-params { margin-top: 10px !important; }
.ln-params div { align-items: center; }
.total { width: 72px !important; text-align: center; }
.tools { display: grid; justify-items: start; gap: 10px; margin-top: 18px; }
.map { flex: 1; min-width: 0; position: relative; background: var(--ln-gutter); overflow: hidden; }
svg { display: block; width: 100%; height: 100%; cursor: grab; touch-action: none; }
svg:active { cursor: grabbing; }
svg.drawing { cursor: crosshair; }
.route { transition: opacity 0.15s; }
.stale .route { opacity: 0.35; }
.blast { fill: color-mix(in srgb, var(--ln-mint) 9%, transparent); stroke: color-mix(in srgb, var(--ln-mint) 45%, transparent); stroke-dasharray: 5 5; }
.edge, .leg { fill: none; stroke-linejoin: round; stroke-linecap: round; }
.edge { stroke: var(--ln-bg); stroke-width: 7; }
.leg { stroke: var(--ln-mint); stroke-width: 3; }
.wall { fill: none; stroke: var(--ln-event-price); stroke-width: 4; stroke-linecap: round; stroke-linejoin: round; }
text { font: 700 11px var(--ln-font-ui); text-anchor: middle; dominant-baseline: central; }
.point circle { fill: var(--ln-mint); stroke: var(--ln-bg); stroke-width: 1.5; }
.point text { fill: var(--ln-bg); }
.placed circle { fill: var(--ln-bg); stroke: var(--ln-mint); stroke-width: 2; }
.placed text { fill: var(--ln-mint); }
.start rect { fill: none; stroke: var(--ln-mint); stroke-width: 2.5; }
.remnant { cursor: pointer; }
.remnant circle { fill: transparent; stroke: var(--ln-text-muted); stroke-width: 2.5; }
.remnant text { fill: var(--ln-text); stroke: var(--ln-bg); stroke-width: 4; paint-order: stroke; font-size: 14px; }
.remnant.hit circle { stroke: var(--ln-candle); }
.remnant.skip { opacity: 0.45; }
.remnant.skip circle { stroke-dasharray: 3 4; }
.remnant.avoid circle, .remnant.avoid path, .remnant.blocked circle { stroke: var(--ln-event-fail); stroke-width: 2.5; }
.menu {
  position: absolute; width: 230px; padding: 4px; display: grid;
  border: 1px solid var(--ln-line-strong); border-radius: var(--ln-radius-control);
  background: var(--ln-raised); box-shadow: 0 10px 24px rgb(0 0 0 / 0.45);
}
.menu button { padding: 8px 10px; border: 0; border-radius: 5px; background: none; text-align: left; }
.menu button:hover, .menu button:focus-visible { background: var(--ln-line); }
.menu button[aria-checked='true'] { color: var(--ln-mint) !important; }
</style>
