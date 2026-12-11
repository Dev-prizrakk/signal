<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api'
import { formatDateTime, kindTitle, mountTitle, CATALOG_STATUS, LIGHT_STATUS } from '../lib/format'
import StatusBadge from '../components/StatusBadge.vue'

const route = useRoute()
const light = ref(null)

onMounted(async () => {
  light.value = await api.get(`/api/lights/${route.params.id}`)
})

async function confirmNormal() {
  await api.post(`/api/lights/${route.params.id}/confirm`)
  light.value = await api.get(`/api/lights/${route.params.id}`)
}
</script>

<template>
  <div v-if="light">
    <div class="grid cols-2" style="grid-template-columns: 1.4fr 1fr">
      <div>
        <div class="card">
          <div class="row" style="margin-bottom: 10px">
            <h2 style="margin: 0; font-size: 17px; flex: 1">Светофор #{{ light.id }}</h2>
            <StatusBadge v-if="CATALOG_STATUS[light.status]"
                         :kind="CATALOG_STATUS[light.status].kind"
                         :title="CATALOG_STATUS[light.status].title" />
            <span v-if="light.confirmed_normal" class="badge success">эталон подтверждён оператором</span>
          </div>
          <p style="font-size: 13px; color: var(--muted); margin: 0">
            {{ kindTitle(light.kind) }} · {{ mountTitle(light.mount) }} ·
            камера {{ light.camera_code || '—' }}
            {{ light.camera_title ? '· ' + light.camera_title : '' }}
          </p>

          <div class="compare" style="margin-top: 14px">
            <div class="img-frame">
              <img v-if="light.ref_crop_url" :src="light.ref_crop_url" alt="Эталонное изображение" />
              <div v-else class="empty-state">Нет данных</div>
              <div class="img-caption">Эталонное состояние</div>
            </div>
            <div class="img-frame">
              <img v-if="light.last_crop_url" :src="light.last_crop_url" alt="Последнее изображение" />
              <div v-else class="empty-state">Нет данных</div>
              <div class="img-caption">Последний кадр · {{ formatDateTime(light.last_analyzed_at) }}</div>
            </div>
          </div>

          <button class="btn secondary small" style="margin-top: 14px" @click="confirmNormal">
            <i class="bi bi-check2-circle"></i>Подтвердить нормальное состояние
          </button>
        </div>

        <div class="card">
          <div class="card-title"><i class="bi bi-clock-history"></i>История изменений</div>
          <div class="table-wrap">
            <table class="panel">
              <thead><tr><th>Дата</th><th>Проверка</th><th>Вердикт</th><th>Описание</th><th>Кадр</th></tr></thead>
              <tbody>
                <tr v-if="!light.history.length" class="empty"><td colspan="5">История пуста</td></tr>
                <tr v-for="entry in light.history" :key="entry.created_at + entry.status">
                  <td>{{ formatDateTime(entry.created_at) }}</td>
                  <td>
                    <router-link v-if="entry.source_name"
                                 :to="`/analyses/${entry.id || ''}`"
                                 style="font-size: 12.5px">{{ entry.source_name }}</router-link>
                    <span v-else style="font-size: 12.5px">{{ entry.source }}</span>
                  </td>
                  <td>
                    <StatusBadge v-if="LIGHT_STATUS[entry.status]"
                                 :kind="LIGHT_STATUS[entry.status].kind"
                                 :title="LIGHT_STATUS[entry.status].title" />
                  </td>
                  <td style="font-size: 12.5px; color: var(--muted)">{{ entry.reason }}</td>
                  <td>
                    <img v-if="entry.crop_url" :src="entry.crop_url"
                         style="height: 36px; border-radius: 4px" alt="кадр" />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title"><i class="bi bi-bell"></i>Происшествия светофора</div>
        <div v-if="!light.incidents.length" class="empty-state" style="padding: 18px">
          <i class="bi bi-check2-circle"></i>Происшествий нет
        </div>
        <ul v-else class="timeline">
          <li v-for="incident in light.incidents" :key="incident.id">
            <div class="t-title">
              <router-link :to="`/incidents/${incident.id}`">{{ incident.title }}</router-link>
            </div>
            <div class="t-meta">{{ formatDateTime(incident.created_at) }} ·
              {{ incident.severity === 'alert' ? 'тревога' : 'предупреждение' }}</div>
          </li>
        </ul>
      </div>
    </div>
  </div>
  <div v-else class="empty-state"><span class="spinner"></span></div>
</template>
