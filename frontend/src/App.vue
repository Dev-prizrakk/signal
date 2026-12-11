<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, currentUser, setCurrentUser } from './lib/api'

const route = useRoute()
const sidebarOpen = ref(false)
const users = ref([])
const selectedUser = ref(currentUser())
const newIncidents = ref(0)

const TITLES = {
  welcome: 'Сигнал',
  incidents: 'Журнал происшествий',
  incident: 'Происшествие',
  cameras: 'Камеры',
  camera: 'Просмотр камеры',
  analyze: 'Анализ',
  lights: 'Светофоры',
  light: 'Светофор',
  analyses: 'История проверок',
  analysis: 'Результаты проверки',
  settings: 'Настройки',
}
const pageTitle = computed(() => TITLES[route.name] || 'Сигнал')

const NAV = [
  { to: '/', icon: 'bi-house-door', label: 'Главная' },
  { to: '/incidents', icon: 'bi-journal-text', label: 'Происшествия' },
  { to: '/cameras', icon: 'bi-camera-video', label: 'Камеры' },
  { to: '/analyze', icon: 'bi-search', label: 'Анализ' },
  { to: '/lights', icon: 'bi-traffic-cone', label: 'Светофоры' },
  { to: '/analyses', icon: 'bi-clock-history', label: 'История проверок' },
  { to: '/settings', icon: 'bi-gear', label: 'Настройки' },
]

let timer = null

async function refreshCounters() {
  try {
    const overview = await api.get('/api/overview')
    newIncidents.value = overview.incidents.new
  } catch { /* сервер недоступен — молча попробуем позже */ }
}

function switchUser(login) {
  setCurrentUser(login)
  selectedUser.value = login
}

onMounted(() => {
  api.get('/api/users').then((list) => { users.value = list }).catch(() => {})
  refreshCounters()
  timer = setInterval(refreshCounters, 30000)
})

onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="layout">
    <aside class="sidebar" :class="{ open: sidebarOpen }">
      <div class="brand">
        <div class="brand-mark">С</div>
        <div>
          <div class="brand-name">Сигнал</div>
          <div class="brand-sub">мониторинг светофоров</div>
        </div>
      </div>
      <nav class="nav">
        <router-link v-for="item in NAV" :key="item.to" :to="item.to" class="nav-item"
                    @click="sidebarOpen = false">
          <i class="bi" :class="item.icon"></i>{{ item.label }}
        </router-link>
      </nav>
      <div class="sidebar-footer">Сигнал · версия 1.0</div>
    </aside>

    <div class="content">
      <header class="topbar">
        <button class="btn secondary small menu-btn" @click="sidebarOpen = !sidebarOpen"
                aria-label="Меню">
          <i class="bi bi-list"></i>
        </button>
        <div class="topbar-title">{{ pageTitle }}</div>
        <router-link to="/incidents?status=new" class="topbar-bell" title="Новые происшествия">
          <i class="bi bi-bell"></i>
          <span v-if="newIncidents" class="count">{{ newIncidents }}</span>
        </router-link>
        <div class="user-select">
          <i class="bi bi-person-circle"></i>
          <select :value="selectedUser" @change="switchUser($event.target.value)">
            <option v-for="user in users" :key="user.id" :value="user.login">
              {{ user.display_name }}{{ user.is_test ? ' (тестовый)' : '' }}
            </option>
          </select>
        </div>
      </header>

      <main class="page">
        <router-view :key="route.fullPath" />
      </main>
    </div>
  </div>
</template>
