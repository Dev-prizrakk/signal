<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import JobProgress from '../components/JobProgress.vue'

const route = useRoute()
const camera = ref(null)
const job = ref(null)
const jobError = ref(null)
const positionSec = ref(60)
const playerTime = ref(0)
const videoEl = ref(null)

const loading = ref(true)
onMounted(async () => {
  camera.value = await api.get(`/api/cameras/${route.params.id}`)
  loading.value = false
})

const duration = computed(() => camera.value?.video_info?.duration_sec || 0)

function syncFromPlayer() {
  if (videoEl.value) positionSec.value = Math.round(videoEl.value.currentTime)
}

async function analyze() {
  jobError.value = null
  job.value = await api.post(`/api/cameras/${route.params.id}/analyze`,
    { position_sec: Number(positionSec.value) || 0 })
}

async function confirmReference() {
  jobError.value = null
  await api.post(`/api/cameras/${route.params.id}/confirm-reference`,
    { position_sec: Number(positionSec.value) || 0 })
  camera.value = await api.get(`/api/cameras/${route.params.id}`)
}

function onJobDone() { setTimeout(() => { job.value = null; loadCamera() }, 600) }
async function loadCamera() {
  camera.value = await api.get(`/api/cameras/${route.params.id}`)
}

const STATUS_TITLE = { done: 'Успешно', error: 'Ошибка', processing: 'Выполняется', pending: 'Ожидает' }
</script>

<template>
  <div v-if="camera">
    <div class="grid cols-2" style="grid-template-columns: 1.7fr 1fr">
      <div>
        <div class="card" style="padding: 0; overflow: hidden">
          <video ref="videoEl" v-if="camera.has_video" :src="`/api/cameras/${camera.id}/video`"
                 controls preload="metadata" muted
                 style="width: 100%; aspect-ratio: 16/9; background: #050a14; display: block"
                 @timeupdate="syncFromPlayer"></video>
          <div v-else class="camera-off" style="aspect-ratio: 16/9">
            <i class="bi bi-camera-video-off"></i>
            <div>Видеопоток отсутствует</div>
          </div>
          <div class="img-caption" style="display: flex; align-items: center; gap: 8px">
            <b>{{ camera.code }}</b>
            <span v-if="camera.is_demo" class="badge info">Демонстрационный источник</span>
            <span v-else class="badge muted">Не подключено</span>
            <span style="flex: 1"></span>
            <span v-if="duration">длительность записи: {{ Math.round(duration / 60) }} мин</span>
          </div>
        </div>

        <JobProgress v-if="job" :job-id="job.id"
                     :title="`Проверка кадра камеры ${camera.code}`"
                     @done="onJobDone" @error="jobError = $event" />

        <div v-if="jobError" class="card">
          <div class="badge danger"><i class="bi bi-exclamation-triangle"></i>
            Не удалось выполнить проверку: {{ jobError.error || 'ошибка' }}</div>
        </div>

        <div class="card">
          <div class="card-title"><i class="bi bi-clipboard-data"></i>Последние проверки</div>
          <div class="table-wrap">
            <table class="panel">
              <thead><tr><th>Время</th><th>Кадр</th><th>Режим</th><th>Тревог</th><th>Предупреждений</th><th>Статус</th></tr></thead>
              <tbody>
                <tr v-if="!camera.analyses.length" class="empty"><td colspan="6">Проверок ещё не было</td></tr>
                <tr v-for="analysis in camera.analyses" :key="analysis.id"
                    @click="$router.push(`/analyses/${analysis.id}`)">
                  <td>{{ formatDateTime(analysis.created_at) }}</td>
                  <td style="font-size: 12.5px">{{ analysis.source_name }}</td>
                  <td>{{ analysis.mode === 'compare' ? 'Сравнение' : 'Обнаружение' }}</td>
                  <td>{{ analysis.alerts }}</td>
                  <td>{{ analysis.warnings }}</td>
                  <td><span class="badge" :class="{ success: analysis.status === 'done', danger: analysis.status === 'error' }"
                       >{{ STATUS_TITLE[analysis.status] || analysis.status }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div>
        <div class="card">
          <div class="card-title"><i class="bi bi-geo-alt"></i>Сведения об источнике</div>
          <p style="font-size: 13px; margin: 0 0 8px">{{ camera.title }}</p>
          <p style="font-size: 12.5px; color: var(--muted); margin: 0 0 8px">
            Идентификатор: {{ camera.code }}
            <template v-if="camera.lat != null"><br />Координаты: {{ camera.lat.toFixed(6) }}, {{ camera.lon.toFixed(6) }}</template>
          </p>
          <p style="font-size: 12.5px; color: var(--muted)">{{ camera.note }}</p>
        </div>

        <div class="card" v-if="camera.has_video">
          <div class="card-title"><i class="bi bi-play-btn"></i>Проверка кадра</div>
          <label class="field">Позиция в записи, секунды (текущая: {{ playerTime }})</label>
          <div class="row">
            <input v-model.number="positionSec" type="number" min="0"
                   :max="Math.round(duration)" style="width: 120px" />
            <span style="color: var(--muted); font-size: 12.5px">из {{ Math.round(duration) }} с</span>
          </div>
          <div class="row" style="margin-top: 12px">
            <button class="btn" :disabled="!!job" @click="analyze">
              <i class="bi bi-search"></i>Проверить кадр
            </button>
            <button class="btn secondary" :disabled="!!job" @click="confirmReference">
              <i class="bi bi-check2-circle"></i>Подтвердить как эталон
            </button>
          </div>
          <p style="font-size: 12px; color: var(--muted); margin: 10px 0 0">
            Кадр сравнивается с эталонным кадром камеры. Первый проверенный кадр
            становится эталоном. «Подтвердить как эталон» фиксирует текущий кадр
            как нормальное состояние светофоров этой камеры.
          </p>
        </div>

        <div class="card">
          <div class="card-title"><i class="bi bi-bell"></i>Происшествия камеры</div>
          <div v-if="!camera.incidents.length" class="empty-state" style="padding: 18px">
            <i class="bi bi-check2-circle"></i>Происшествий нет
          </div>
          <ul v-else class="timeline">
            <li v-for="incident in camera.incidents" :key="incident.id">
              <div class="t-title">
                <router-link :to="`/incidents/${incident.id}`">{{ incident.title }}</router-link>
              </div>
              <div class="t-meta">{{ formatDateTime(incident.created_at) }} ·
                {{ incident.severity === 'alert' ? 'тревога' : 'предупреждение' }}</div>
            </li>
          </ul>
        </div>

        <div class="card" v-if="camera.analyses.length && camera.analyses.find(a => a.annotated_url)">
          <div class="card-title"><i class="bi bi-bounding-boxes"></i>Последняя проверка с разметкой</div>
          <div class="img-frame">
            <img :src="camera.analyses.find(a => a.annotated_url).annotated_url"
                 alt="Кадр камеры с разметкой светофоров" />
            <div class="img-caption">
              {{ camera.analyses.find(a => a.annotated_url).source_name }} —
              рамки светофоров и их состояние по вердикту системы
            </div>
          </div>
        </div>

        <div class="card" v-if="camera.ref_frame_url">
          <div class="card-title"><i class="bi bi-image"></i>Эталонный кадр</div>
          <div class="img-frame">
            <img :src="camera.ref_frame_url" alt="Эталонный кадр камеры" />
          </div>
        </div>
      </div>
    </div>
  </div>
  <div v-else class="empty-state"><span class="spinner"></span></div>
</template>
