<script setup>
import { computed, onMounted, ref } from 'vue'
import { api, currentUser } from '../lib/api'
import { formatDateTime, severityTitle, INCIDENT_STATUSES } from '../lib/format'
import StatusBadge from '../components/StatusBadge.vue'

const overview = ref(null)
const users = ref([])
const userName = computed(() => {
  const user = users.value.find((u) => u.login === currentUser())
  return user ? user.display_name.replace('Тестовый ', '') : 'оператор'
})

const SEVERITY_KIND = { alert: 'danger', warning: 'warning' }
const STATUS_KIND = {
  new: 'info', review: 'warning', in_work: 'info',
  confirmed: 'success', rejected: 'muted', closed: 'muted',
}

onMounted(async () => {
  overview.value = await api.get('/api/overview')
  users.value = await api.get('/api/users').catch(() => [])
})

const hour = new Date().getHours()
const greeting = hour < 5 ? 'Доброй ночи' : hour < 12 ? 'Доброе утро' : hour < 18 ? 'Добрый день' : 'Добрый вечер'
</script>

<template>
  <div v-if="overview">
    <section class="hero">
      <h1>Сигнал</h1>
      <p style="font-size: 16px; color: var(--text); margin: 0 0 10px">
        {{ greeting }}, {{ userName }}.
      </p>
      <p>
        Система мониторинга состояния светофоров: находит светофоры на изображениях
        и кадрах городских камер, сравнивает их состояние с эталонным и привлекает
        внимание оператора к возможным неисправностям — поломкам, перекрытиям,
        смещениям и другим изменениям.
      </p>
      <div class="actions">
        <router-link to="/analyze" class="btn"><i class="bi bi-search"></i>Запустить анализ</router-link>
        <router-link to="/incidents" class="btn secondary"><i class="bi bi-journal-text"></i>Журнал происшествий</router-link>
        <router-link to="/cameras" class="btn secondary"><i class="bi bi-camera-video"></i>Камеры</router-link>
      </div>
    </section>

    <div class="grid cols-4">
      <div class="card stat-card">
        <div class="stat-icon" style="background: rgba(239,68,68,.14); color: var(--danger)">
          <i class="bi bi-exclamation-triangle"></i>
        </div>
        <div>
          <div class="stat-value">{{ overview.incidents.new }}</div>
          <div class="stat-label">новых происшествий</div>
        </div>
      </div>
      <div class="card stat-card">
        <div class="stat-icon" style="background: rgba(59,130,246,.14); color: var(--primary)">
          <i class="bi bi-camera-video"></i>
        </div>
        <div>
          <div class="stat-value">{{ overview.cameras.online }} / {{ overview.cameras.total }}</div>
          <div class="stat-label">камер подключено</div>
        </div>
      </div>
      <div class="card stat-card">
        <div class="stat-icon" style="background: rgba(34,197,94,.14); color: var(--success)">
          <i class="bi bi-traffic-cone"></i>
        </div>
        <div>
          <div class="stat-value">{{ overview.lights.total }}</div>
          <div class="stat-label">светофоров в каталоге</div>
        </div>
      </div>
      <div class="card stat-card">
        <div class="stat-icon" style="background: rgba(245,158,11,.14); color: var(--warning)">
          <i class="bi bi-clock-history"></i>
        </div>
        <div>
          <div class="stat-value">{{ overview.analyses.today }}</div>
          <div class="stat-label">проверок за сегодня</div>
        </div>
      </div>
    </div>

    <div class="grid cols-2" style="margin-top: 16px">
      <div class="card">
        <div class="card-title"><i class="bi bi-diagram-3"></i>Как работает система</div>
        <div class="steps">
          <div class="step">
            <div class="step-num">1</div>
            <div class="step-text"><b>Источник данных</b>Изображение, видеозапись или кадр камеры</div>
          </div>
          <div class="step">
            <div class="step-num">2</div>
            <div class="step-text"><b>Обнаружение</b>Нейросеть находит все светофоры на кадре</div>
          </div>
          <div class="step">
            <div class="step-num">3</div>
            <div class="step-text"><b>Сравнение</b>Кадры совмещаются, состояние сверяется с эталоном</div>
          </div>
          <div class="step">
            <div class="step-num">4</div>
            <div class="step-text"><b>Проверка</b>Оператор подтверждает или отклоняет события</div>
          </div>
        </div>
        <p style="font-size: 12.5px; color: var(--muted); margin: 16px 0 0">
          Изменение ракурса, освещения или погоды само по себе не считается
          неисправностью: алгоритм совмещает кадры и оценивает именно состояние
          светофора. Предположения системы всегда требуют проверки оператором.
        </p>
      </div>

      <div class="card">
        <div class="card-title"><i class="bi bi-bell"></i>Последние события</div>
        <div v-if="!overview.recent_incidents.length" class="empty-state">
          <i class="bi bi-check2-circle"></i>
          Происшествий пока нет. Запустите анализ, и обнаруженные
          отклонения появятся здесь.
        </div>
        <div v-else class="timeline">
          <li v-for="incident in overview.recent_incidents" :key="incident.id">
            <div class="t-title">
              <router-link :to="`/incidents/${incident.id}`">{{ incident.title }}</router-link>
              <span v-if="incident.demo" class="badge muted" style="margin-left: 6px">демо</span>
            </div>
            <div class="t-meta">
              {{ formatDateTime(incident.created_at) }} ·
              {{ incident.camera_title || 'ручная загрузка' }} ·
              {{ severityTitle(incident.severity) }}
            </div>
          </li>
        </div>
      </div>
    </div>
  </div>
</template>
