<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../lib/api'
import { formatDateTime, kindTitle, CATALOG_STATUS } from '../lib/format'
import StatusBadge from '../components/StatusBadge.vue'

const router = useRouter()
const lights = ref([])
const loading = ref(true)

onMounted(async () => {
  lights.value = await api.get('/api/lights')
  loading.value = false
})
</script>

<template>
  <div class="card">
    <div class="card-title">
      <i class="bi bi-traffic-cone"></i>Каталог обнаруженных светофоров
      <span class="badge muted">{{ lights.length }}</span>
    </div>

    <div v-if="loading" class="empty-state"><span class="spinner"></span></div>
    <div v-else-if="!lights.length" class="empty-state">
      <i class="bi bi-traffic-cone"></i>
      Каталог пуст. Светофоры попадают сюда после проверки кадров камер
      или пар кадров с привязкой к камере.
    </div>

    <div v-else class="table-wrap">
      <table class="panel">
        <thead>
          <tr>
            <th>ID</th><th>Камера</th><th>Тип</th><th>Состояние</th>
            <th>Эталон</th><th>Последний кадр</th><th>Последний анализ</th><th>Эталон подтверждён</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="light in lights" :key="light.id" @click="router.push(`/lights/${light.id}`)">
            <td>#{{ light.id }}</td>
            <td>{{ light.camera_code || '—' }}</td>
            <td>{{ kindTitle(light.kind) }}</td>
            <td>
              <StatusBadge v-if="CATALOG_STATUS[light.status]"
                           :kind="CATALOG_STATUS[light.status].kind"
                           :title="CATALOG_STATUS[light.status].title" />
            </td>
            <td>
              <img v-if="light.ref_crop_url" :src="light.ref_crop_url"
                   style="height: 40px; border-radius: 5px" alt="эталон" />
              <span v-else class="badge muted">нет</span>
            </td>
            <td>
              <img v-if="light.last_crop_url" :src="light.last_crop_url"
                   style="height: 40px; border-radius: 5px" alt="последний" />
              <span v-else class="badge muted">нет</span>
            </td>
            <td>{{ formatDateTime(light.last_analyzed_at) }}</td>
            <td>
              <span v-if="light.confirmed_normal" class="badge success">да</span>
              <span v-else class="badge muted">нет</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
