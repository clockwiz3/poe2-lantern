<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import logo from './design/icons/lantern.svg'
import expeditionIcon from './design/icons/module-expedition.svg?raw'
import ritualIcon from './design/icons/module-ritual.svg?raw'
import { t } from './i18n'
import { module, prefs, tab, update, type Tab } from './store'
import HomeView from './views/HomeView.vue'
import LogView from './views/LogView.vue'
import RouteView from './views/RouteView.vue'
import SettingsView from './views/SettingsView.vue'

const api = window.ritual
const tabs = computed<Tab[]>(() =>
  module.value === 'expedition' ? ['home', 'route', 'settings', 'log'] : ['home', 'settings', 'log'],
)

function showRitual() {
  module.value = 'ritual'
  if (tab.value === 'route') tab.value = 'home'
}

watchEffect(() => (document.documentElement.lang = prefs.value.language))
</script>

<template>
  <div class="ln-app">
    <header class="ln-header">
      <div class="ln-brand"><img :src="logo" alt="" />Lantern</div>
      <div class="ln-tabs" role="tablist" :aria-label="t.sections">
        <button v-for="id in tabs" :key="id" class="ln-tab" role="tab" :aria-selected="tab === id" @click="tab = id">
          {{ t.tabs[id] }}
        </button>
      </div>
      <button v-if="update.status === 'ready'" class="ln-link update" @click="api.installUpdate()">
        {{ t.update.install(update.version) }}
      </button>
    </header>
    <div class="ln-body">
      <nav class="ln-rail" :aria-label="t.modules">
        <button class="ln-module" :aria-pressed="module === 'ritual'" @click="showRitual"><span class="module-icon" v-html="ritualIcon" />{{ t.module }}</button>
        <button class="ln-module" :aria-pressed="module === 'expedition'" @click="module = 'expedition'"><span class="module-icon" v-html="expeditionIcon" />{{ t.expedition.module }}</button>
        <div v-for="n in 2" :key="n" class="ln-slot" />
      </nav>
      <HomeView v-if="tab === 'home'" @log="tab = 'log'" @settings="tab = 'settings'" />
      <RouteView v-else-if="tab === 'route'" @settings="tab = 'settings'" />
      <SettingsView v-else-if="tab === 'settings'" />
      <LogView v-else />
    </div>
  </div>
</template>

<style scoped>
.update { align-self: center; margin: 0 24px 0 auto; -webkit-app-region: no-drag; }
.module-icon :deep(svg) { width: 28px; height: 28px; }
</style>
