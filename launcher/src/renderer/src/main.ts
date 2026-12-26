import './design/fonts.css'
import './design/tokens.css'
import './design/components.css'
import './app.css'
import { createApp } from 'vue'
import App from './App.vue'
import { initStore } from './store'

void initStore().then(() => createApp(App).mount('#app'))
