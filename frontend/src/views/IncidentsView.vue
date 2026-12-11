<script setup>
import { displayText } from '../lib/displayText'
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api'
import { formatDateTime, INCIDENT_STATUSES } from '../lib/format'
import StatusBadge from '../components/StatusBadge.vue'

const route = useRoute()
const router = useRouter()
const incidents = ref([])
const loading = ref(true)

const onlyNew = route.query.status === 'new'
const day = typeof route.query.day === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(route.query.day) ? route.query.day : ''
const dayLabel = day.split('-').reverse().join('.')
const STATUS_KIND = {
  new: 'info', review: 'warning', in_work: 'info',
  confirmed: 'success', rejected: 'muted', closed: 'muted',
}

onMounted(async () => {
  try {
    const params = new URLSearchParams()
    if (onlyNew) params.set('status', 'new')
    if (day) params.set('day', day)
    incidents.value = await api.get('/api/incidents' + (params.size ? '?' + params : ''))
  } finally {
    loading.value = false
  }
})

function openIncident(incident) {
  router.push(`/incidents/${incident.id}`)
}
</script>

<template>
  <div class="card">
    <div class="card-title">
      <i class="bi bi-journal-text" aria-hidden="true"></i>
      <span>{{ day ? 'Происшествия за ' + dayLabel : onlyNew ? 'Новые происшествия' : 'Все происшествия' }}</span>
      <span v-if="!loading" class="badge muted" style="margin-left: auto">{{ incidents.length }} записей</span>
    </div>

    <div v-if="loading" class="empty-state"><span class="spinner"></span></div>
    <div v-else-if="!incidents.length" class="empty-state">
      <i class="bi bi-inbox"></i>
      {{ day ? 'За этот день происшествий нет' : onlyNew ? 'Новых происшествий пока нет' : 'Происшествий пока нет' }}
    </div>

    <div v-else class="table-wrap">
      <table class="panel">
        <thead>
          <tr>
            <th>ID</th><th>Дата и время</th><th>Место</th><th>Тип события</th>
            <th>Описание</th><th>Отправитель</th><th>Принял заявку</th>
            <th>Статус</th><th>Материалы</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="incident in incidents" :key="incident.id" @click="openIncident(incident)">
            <td>#{{ incident.id }}</td>
            <td style="white-space: nowrap">{{ formatDateTime(incident.created_at) }}</td>
            <td style="max-width: 180px">
              {{ incident.camera_title || 'Ручная загрузка' }}
              <span v-if="incident.demo" class="badge muted" style="display: inline-flex; margin-left: 4px">демо</span>
            </td>
            <td style="max-width: 200px">{{ displayText(incident.title) }}</td>
            <td style="max-width: 260px; font-size: 12.5px; color: var(--muted)">
              {{ displayText(incident.description).slice(0, 110) }}…
            </td>
            <td>{{ incident.reporter }}</td>
            <td>{{ incident.assignee_name || '—' }}</td>
            <td>
              <StatusBadge :kind="STATUS_KIND[incident.status]"
                           :title="INCIDENT_STATUSES[incident.status] || incident.status" />
            </td>
            <td>
              <div class="row" style="gap: 4px">
                <img v-if="incident.ref_image" :src="incident.ref_image"
                     style="height: 34px; border-radius: 4px" alt="Рабочее состояние" />
                <img v-if="incident.cur_image" :src="incident.cur_image"
                     style="height: 34px; border-radius: 4px" alt="текущий" />
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
