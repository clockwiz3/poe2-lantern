<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { clock, filterLines, lineToText, toLines, type LogFilter, type LogModule } from '../../../shared/logText'
import { t } from '../i18n'
import { inOtherUnits } from '../money'
import { config, engine, itemClass, log } from '../store'

const filters: LogFilter[] = ['all', 'roll', 'hit', 'price', 'fail']
const modules = ['all', 'ritual', 'expedition', 'app'] as const
const filter = ref<LogFilter>('all')
const module = ref<LogModule | 'all'>('all')
const query = ref('')

const lines = computed(() => toLines(log, t.value))
const shown = computed(() =>
  filterLines(lines.value, t.value, { filter: filter.value, module: module.value, query: query.value }),
)
const count = computed(() => shown.value.reduce((n, l) => n + 1 + l.items.length, 0))

const threshold = computed(() => {
  const { threshold, unit } = config.value
  const rates = engine.value.prices?.rates
  const other = rates && inOtherUnits(threshold, unit, rates)
  return `${t.value.threshold} ${threshold} ${unit}` + (other ? ` = ${other[0]}` : '')
})
const league = computed(() => engine.value.prices?.league ?? (config.value.league === 'auto' ? '' : config.value.league))

const box = ref<HTMLElement>()
const following = ref(true)
const toEnd = () => box.value?.scrollTo(0, box.value.scrollHeight)
function onScroll() {
  const el = box.value!
  following.value = el.scrollHeight - el.scrollTop - el.clientHeight < 40
}
onMounted(toEnd)
watch(shown, async () => {
  const stay = following.value
  await nextTick()
  if (stay) toEnd()
})

const copyLabel = ref<'copy' | 'copied' | 'copyFailed'>('copy')
async function copy() {
  try {
    await navigator.clipboard.writeText(lines.value.map((l) => lineToText(l, t.value)).join('\n'))
    copyLabel.value = 'copied'
  } catch {
    copyLabel.value = 'copyFailed'
  }
  setTimeout(() => (copyLabel.value = 'copy'), 1500)
}
</script>

<template>
  <section class="ln-view">
    <main class="ln-log">
      <div class="ln-toolbar">
        <select v-model="module" class="ln-field" :aria-label="t.log.module">
          <option v-for="m in modules" :key="m" :value="m">{{ t.log.modules[m] }}</option>
        </select>
        <div class="ln-filters" role="group" :aria-label="t.log.filter">
          <button v-for="f in filters" :key="f" :aria-pressed="filter === f" @click="filter = f">{{ t.log.filters[f] }}</button>
        </div>
        <input v-model="query" class="ln-field" type="search" :aria-label="t.log.search" :placeholder="t.log.searchHint" />
        <button class="ln-button" :disabled="!lines.length" @click="copy">{{ t.log[copyLabel] }}</button>
      </div>
      <div ref="box" class="ln-lines" tabindex="0" :aria-label="t.log.lines" @scroll="onScroll">
        <p v-if="!shown.length" class="ln-empty">{{ lines.length ? t.log.nothing : t.log.empty }}</p>
        <template v-for="l in shown" :key="l.id">
          <div class="ln-line ln-line--event" :class="{ 'ln-line--fail': l.kind === 'fail' }">
            <span class="ln-line__time">{{ clock(l.time) }}</span>
            <span class="ln-line__source">{{ t.log.source[l.module] }}</span>
            <span class="ln-line__kind" :class="`ln-line__kind--${l.kind}`">{{ t.log.kind[l.kind] }}</span>
            <span class="ln-line__text"><span>{{ l.text }}</span><span class="ln-muted">{{ l.note }}</span></span>
            <span class="ln-line__ms">{{ l.ms === null ? '' : `${l.ms} ${t.log.ms}` }}</span>
          </div>
          <div v-for="(item, i) in l.items" :key="i" class="ln-line" :class="{ 'ln-line--hit': item.highlighted }">
            <span class="ln-line__time" /><span /><span />
            <span class="ln-line__text">
              <span class="ln-line__price">{{ item.label ?? t.noPrice }}</span>
              <span :class="itemClass(item.name)">{{ item.name }}</span>
              <span class="ln-muted">{{ t.log.reason[item.reason] }}</span>
            </span>
            <span />
          </div>
        </template>
      </div>
      <button v-if="!following" class="ln-button end" @click="toEnd">{{ t.log.toEnd }}</button>
      <footer class="ln-statusbar">
        <span>{{ threshold }}</span><span>{{ league }}</span><span>{{ t.log.shown(count) }}</span>
      </footer>
    </main>
  </section>
</template>

<style scoped>
.ln-log { position: relative; }
.ln-toolbar input { flex: 0 1 250px; min-width: 120px; }
.ln-toolbar select { flex: none; }
.ln-lines { user-select: text; }
.ln-lines:focus-visible { outline-offset: -2px; }
.ln-line--event .ln-line__text { padding: 5px 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.ln-line__text > span { min-width: 0; }
.ln-line__price { white-space: nowrap; }
.end { position: absolute; right: 24px; bottom: 56px; background: var(--ln-raised) !important; }
</style>
