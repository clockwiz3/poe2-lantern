<script setup lang="ts">
import { computed, onMounted, ref, toRaw, watch } from 'vue'
import { acceleratorFor } from '../../../shared/route'
import type { OverlayConfig, Unit } from '../../../shared/types'
import ItemPicker from '../components/ItemPicker.vue'
import { t } from '../i18n'
import { inOtherUnits } from '../money'
import { config, engine, library, module, pickGameLog, prefs, reloadConfig, saveConfig, savePrefs, session, update } from '../store'

const api = window.ritual
const copy = (c: OverlayConfig): OverlayConfig => JSON.parse(JSON.stringify(toRaw(c)))

const form = ref(copy(config.value))
const leagues = ref<string[]>([])
const version = ref('')
const error = ref('')

onMounted(async () => {
  form.value = copy(await reloadConfig())
  version.value = await api.getVersion()
  leagues.value = await api.getLeagues()
})

const valid = computed(
  () => typeof form.value.threshold === 'number' && form.value.threshold >= 0 &&
    typeof form.value.refreshMinutes === 'number' && form.value.refreshMinutes >= 5,
)
const updatingIcons = computed(() => engine.value.phase === 'icons')
const leagueOptions = computed(() => [...new Set([...leagues.value, form.value.league].filter((l) => l !== 'auto'))])
const units: Unit[] = ['ex', 'div', 'chaos']
const currencies = ['auto', 'ex', 'div', 'chaos'] as const

const hint = computed(() => {
  const rates = engine.value.prices?.rates
  const other = rates && valid.value ? inOtherUnits(form.value.threshold, form.value.unit, rates) : null
  return other && t.value.set.thresholdHint(other[0], other[1])
})
const iconInfo = computed(() => {
  const l = library.value
  if (!l) return t.value.set.iconsNone
  const date = new Date(l.updated).toLocaleDateString(prefs.value.language, { day: 'numeric', month: 'long' })
  return t.value.set.iconsInfo(l.count, date)
})
const updateText = computed(() => {
  const u = update.value
  const w = t.value.update
  if (u.status === 'available' || u.status === 'ready') return w[u.status](u.version)
  return u.status === 'downloading' ? w.downloading(u.version, u.percent) : w[u.status]
})
const iconPercent = computed(() => {
  const p = engine.value.iconProgress
  return p ? `${Math.round((100 * p.done) / p.total)}%` : '…'
})

function setKey(e: KeyboardEvent) {
  if (e.code === 'Tab') return
  e.preventDefault()
  const routeKey = e.code === 'Backspace' || e.code === 'Delete' ? '' : acceleratorFor(e)
  if (routeKey !== null) void savePrefs({ routeKey })
}

function setRadius(e: Event) {
  const input = e.target as HTMLInputElement
  const n = Number(input.value)
  if (n >= 10 && n <= 200) void savePrefs({ routeRadius: n })
  else input.value = String(prefs.value.routeRadius)
}

watch(form, async () => {
  if (!valid.value || JSON.stringify(form.value) === JSON.stringify(config.value)) return
  error.value = ''
  try {
    await saveConfig(copy(form.value))
  } catch (e) {
    error.value = `${t.value.set.saveFailed} ${e instanceof Error ? e.message : e}`
  }
}, { deep: true })
</script>

<template>
  <section class="ln-view">
    <main class="ln-settings">
      <p v-if="error" class="failed" role="alert">{{ error }}</p>
      <div v-if="module === 'expedition'" class="ln-column">
        <div><h2 class="ln-heading">{{ t.expedition.module }}</h2><p class="ln-muted">{{ t.set.moduleOnly }}</p></div>
        <section class="ln-card">
          <h3>{{ t.set.highlight }}</h3>
          <label class="ln-row ln-row--toggle"><span>{{ t.expedition.enabled }}<span class="ln-hint">{{ t.expedition.enabledHint }}</span></span><input v-model="form.expedition" class="ln-toggle" type="checkbox" /></label>
          <label class="ln-row ln-row--toggle"><span>{{ t.expedition.rumours }}<span class="ln-hint">{{ t.expedition.rumoursHint }}</span></span><input v-model="form.rumours" class="ln-toggle" type="checkbox" /></label>
          <div class="ln-row">
            <label for="expedition-currency">{{ t.set.currency }}</label>
            <select id="expedition-currency" v-model="form.expeditionCurrency" class="ln-field">
              <option v-for="c in currencies" :key="c" :value="c">{{ t.set.currencies[c] }}</option>
            </select>
          </div>
        </section>
        <section class="ln-card">
          <h3>{{ t.route.settings }}</h3>
          <div class="ln-row">
            <label for="route-key">{{ t.route.key }}<span class="ln-hint">{{ engine.route.keyTaken ? t.route.keyTaken(prefs.routeKey) : t.route.keyHint }}</span></label>
            <input id="route-key" class="ln-field" readonly :value="prefs.routeKey || t.route.keyEmpty" @keydown="setKey" />
          </div>
          <div class="ln-row">
            <label for="route-radius">{{ t.route.radius }}<span class="ln-hint">{{ t.route.radiusHint }}</span></label>
            <div class="ln-inline ln-muted"><input id="route-radius" class="ln-field ln-field--short" type="number" min="10" max="200" :value="prefs.routeRadius" @change="setRadius" />%</div>
          </div>
        </section>
      </div>
      <div v-else class="ln-column">
        <div><h2 class="ln-heading">{{ t.module }}</h2><p class="ln-muted">{{ t.set.moduleOnly }}</p></div>
        <section class="ln-card">
          <h3>{{ t.set.highlight }}</h3>
          <div class="ln-row">
            <label for="threshold">{{ t.set.threshold }}<span v-if="hint" class="ln-hint">{{ hint }}</span></label>
            <div class="ln-inline">
              <input id="threshold" v-model.lazy.number="form.threshold" class="ln-field ln-field--short" type="number" min="0" step="any" required />
              <div class="ln-segment" role="radiogroup" :aria-label="t.set.thresholdUnit">
                <label v-for="u in units" :key="u"><input v-model="form.unit" type="radio" name="unit" :value="u" /><span>{{ u }}</span></label>
              </div>
            </div>
          </div>
          <div class="ln-row">
            <label for="currency">{{ t.set.currency }}</label>
            <select id="currency" v-model="form.currency" class="ln-field">
              <option v-for="c in currencies" :key="c" :value="c">{{ t.set.currencies[c] }}</option>
            </select>
          </div>
          <label class="ln-row ln-row--toggle"><span>{{ t.set.deferred }}<span class="ln-hint">{{ t.set.deferredHint }}</span></span><input v-model="form.showDeferred" class="ln-toggle" type="checkbox" /></label>
        </section>
        <section class="ln-card">
          <h3>{{ t.set.lists }}</h3>
          <div class="ln-row ln-row--stack">
            <label for="watch">{{ t.set.watch }}<span class="ln-hint">{{ t.set.watchHint }}</span></label>
            <ItemPicker v-model="form.watch" input-id="watch" :label="t.set.watch" />
          </div>
          <div class="ln-row ln-row--stack">
            <label for="ignore">{{ t.set.ignore }}<span class="ln-hint">{{ t.set.ignoreHint }}</span></label>
            <ItemPicker v-model="form.ignore" input-id="ignore" :label="t.set.ignore" />
          </div>
        </section>
      </div>

      <div class="ln-column">
        <div><h2 class="ln-heading">{{ t.set.app }}</h2><p class="ln-muted">{{ t.set.appHint }}</p></div>
        <section class="ln-card">
          <h3>{{ t.set.data }}</h3>
          <div class="ln-row">
            <label for="league">{{ t.league }}</label>
            <select id="league" v-model="form.league" class="ln-field">
              <option value="auto">{{ t.set.leagueAuto }}</option>
              <option v-for="l in leagueOptions" :key="l">{{ l }}</option>
            </select>
          </div>
          <div class="ln-row">
            <label for="refresh">{{ t.set.refreshEvery }}</label>
            <div class="ln-inline ln-muted">
              {{ t.set.every }}<input id="refresh" v-model.lazy.number="form.refreshMinutes" class="ln-field ln-field--short" type="number" min="5" step="any" required />{{ t.set.minutes }}
            </div>
          </div>
          <div class="ln-row">
            <div>{{ t.set.icons }}<span class="ln-hint">{{ iconInfo }}</span></div>
            <button class="ln-button" :disabled="updatingIcons" @click="api.updateIcons()">
              <template v-if="updatingIcons"><i class="spinner" /> {{ t.set.updating }} {{ iconPercent }}</template>
              <template v-else>{{ t.set.updateIcons }}</template>
            </button>
          </div>
        </section>
        <section class="ln-card">
          <h3>{{ t.set.launch }}</h3>
          <div class="ln-row">
            <label for="language">{{ t.set.language }}</label>
            <select id="language" class="ln-field" :value="prefs.language" @change="savePrefs({ language: ($event.target as HTMLSelectElement).value as 'ru' | 'en' })">
              <option value="ru">Русский</option>
              <option value="en">English</option>
            </select>
          </div>
          <label class="ln-row ln-row--toggle"><span>{{ t.set.startOverlay }}</span><input class="ln-toggle" type="checkbox" :checked="prefs.startOverlay" @change="savePrefs({ startOverlay: !prefs.startOverlay })" /></label>
          <label class="ln-row ln-row--toggle"><span>{{ t.set.launchAtLogin }}</span><input class="ln-toggle" type="checkbox" :checked="prefs.launchAtLogin" @change="savePrefs({ launchAtLogin: !prefs.launchAtLogin })" /></label>
          <label class="ln-row ln-row--toggle"><span>{{ t.set.closeToTray }}</span><input class="ln-toggle" type="checkbox" :checked="prefs.closeToTray" @change="savePrefs({ closeToTray: !prefs.closeToTray })" /></label>
          <label class="ln-row ln-row--toggle"><span>{{ t.set.session }}<span class="ln-hint">{{ t.set.sessionHint }}</span></span><input class="ln-toggle" type="checkbox" :checked="prefs.sessionStats" @change="savePrefs({ sessionStats: !prefs.sessionStats })" /></label>
          <label v-if="prefs.sessionStats" class="ln-row ln-row--toggle"><span>{{ t.set.wealth }}<span class="ln-hint">{{ t.set.wealthHint }}</span></span><input class="ln-toggle" type="checkbox" :checked="prefs.wealth" @change="savePrefs({ wealth: !prefs.wealth })" /></label>
          <div v-if="prefs.sessionStats" class="ln-row">
            <div>{{ t.set.gameLog }}<span class="ln-hint path">{{ prefs.gameLog || (session.status === 'missing' ? t.session.missing : t.set.gameLogAuto) }}</span></div>
            <button v-if="prefs.gameLog" class="ln-button" @click="savePrefs({ gameLog: '' })">{{ t.set.gameLogFind }}</button>
            <button v-else class="ln-button" @click="pickGameLog">{{ t.session.pick }}</button>
          </div>
          <label class="ln-row ln-row--toggle"><span>{{ t.set.screenshots }}<span class="ln-hint">{{ t.set.screenshotsHint }}</span></span><input v-model="form.showInScreenshots" class="ln-toggle" type="checkbox" /></label>
          <div class="ln-row">
            <div>{{ t.update.title }} {{ version }}<span class="ln-hint" role="status">{{ updateText }}</span></div>
            <button v-if="update.status === 'ready'" class="ln-button" @click="api.installUpdate()">{{ t.update.install(update.version) }}</button>
            <button v-else-if="update.status === 'available'" class="ln-button" @click="api.downloadUpdate()">{{ t.update.download }}</button>
            <button v-else class="ln-button" :disabled="update.status === 'checking' || update.status === 'downloading'" @click="api.checkUpdate()">{{ t.update.check }}</button>
          </div>
        </section>
      </div>

      <footer class="ln-legal">
        <span>This product isn't affiliated with or endorsed by Grinding Gear Games in any way.</span>
        <button class="ln-link" @click="api.open('config')">{{ t.set.openConfig }}</button>
        <button class="ln-link" @click="api.open('folder')">{{ t.set.openFolder }}</button>
        <button class="ln-link" @click="api.open('github')">GitHub</button>
      </footer>
    </main>
  </section>
</template>

<style scoped>
.failed { grid-column: 1 / -1; color: var(--ln-event-fail); user-select: text; }
.ln-legal { display: flex; flex-wrap: wrap; gap: 8px 22px; }
.ln-legal span { margin-right: auto; }
.path { overflow-wrap: anywhere; }
.spinner { margin-right: 6px; vertical-align: -2px; }
</style>
