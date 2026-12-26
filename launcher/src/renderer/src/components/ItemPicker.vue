<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import { t } from '../i18n'
import { catalog, icons, itemClass } from '../store'

const model = defineModel<string[]>({ required: true })
defineProps<{ label: string; inputId: string }>()

const id = useId()
const query = ref('')
const focused = ref(false)
const active = ref(0)

const matches = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return []
  return catalog.value.filter((c) => c.name.toLowerCase().includes(q) && !model.value.includes(c.name)).slice(0, 6)
})
const open = computed(() => focused.value && matches.value.length > 0)

const list = ref<HTMLElement>()
watch(matches, async () => {
  await nextTick()
  list.value?.scrollIntoView({ block: 'nearest' })
})

function add(name: string) {
  if (!model.value.includes(name)) model.value = [...model.value, name]
  query.value = ''
  active.value = 0
}
function move(step: number) {
  const n = matches.value.length
  if (n) active.value = (active.value + step + n) % n
}
function enter() {
  const pick = matches.value[active.value]
  if (pick) add(pick.name)
}
</script>

<template>
  <div v-if="model.length" class="ln-chips">
    <span v-for="name in model" :key="name" class="ln-chip" :class="[itemClass(name) || 'plain', { bare: !icons.get(name) }]">
      <img v-if="icons.get(name)" :src="icons.get(name)" alt="" />{{ name }}
      <button type="button" :aria-label="`${t.set.remove}: ${name}`" @click="model = model.filter((n) => n !== name)">✕</button>
    </span>
  </div>
  <div class="search">
    <input
      :id="inputId" v-model="query" class="ln-field" type="text" role="combobox" autocomplete="off" spellcheck="false"
      :aria-label="label" :placeholder="t.set.add" :aria-expanded="open" :aria-controls="id"
      :aria-activedescendant="open ? `${id}-${active}` : undefined"
      @input="active = 0" @focus="focused = true" @blur="focused = false"
      @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)"
      @keydown.enter.prevent="enter" @keydown.esc="query = ''"
    />
    <ul v-if="open" :id="id" ref="list" class="options" role="listbox">
      <li
        v-for="(c, i) in matches" :id="`${id}-${i}`" :key="c.name" role="option"
        :aria-selected="i === active" @mousedown.prevent="add(c.name)" @mouseenter="active = i"
      >
        <img v-if="icons.get(c.name)" :src="icons.get(c.name)" alt="" />
        <span :class="itemClass(c.name)">{{ c.name }}</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.ln-chip.plain { color: var(--ln-text); }
.ln-chip.ln-omen { color: var(--ln-omen); }
.bare { padding-left: 12px; }
.search { position: relative; }
.search .options { position: absolute; z-index: 2; left: 0; right: 0; top: 100%; list-style: none; padding: 4px; margin-top: 4px; }
.options li { display: flex; align-items: center; gap: 10px; height: 36px; padding: 0 10px; border-radius: 5px; cursor: pointer; font-weight: 400; }
.options li[aria-selected='true'] { background: var(--ln-line); }
.options img { width: 26px; height: 26px; object-fit: contain; }
</style>
