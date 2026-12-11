<script setup>
import { displayText } from '../lib/displayText'
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api'
import { formatAnalysisStatus, formatDateTime } from '../lib/format'

const router = useRouter()
const route = useRoute()
const day = typeof route.query.day === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(route.query.day) ? route.query.day : ''
const dayLabel = day.split('-').reverse().join('.')
const analyses = ref([])
const loading = ref(true)

const SOURCE_TITLE = {
  image: 'Изображение', pair: 'Сравнение фото', video: 'Архивная запись',
  camera: 'Камера', catalog: 'Ручной каталог',
}
const STATUS_KIND = { done: 'success', error: 'danger', processing: 'info', pending: 'muted' }

onMounted(async () => {
  analyses.value = await api.get(day ? '/api/analyses?' + new URLSearchParams({ day, limit: 500 }) : '/api/analyses')
  loading.value = false
})
</script>

<template>
  <div class="card">
    <div class="card-title">
      <i class="bi bi-clock-history"></i>{{ day ? "Проверки за " + dayLabel : "История проверок" }}
      <span class="badge muted">{{ analyses.length }}</span>
    </div>

    <div v-if="loading" class="empty-state"><span class="spinner"></span></div>
    <div v-else-if="!analyses.length" class="empty-state">
      <i class="bi bi-inbox"></i>{{ day ? "За этот день проверок нет" : "Проверок ещё не было" }}
    </div>

    <div v-else class="table-wrap">
      <table class="panel">
        <thead>
          <tr>
            <th>ID</th><th>Дата и время</th><th>Источник</th><th>Данные</th>
            <th>Светофоров</th><th>Тревог</th><th>Предупреждений</th><th>Статус</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="analysis in analyses" :key="analysis.id"
              @click="router.push(`/analyses/${analysis.id}`)">
            <td>#{{ analysis.id }}</td>
            <td style="white-space: nowrap">{{ formatDateTime(analysis.created_at) }}</td>
            <td>
              {{ SOURCE_TITLE[analysis.source] || analysis.source }}
              <span v-if="analysis.demo" class="badge muted" style="margin-left: 4px">демо</span>
            </td>
            <td style="max-width: 260px; font-size: 12.5px; color: var(--muted)">
              {{ displayText(analysis.source_name) || '—' }}
            </td>
            <td>{{ analysis.lights_found }}</td>
            <td>{{ analysis.alerts }}</td>
            <td>{{ analysis.warnings }}</td>
            <td>
              <span class="badge" :class="STATUS_KIND[analysis.status] || 'muted'">
                {{ formatAnalysisStatus(analysis.status) }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
