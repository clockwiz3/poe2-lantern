<script setup lang="ts">
import { computed, ref } from 'vue'
import { clock, hourTicks, summarize, visitEnd } from '../../../shared/session'
import type { VisitKind } from '../../../shared/types'
import { t } from '../i18n'
import { engine, now, pickGameLog, prefs, savePrefs, session } from '../store'
import WealthPanel from './WealthPanel.vue'

const QUIET_MS = 15 * 60_000

const s = computed(() => session.value.session)
const live = computed(() => {
  if (!s.value || s.value.visits.at(-1)?.end !== null) return false
  return engine.value.game !== null || now.value - s.value.last < QUIET_MS
})
const end = computed(() => (s.value ? (live.value ? Math.max(now.value, s.value.last) : s.value.last) : 0))
const sum = computed(() => s.value && summarize(s.value, end.value))
const current = computed(() => (live.value ? (s.value?.visits.at(-1)?.run ?? null) : null))
const rows = computed(() => sum.value?.runs.toReversed() ?? [])

const hhmm = (at: number) => new Date(at).toLocaleTimeString(prefs.value.language, { hour: '2-digit', minute: '2-digit' })
const long = (ms: number) => t.value.session.time(Math.floor(ms / 3_600_000), Math.floor(ms / 60_000) % 60)
const number = (n: number) => n.toLocaleString(prefs.value.language, { maximumFractionDigits: 1 })

function dayOf(at: number): string {
  const midnight = new Date(now.value).setHours(0, 0, 0, 0)
  if (at >= midnight) return t.value.session.today
  if (at >= new Date(midnight - 1).setHours(0, 0, 0, 0)) return t.value.session.yesterday
  return new Date(at).toLocaleDateString(prefs.value.language, { day: 'numeric', month: 'long' })
}
const when = computed(() => {
  if (!s.value) return ''
  const from = hhmm(s.value.start)
  return live.value ? t.value.session.now(from) : t.value.session.span(dayOf(s.value.start), from, hhmm(end.value))
})

const place = (at: number) => (s.value ? (100 * (at - s.value.start)) / Math.max(1, end.value - s.value.start) : 0)
const segments = computed(() =>
  (s.value?.visits ?? []).map((v) => {
    const to = visitEnd(v, end.value)
    const name = v.run === null ? t.value.session.kinds[v.kind] : s.value!.runs[v.run].name
    return { ...v, left: place(v.start), width: place(to) - place(v.start), title: `${name}, ${hhmm(v.start)}–${hhmm(to)}` }
  }),
)
const ticks = computed(() =>
  s.value ? hourTicks(s.value.start, end.value).map((at) => ({ at, left: place(at) })).filter((x) => x.left > 3 && x.left < 97) : [],
)
const legend = computed(() => {
  if (!sum.value) return []
  const all: [VisitKind, number][] = [['map', sum.value.maps], ['safe', sum.value.safe], ['other', sum.value.other]]
  return all.filter(([, time]) => time)
})
const headline = computed(() => {
  if (!sum.value) return ''
  const n = sum.value.runs.length
  return n ? t.value.session.summary(n, long(sum.value.total)) : t.value.session.noMaps(long(sum.value.total))
})

const pointed = ref<number | null>(null)
</script>

<template>
  <main class="ln-roll">
    <header>
      <h2 class="ln-heading">{{ s && !live ? t.session.past : t.session.title }}</h2>
      <span class="ln-muted">{{ when }}</span>
    </header>

    <template v-if="s && sum">
      <p class="headline">{{ headline }}</p>

      <div class="track" role="img" :aria-label="headline">
        <i
          v-for="(v, i) in segments"
          :key="i"
          :class="[v.kind, { faded: pointed !== null && v.run !== pointed }]"
          :style="{ left: `${v.left}%`, width: `${v.width}%` }"
          :title="v.title"
          @mouseenter="pointed = v.run"
          @mouseleave="pointed = null"
        />
        <b v-for="(d, i) in s.deaths ?? []" :key="i" :style="{ left: `${place(d.time)}%` }" :title="t.session.deathAt(hhmm(d.time))" />
      </div>
      <div class="ticks" aria-hidden="true">
        <span v-for="x in ticks" :key="x.at" :style="{ left: `${x.left}%` }">{{ hhmm(x.at) }}</span>
      </div>

      <ul class="legend">
        <li v-for="[kind, time] in legend" :key="kind"><i :class="kind" />{{ t.session.kinds[kind] }} <strong>{{ long(time) }}</strong></li>
        <li v-if="s.deaths?.length"><i class="death" />{{ t.session.deaths }} <strong>{{ s.deaths.length }}</strong></li>
      </ul>

      <template v-if="rows.length">
        <dl class="ln-params">
          <div><dt>{{ t.session.perHour }}</dt><dd>{{ number(sum.perHour) }}</dd></div>
          <div><dt>{{ t.session.average }}</dt><dd>{{ clock(sum.average) }}</dd></div>
        </dl>
      </template>

      <WealthPanel v-if="prefs.wealth" :start="s.start" :live="live" />

      <template v-if="rows.length">
        <h3>{{ t.session.maps }}</h3>
        <ul class="ln-list">
          <li v-for="r in rows" :key="r.index" class="ln-item" :class="{ pointed: pointed === r.index }" @mouseenter="pointed = r.index" @mouseleave="pointed = null">
            <span class="name">{{ r.name }}</span>
            <span class="ln-muted">{{ t.session.level(r.level) }}</span>
            <span v-if="current === r.index" class="current">{{ t.session.current }}</span>
            <span v-if="r.deaths" class="died">{{ t.session.deathCount(r.deaths) }}</span>
            <span class="ln-price">{{ clock(r.time) }}</span>
          </li>
        </ul>
      </template>
      <p class="ln-hint">{{ t.session.source }} <template v-if="!s.deaths">{{ t.session.noDeaths }}</template></p>
    </template>

    <p v-else-if="session.status === 'off'" class="ln-muted empty">
      {{ t.session.off }} <button class="ln-link" @click="savePrefs({ sessionStats: true })">{{ t.session.turnOn }}</button>
    </p>
    <p v-else-if="session.status === 'missing'" class="ln-muted empty">
      {{ t.session.missing }} <button class="ln-link" @click="pickGameLog">{{ t.session.pick }}</button>
    </p>
    <p v-else class="ln-muted empty">{{ session.status === 'reading' ? t.session.reading : t.session.empty }}</p>
  </main>
</template>

<style scoped>
.empty { margin-top: 18px !important; }
.headline { margin-top: 22px !important; font-size: 20px; font-weight: 600; }

.track { position: relative; height: 40px; margin-top: 28px; }
.track i { position: absolute; inset-block: 0; min-width: 2px; border-radius: 3px; border-right: 1px solid var(--ln-bg); transition: opacity .15s; }
.track i.faded { opacity: 0.35; }
.track b { position: absolute; top: -10px; bottom: 0; width: 2px; margin-left: -1px; background: var(--ln-event-fail); }
.track b::before { content: ''; position: absolute; left: -3px; top: 0; width: 8px; height: 8px; border-radius: 50%; background: inherit; }
.map { background: var(--ln-mint); }
.safe { background: var(--ln-line); }
.other { background: var(--ln-text-dim); }
.death { border-radius: 50% !important; background: var(--ln-event-fail); }

.ticks { position: relative; height: 18px; margin-top: 6px; color: var(--ln-text-muted); font-size: var(--ln-size-hint); font-variant-numeric: tabular-nums; }
.ticks span { position: absolute; translate: -50%; }

.legend { display: flex; flex-wrap: wrap; gap: 6px 28px; margin-top: 14px !important; list-style: none; color: var(--ln-text-muted); }
.legend i { display: inline-block; width: 10px; height: 10px; margin-right: 8px; border-radius: 3px; }
.legend strong { margin-left: 4px; color: var(--ln-text); font-weight: 500; }

.ln-params { grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 40px; margin-top: 22px !important; }
.ln-params dd, .ln-price { font-variant-numeric: tabular-nums; }

.ln-list .ln-item { height: 48px; padding: 0 12px; }
.ln-item.pointed { background: var(--ln-panel); }
.ln-item .ln-price { color: var(--ln-text); }
.ln-item .ln-muted, .current, .died { font-size: var(--ln-size-body); }
.current { color: var(--ln-mint); }
.died { color: var(--ln-event-fail); }
.ln-hint { margin-top: 18px !important; }
</style>
