<script setup lang="ts">
import { computed } from 'vue'
import { byPrice } from '../../../shared/logText'
import type { CombinationList } from '../../../shared/types'
import { t } from '../i18n'
import { icons } from '../store'

const props = defineProps<{ list: CombinationList }>()
const best = computed(() => props.list.rows.find((r) => r.best))
const rest = computed(() => props.list.rows.filter((r) => !r.best).sort(byPrice))
const runes = (r: (string | null)[]) => r.map((name) => name ?? '?').join(' + ')
</script>

<template>
  <h3>{{ best ? t.expedition.best : t.expedition.noBest }}</h3>
  <div v-if="best" class="ln-item ln-item--hit">
    <img v-if="best.item && icons.get(best.item)" :src="icons.get(best.item)" alt="" />
    <div><strong>{{ best.name }}</strong><small>{{ runes(best.runes) }}</small></div>
    <span class="ln-price">{{ best.label }}</span>
  </div>
  <template v-if="rest.length">
    <h3>{{ t.expedition.rest(rest.length) }}</h3>
    <ul class="ln-list">
      <li v-for="(row, i) in rest" :key="i" class="ln-item" :title="runes(row.runes)">
        <img v-if="row.item && icons.get(row.item)" :src="icons.get(row.item)" alt="" />
        <span>{{ row.name ?? runes(row.runes) }}</span>
        <span class="ln-muted">{{ row.name ? (row.label ? '' : t.expedition.unpriced) : t.expedition.unknown }}</span>
        <span class="ln-price">{{ row.label ?? t.noPrice }}</span>
      </li>
    </ul>
  </template>
</template>
