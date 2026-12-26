<script setup lang="ts">
import { computed } from 'vue'
import type { Roll } from '../../../shared/types'
import { t } from '../i18n'
import { icons, itemClass } from '../store'

const props = defineProps<{ roll: Roll }>()
const lit = computed(() => props.roll.items.filter((i) => i.highlighted))
const groups = computed(() => {
  const dark = props.roll.items.filter((i) => !i.highlighted)
  const below = dark.filter((i) => i.reason === 'below')
  const others = dark.filter((i) => i.reason !== 'below')
  return [
    { title: t.value.below(below.length), items: below },
    { title: t.value.others(others.length), items: others },
  ].filter((g) => g.items.length)
})
</script>

<template>
  <h3>{{ lit.length ? t.highlighted(lit.length) : t.nothing }}</h3>
  <div v-for="(item, i) in lit" :key="i" class="ln-item ln-item--hit">
    <img v-if="icons.get(item.name)" :src="icons.get(item.name)" alt="" />
    <div><strong>{{ item.name }}</strong><small>{{ t.reason[item.reason] }}</small></div>
    <span class="ln-price">{{ item.label ?? t.noPrice }}</span>
  </div>
  <template v-for="g in groups" :key="g.title">
    <h3>{{ g.title }}</h3>
    <ul class="ln-list">
      <li v-for="(item, i) in g.items" :key="i" class="ln-item">
        <img v-if="icons.get(item.name)" :src="icons.get(item.name)" alt="" />
        <span :class="itemClass(item.name)">{{ item.name }}</span>
        <span class="ln-muted">{{ t.reason[item.reason] }}</span>
        <span class="ln-price">{{ item.label ?? t.noPrice }}</span>
      </li>
    </ul>
  </template>
  <p v-if="roll.unknown" class="ln-muted unknown">{{ t.unknown(roll.unknown) }}</p>
</template>

<style scoped>
.unknown { margin-top: 18px !important; }
</style>
