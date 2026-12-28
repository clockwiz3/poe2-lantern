<script setup lang="ts">
import { computed, ref } from 'vue'
import { goldChange, history, itemChange, tabChange } from '../../../shared/wealth'
import { t } from '../i18n'
import { priceLabel } from '../money'
import { config, divs, engine, icons, prefs, wealth } from '../store'

const props = defineProps<{ start: number; live: boolean }>()

const ICONS = 4
const ROWS = 8

const price = (name: string) => divs.value.get(name) ?? 0
const number = (n: number) => n.toLocaleString(prefs.value.language)
const money = (div: number) => priceLabel(div, config.value.currency, engine.value.prices?.rates ?? {})
const signed = (n: number, text: (n: number) => string) => (n > 0 ? '+' : n < 0 ? '−' : '') + text(Math.abs(n))
const tone = (n: number) => (n > 0 ? 'up' : n < 0 ? 'down' : '')
const hhmm = (at: number) => new Date(at).toLocaleTimeString(prefs.value.language, { hour: '2-digit', minute: '2-digit', hour12: false })
const tier = (name: string) => (name.startsWith('Greater ') ? 'II' : name.startsWith('Perfect ') ? 'III' : '')

const divines = (n: number) => `${number(n)} div`
const totals = computed(() => {
  const tab = tabChange(wealth.value.currency, props.start, price)
  const all = [
    { name: t.value.session.currency, text: divines, ...itemChange(wealth.value.currency, props.start, 'Divine Orb'), whole: tab },
    { name: t.value.session.gold, text: number, ...goldChange(wealth.value.gold, props.start), whole: null },
  ]
  return all.some((c) => c.now !== undefined || c.whole) ? all : []
})
const rows = computed(() => history(wealth.value, props.start, price))
const all = ref(false)
const shown = computed(() => (all.value ? rows.value : rows.value.slice(0, ROWS)))
const open = ref<number | null>(null)
const hint = computed(() => {
  if (!totals.value.length) return t.value.session.wealthEmpty
  return rows.value.length ? t.value.session.wealthNote : t.value.session.wealthOnce
})
</script>

<template>
  <template v-if="totals.length || live">
    <h3>{{ t.session.wealth }}</h3>
    <div v-if="totals.length" class="wealth">
      <dl class="totals">
        <div v-for="c in totals" :key="c.name">
          <dt>{{ c.name }}</dt>
          <dd>
            {{ c.now === undefined ? '…' : c.text(c.now) }}
            <span v-if="c.change" :class="tone(c.change)">{{ signed(c.change, c.text) }}</span>
          </dd>
          <dd v-if="c.whole" class="whole">
            {{ t.session.wholeTab(money(c.whole.now)) }}
            <span v-if="c.whole.change" :class="tone(c.whole.change)">{{ signed(c.whole.change, money) }}</span>
          </dd>
        </div>
      </dl>
      <template v-if="rows.length">
        <div class="row head">
          <span class="time">{{ t.session.columns.time }}</span>
          <span class="what">{{ t.session.columns.what }}</span>
          <span class="sum">{{ t.session.columns.currency }}</span>
          <span class="sum">{{ t.session.columns.gold }}</span>
        </div>
        <template v-for="r in shown" :key="r.time">
          <button
            class="row"
            :disabled="!r.items.length"
            :aria-expanded="r.items.length ? open === r.time : undefined"
            @click="open = open === r.time ? null : r.time"
          >
            <span class="time">{{ hhmm(r.time) }}</span>
            <span class="what">
              <span v-for="i in r.items.slice(0, ICONS)" :key="i.name" class="item" :title="i.name">
                <span v-if="icons.get(i.name)" class="icon"><img :src="icons.get(i.name)" :alt="i.name" /><i v-if="tier(i.name)">{{ tier(i.name) }}</i></span>
                <template v-else>{{ i.name }}</template>
                {{ signed(i.count, number) }}
              </span>
              <span v-if="r.items.length > ICONS" class="dim">{{ t.session.more(r.items.length - ICONS) }}</span>
              <span v-if="!r.items.length" class="dim">{{ t.session.onlyGold }}</span>
            </span>
            <span class="sum total" :class="tone(r.div)">{{ r.items.length ? signed(r.div, money) : '' }}</span>
            <span class="sum">{{ r.gold ? signed(r.gold, number) : '' }}</span>
          </button>
          <template v-if="open === r.time">
            <div v-for="i in r.items" :key="i.name" class="row detail">
              <span class="time" />
              <span class="what">
                <b>{{ signed(i.count, number) }}</b>
                <img v-if="icons.get(i.name)" :src="icons.get(i.name)" alt="" />
                <span class="name">{{ i.name }}</span>
              </span>
              <span class="sum">{{ i.div ? signed(i.div, money) : '' }}</span>
              <span />
            </div>
          </template>
        </template>
        <button v-if="shown.length < rows.length" class="earlier" @click="all = true">{{ t.session.earlier(rows.length - shown.length) }}</button>
      </template>
    </div>
    <p class="ln-hint">{{ hint }}</p>
  </template>
</template>

<style scoped>
.wealth { overflow: hidden; border: 1px solid var(--ln-line); border-radius: 10px; font: 400 13.5px/1.4 var(--ln-font-mono); }
.totals { display: grid; grid-template-columns: 1fr 1fr; margin: 0; background: var(--ln-panel); font-family: var(--ln-font-ui); }
.totals > div { padding: 14px 20px; }
.totals > div + div { border-left: 1px solid var(--ln-line); }
.totals dt { color: var(--ln-text-muted); font-size: var(--ln-size-hint); }
.totals dd { margin: 0; font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; }
.totals dd span { white-space: nowrap; margin-left: 6px; font-size: var(--ln-size-body); font-weight: 500; }
.totals .whole { color: var(--ln-text-muted); font-size: var(--ln-size-hint); font-weight: 400; }
.whole span { font-size: inherit !important; }

.row { display: grid; grid-template-columns: 84px minmax(0, 1fr) 96px 108px; width: 100%; min-height: 48px; padding: 0; border: 0; border-top: 1px solid var(--ln-line); background: none; color: var(--ln-text); font: inherit; text-align: left; }
.row > span { display: flex; align-items: center; }
button.row { cursor: pointer; opacity: 1 !important; }
button.row:disabled { cursor: default; }
button.row:not(:disabled):hover, button.row[aria-expanded='true'] { background: var(--ln-panel); }
.head { min-height: 30px; font-size: 12.5px; }
.head > span, .time, .dim { color: var(--ln-text-dim) !important; }
.time { padding-left: 20px; border-right: 1px solid var(--ln-line); background: var(--ln-gutter); }
.what { flex-wrap: wrap; gap: 4px 18px; padding: 4px 0 4px 18px; }
.item { display: inline-flex; align-items: center; gap: 6px; }
.icon { position: relative; width: 28px; height: 28px; }
.icon img { width: 100%; height: 100%; object-fit: contain; }
.icon i { position: absolute; right: -3px; bottom: -3px; padding: 0 2px; border-radius: 3px; background: var(--ln-bg); font: 600 9px/1.2 var(--ln-font-mono); }
.sum { justify-content: flex-end; padding-right: 20px; color: var(--ln-text-muted); white-space: nowrap; }
.total { font-weight: 700; }
.up { color: var(--ln-mint); }
.down { color: var(--ln-event-fail); }

.detail { min-height: 30px; border-top: 0; background: var(--ln-panel); }
.detail .what { flex-wrap: nowrap; gap: 10px; padding-block: 0; }
.detail b { flex: none; width: 48px; font-weight: 400; text-align: right; }
.detail img { width: 22px; height: 22px; object-fit: contain; }
.detail .name { overflow: hidden; color: var(--ln-text-muted); text-overflow: ellipsis; white-space: nowrap; }
.earlier { width: 100%; height: 38px; border: 0; border-top: 1px solid var(--ln-line); background: none; color: var(--ln-mint); font: inherit; cursor: pointer; }
.earlier:hover { background: var(--ln-panel); }
.ln-hint { margin-top: 10px !important; }
</style>
