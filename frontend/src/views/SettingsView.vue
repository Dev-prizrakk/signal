<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import JobProgress from '../components/JobProgress.vue'

const model = ref(null)
const settings = ref(null)
const catalog = ref(null)
const cameras = ref([])
const job = ref(null)
const jobError = ref(null)
const saved = ref(false)
const error = ref(null)

onMounted(async () => {
  model.value = await api.get('/api/model')
  settings.value = await api.get('/api/settings')
  catalog.value = await api.get('/api/catalog')
  cameras.value = await api.get('/api/cameras')
})

async function saveSettings() {
  saved.value = false
  error.value = null
  try {
    settings.value = await api.put('/api/settings', {
      model_conf: Number(settings.value.model_conf),
      video_sample_sec: Number(settings.value.video_sample_sec),
      video_max_frames: Number(settings.value.video_max_frames),
    })
    saved.value = true
    setTimeout(() => { saved.value = false }, 2500)
  } catch (e) {
    error.value = e.message
  }
}

async function scanCatalog() {
  jobError.value = null
  job.value = await api.post('/api/catalog/scan')
}

async function onScanDone() {
  catalog.value = await api.get('/api/catalog')
  setTimeout(() => { job.value = null }, 600)
}
</script>

<template>
  <div v-if="model && settings">
    <div class="grid cols-2">
      <div class="card">
        <div class="card-title"><i class="bi bi-cpu"></i>Модель обнаружения</div>
        <div class="table-wrap">
          <table class="panel">
            <tbody>
              <tr><td style="color: var(--muted); width: 220px">Движок</td><td>{{ model.engine }}</td></tr>
              <tr><td style="color: var(--muted)">Версия Ultralytics</td><td>{{ model.ultralytics_version }}</td></tr>
              <tr><td style="color: var(--muted)">Веса сегментации</td><td style="font-size: 12.5px">{{ model.segment_weights }} ({{ model.segment_size_mb }} МБ)</td></tr>
              <tr><td style="color: var(--muted)">Классы</td><td>0 — {{ model.segment_classes['0'] }}, 1 — {{ model.segment_classes['1'] }}</td></tr>
              <tr><td style="color: var(--muted)">Модель фона (движущиеся объекты)</td><td style="font-size: 12.5px">{{ model.moving_weights }}</td></tr>
              <tr><td style="color: var(--muted)">Устройство</td><td>{{ model.device }}</td></tr>
              <tr><td style="color: var(--muted)">Размер входа</td><td>{{ model.imgsz }}</td></tr>
              <tr><td style="color: var(--muted)">Происхождение</td><td>{{ model.source }}</td></tr>
            </tbody>
          </table>
        </div>
        <p v-for="note in model.notes" :key="note"
           style="font-size: 12.5px; color: var(--muted); margin: 8px 0 0">
          {{ note }}
        </p>
      </div>

      <div class="card">
        <div class="card-title"><i class="bi bi-sliders"></i>Параметры обработки</div>
        <label class="field">Порог уверенности модели ({{ settings.model_conf }})</label>
        <input v-model.number="settings.model_conf" type="number" min="0.05" max="0.9" step="0.05" />
        <label class="field" style="margin-top: 12px">Интервал выборки кадров видео, сек</label>
        <input v-model.number="settings.video_sample_sec" type="number" min="5" max="300" step="5" />
        <label class="field" style="margin-top: 12px">Максимум кадров из одного видео</label>
        <input v-model.number="settings.video_max_frames" type="number" min="2" max="60" />
        <label class="field" style="margin-top: 12px">Порог предупреждения наклона, градусы</label>
        <input v-model.number="settings.tilt_warn_deg" type="number" min="2" max="15" step="0.5" />
        <label class="field" style="margin-top: 12px">Порог тревоги наклона, градусы</label>
        <input v-model.number="settings.tilt_alert_deg" type="number" min="3" max="20" step="0.5" />
        <div class="row" style="margin-top: 14px">
          <button class="btn" @click="saveSettings"><i class="bi bi-save"></i>Сохранить</button>
          <span v-if="saved" class="badge success">Сохранено</span>
          <span v-if="error" class="badge danger">{{ error }}</span>
        </div>
        <p style="font-size: 12px; color: var(--muted); margin: 10px 0 0">
          Порог уверенности влияет на детекцию: ниже порог — больше объектов,
          включая сомнительные; выше — меньше ложных срабатываний.
          Пороги наклона задают чувствительность к изменению положения
          светофора: предупреждение — заметный наклон, тревога — сильный.
          При смене ракурса камеры возможны ложные предупреждения —
          сверяйте с кадром «до/после».
        </p>
      </div>
    </div>

    <div class="card" style="margin-top: 16px">
      <div class="card-title"><i class="bi bi-folder2-open"></i>Ручной каталог изображений</div>
      <p style="font-size: 13px; color: var(--muted); margin: 0 0 10px">
        Поместите изображения в папку <code>{{ catalog.directory }}</code> на сервере.
        Пары кадров с именами <code>*_ref</code> и <code>*_cur</code> сравниваются,
        одиночные изображения проходят обнаружение. Повторная индексация обрабатывает
        только новые или изменённые файлы.
      </p>
      <div class="row">
        <span class="badge info">файлов: {{ catalog.files }}</span>
        <span class="badge warning">ожидают обработки: {{ catalog.pending }}</span>
        <span style="flex: 1"></span>
        <button class="btn" :disabled="!!job" @click="scanCatalog">
          <i class="bi bi-arrow-repeat"></i>Индексировать
        </button>
      </div>
      <JobProgress v-if="job" :job-id="job.id" title="Индексация ручного каталога"
                   @done="onScanDone" @error="jobError = $event" />
      <div v-if="jobError" class="badge danger" style="margin-top: 10px">
        Ошибка: {{ jobError.error || 'неизвестная' }}
      </div>
    </div>

    <div class="card" style="margin-top: 16px">
      <div class="card-title"><i class="bi bi-camera-video"></i>Источники данных</div>
      <div class="table-wrap">
        <table class="panel">
          <thead><tr><th>Идентификатор</th><th>Участок</th><th>Тип</th><th>Состояние</th><th>Примечание</th></tr></thead>
          <tbody>
            <tr v-for="camera in cameras" :key="camera.id" style="cursor: default">
              <td>{{ camera.code }}</td>
              <td>{{ camera.title }}</td>
              <td>{{ camera.is_demo ? 'Демонстрационная запись' : 'Не подключено' }}</td>
              <td>
                <span class="badge" :class="camera.has_video ? 'success' : 'muted'">
                  {{ camera.has_video ? 'онлайн' : 'нет источника' }}
                </span>
              </td>
              <td style="font-size: 12px; color: var(--muted)">{{ camera.note }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p style="font-size: 12.5px; color: var(--muted); margin: 12px 0 0">
        Подключение реальных RTSP-камер не реализовано в текущей версии —
        архитектура предусматривает его добавлением источника «rtsp» у камеры.
      </p>
    </div>
  </div>
  <div v-else class="empty-state"><span class="spinner"></span></div>
</template>
