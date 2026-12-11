<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'

const router = useRouter()
const cameras = ref([])
const loading = ref(true)

onMounted(async () => {
  cameras.value = await api.get('/api/cameras')
  loading.value = false
})

// Пять видеопанелей: сначала камеры с источником, недостающие — «не подключено».
const panels = computed(() => {
  const online = cameras.value.filter((c) => c.status === 'online')
  const offline = cameras.value.filter((c) => c.status !== 'online')
  return [...online, ...offline].slice(0, 5)
})
const rest = computed(() => cameras.value.filter((c) => !panels.value.includes(c)))

function openCamera(camera) {
  router.push(`/cameras/${camera.id}`)
}
</script>

<template>
  <div v-if="loading" class="empty-state"><span class="spinner"></span></div>
  <template v-else>
    <div class="camera-grid">
      <div v-for="camera in panels" :key="camera.id" class="card camera-panel">
        <div class="head">
          <span class="name" :title="camera.title">{{ camera.title }}</span>
          <span v-if="camera.is_demo" class="badge info">Демонстрационный источник</span>
          <span v-else class="badge muted">Не подключено</span>
        </div>
        <video v-if="camera.has_video" :src="`/api/cameras/${camera.id}/video`"
               controls preload="metadata" muted></video>
        <div v-else class="camera-off">
          <i class="bi bi-camera-video-off"></i>
          <div>Видеопоток отсутствует</div>
        </div>
        <div class="body">
          <span class="badge muted">{{ camera.code }}</span>
          <span v-if="camera.lat != null" class="badge muted">
            {{ camera.lat.toFixed(5) }}, {{ camera.lon.toFixed(5) }}
          </span>
          <span style="flex: 1"></span>
          <button class="btn small" :disabled="!camera.has_video" @click="openCamera(camera)">
            <i class="bi bi-arrows-fullscreen"></i>Отдельный просмотр
          </button>
        </div>
      </div>
    </div>

    <div class="card" style="margin-top: 16px">
      <div class="card-title">
        <i class="bi bi-list-ul"></i>Остальные известные участки
        <span class="badge muted">{{ rest.length }}</span>
      </div>
      <div class="table-wrap">
        <table class="panel">
          <thead>
            <tr><th>Идентификатор</th><th>Участок</th><th>Координаты</th><th>Состояние</th><th>Примечание</th></tr>
          </thead>
          <tbody>
            <tr v-if="!rest.length" class="empty"><td colspan="5">Все известные камеры показаны выше</td></tr>
            <tr v-for="camera in rest" :key="camera.id" @click="openCamera(camera)">
              <td>{{ camera.code }}</td>
              <td>{{ camera.title }}</td>
              <td>{{ camera.lat.toFixed(5) }}, {{ camera.lon.toFixed(5) }}</td>
              <td><span class="badge muted">Не подключено</span></td>
              <td style="font-size: 12.5px; color: var(--muted)">{{ camera.note }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </template>
</template>
