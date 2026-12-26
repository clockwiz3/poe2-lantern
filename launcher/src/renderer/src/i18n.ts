import { computed } from 'vue'
import { messages } from '../../shared/i18n'
import { prefs } from './store'

export const t = computed(() => messages[prefs.value.language])
