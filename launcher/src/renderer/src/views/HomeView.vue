<script setup lang="ts">
import { computed, ref } from 'vue'
import CombinationsView from '../components/CombinationsView.vue'
import RollView from '../components/RollView.vue'
import { t } from '../i18n'
import { config, engine, library, module, now } from '../store'

defineEmits<{ log: []; settings: [] }>()

const api = window.ritual
const phase = computed(() => engine.value.phase)
const active = computed(() => phase.value !== 'stopped' && phase.value !== 'error')
const progress = computed(() => {
  const p = engine.value.iconProgress
  return p ? p.done / p.total : 0
})

const expedition = computed(() => module.value === 'expedition')
const status = computed(() => {
  const general = t.value.phase[phase.value]
  if (!expedition.value) return general
  const e = t.value.expedition
  if (!config.value.expedition) return e.off
  if (phase.value === 'stopped') return [general[0], e.stopped]
  if (phase.value === 'watching' || phase.value === 'open') return engine.value.combinationsOpen ? e.open : e.watching
  return general
})

const errorText = computed(() => {
  const e = engine.value.error
  if (!e) return ''
  const known = t.value.errors[e.kind as keyof typeof t.value.errors] ?? t.value.errors.crash
  return e.kind === 'icons' ? known : `${known} ${e.message}`
})

const priceAge = computed(() => {
  const p = engine.value.prices
  if (!p) return t.value.noPrices
  const min = Math.max(0, Math.round((now.value / 1000 - p.updated) / 60))
  if (min < 1) return t.value.justNow
  return min < 90 ? t.value.minutesAgo(min) : t.value.hoursAgo(Math.round(min / 60))
})

const league = computed(
  () => engine.value.prices?.league ?? (config.value.league === 'auto' ? library.value?.league : config.value.league) ?? '…',
)
const oldIcons = computed(() => {
  const now = engine.value.prices?.league
  return now && library.value && library.value.league !== now ? library.value.league : null
})

const stopping = ref(false)
async function stop() {
  stopping.value = true
  await api.stop()
  stopping.value = false
}
</script>

<template>
  <section class="ln-view">
    <aside class="ln-status">
      <h1 class="ln-title" aria-live="polite">{{ status[0] }}</h1>
      <p v-if="phase === 'error'" class="failed">
        {{ errorText }} <button class="ln-link" @click="$emit('log')">{{ t.openLog }}</button>
      </p>
      <p v-else class="ln-muted">{{ phase === 'stopped' && !library ? t.firstRun : status[1] }}</p>
      <p v-if="expedition && !config.expedition"><button class="ln-link" @click="$emit('settings')">{{ t.expedition.turnOn }}</button></p>
      <progress v-if="phase === 'icons'" :value="progress" max="1" />

      <button v-if="active" class="ln-button" :disabled="stopping" @click="stop">
        {{ phase === 'icons' ? t.cancel : t.stop }}
      </button>
      <button v-else class="ln-button" @click="api.start()">{{ library ? t.start : t.startFirst }}</button>

      <dl class="ln-params">
        <div v-if="!expedition">
          <dt>{{ t.threshold }}</dt>
          <dd><button class="ln-link" @click="$emit('settings')">{{ config.threshold }} {{ config.unit }}</button></dd>
        </div>
        <div>
          <dt>{{ t.league }}</dt>
          <dd class="league">{{ league }}</dd>
        </div>
        <div>
          <dt>{{ t.prices }}</dt>
          <dd>
            <span v-if="engine.pricesLoading" class="loading" role="status"><i class="spinner" />{{ t.refreshing }}</span>
            <button v-else-if="active && phase !== 'icons'" class="ln-link" :title="t.refresh" @click="api.refreshPrices()">{{ priceAge }}</button>
            <template v-else>{{ priceAge }}</template>
          </dd>
        </div>
      </dl>
      <p v-if="engine.pricesError" class="failed">{{ engine.prices ? t.pricesFailed : t.pricesFailedNone }}</p>
      <p v-if="oldIcons" class="failed">{{ t.oldIcons(oldIcons) }}</p>
    </aside>

    <main v-if="expedition" class="ln-roll">
      <header><h2 class="ln-heading">{{ t.expedition.last }}</h2></header>
      <CombinationsView v-if="engine.combinations" :list="engine.combinations" />
      <p v-else class="ln-muted empty">{{ t.expedition.empty }}</p>
    </main>
    <main v-else class="ln-roll">
      <header>
        <h2 class="ln-heading">{{ t.lastRoll }}</h2>
        <span v-if="engine.rolls" class="ln-muted">{{ t.rollCount(engine.rolls) }}</span>
      </header>
      <RollView v-if="engine.roll" :roll="engine.roll" />
      <p v-else class="ln-muted empty">{{ t.noRoll }}</p>
    </main>
  </section>
</template>

<style scoped>
.ln-status { overflow-y: auto; }
.failed { color: var(--ln-event-fail); overflow-wrap: anywhere; user-select: text; }
.league { text-align: right; }
.loading { display: inline-flex; align-items: center; gap: 8px; color: var(--ln-text-muted); }
.empty { margin-top: 18px !important; }
progress { display: block; width: 100%; height: 6px; margin-top: 18px; appearance: none; border-radius: 3px; overflow: hidden; }
progress::-webkit-progress-bar { background: var(--ln-raised); }
progress::-webkit-progress-value { background: var(--ln-mint); }
</style>
