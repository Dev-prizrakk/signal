<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from './lib/api'

const route = useRoute()
const sidebarOpen = ref(false)
const newIncidents = ref(0)

const TITLES = {
  welcome: 'Сигнал',
  incidents: 'Журнал происшествий',
  incident: 'Происшествие',
  'current-state': 'Проверка текущего состояния',
  analyses: 'История проверок',
  analysis: 'Результаты проверки',
  settings: 'Настройки',
}
const pageTitle = computed(() => TITLES[route.name] || 'Сигнал')

const NAV = [
  { to: '/', label: 'Главная' },
  { to: '/incidents', label: 'Происшествия' },
  { to: '/analyses', label: 'История проверок' },
]
const FOOTER_NAV = [
  { to: '/settings', label: 'Настройки' },
]

function closeMenus() {
  sidebarOpen.value = false
}

let timer = null

async function refreshCounters() {
  try {
    const overview = await api.get('/api/overview')
    newIncidents.value = overview.incidents.new
  } catch { /* сервер недоступен — молча попробуем позже */ }
}


onMounted(() => {
  refreshCounters()
  timer = setInterval(refreshCounters, 30000)
})

onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="signal-site">
    <header class="site-header">
      <router-link to="/" class="site-brand" aria-label="Сигнал, главная">
        <span class="site-mark"><i class="bi bi-stoplights" aria-hidden="true"></i></span>
        <span><strong>Сигнал</strong><small>Мониторинг светофоров</small></span>
      </router-link>

      <button type="button" class="site-menu" aria-controls="site-nav" :aria-expanded="sidebarOpen"
              @click="sidebarOpen = !sidebarOpen">
        <i class="bi" :class="sidebarOpen ? 'bi-x-lg' : 'bi-list'" aria-hidden="true"></i> Меню
      </button>
      <nav id="site-nav" class="site-nav" :class="{ 'is-open': sidebarOpen }" aria-label="Основная навигация" @keydown.esc="closeMenus">
        <router-link v-for="item in NAV" :key="item.to" :to="item.to" @click="closeMenus">{{ item.label }}</router-link>
      </nav>
      <router-link :to="{ name: 'current-state' }" class="site-cta" @click="closeMenus">Запустить анализ</router-link>
    </header>

    <main class="site-main" :class="{ 'site-main-home': route.name === 'welcome' }">
      <div class="site-toolbar">
        <div v-if="route.name !== 'welcome'" class="site-breadcrumb"><router-link to="/">Главная</router-link><i class="bi bi-chevron-right" aria-hidden="true"></i><span>{{ pageTitle }}</span></div>
        <div class="site-tools">
          <router-link to="/incidents?status=new" class="site-bell" aria-label="Новые происшествия">
            <i class="bi bi-bell" aria-hidden="true"></i><span v-if="newIncidents" class="site-count">{{ newIncidents }}</span>
          </router-link>
        </div>
      </div>
      <h1 v-if="route.name !== 'welcome'" class="site-page-title">{{ pageTitle }}</h1>
      <router-view :key="route.fullPath" />
    </main>
    <footer class="site-footer">
      <div class="site-footer-brand"><strong>Сигнал</strong><span>Система мониторинга светофоров</span></div>
      <nav class="site-footer-nav" aria-label="Дополнительные разделы">
        <router-link v-for="item in FOOTER_NAV" :key="item.to" :to="item.to" @click="closeMenus">{{ item.label }}</router-link>
      </nav>
    </footer>
  </div>
</template>
