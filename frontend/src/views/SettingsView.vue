<script setup>
import { displayText } from '../lib/displayText'
import { onMounted, ref } from 'vue'
import { api } from '../lib/api'

const model = ref(null)
const settings = ref(null)
const saved = ref(false)
const error = ref(null)

onMounted(async () => {
  model.value = await api.get('/api/model')
  settings.value = await api.get('/api/settings')
})

async function saveSettings() {
  saved.value = false
  error.value = null
  try {
    settings.value = await api.put('/api/settings', {
      model_conf: Number(settings.value.model_conf),
      tilt_warn_deg: Number(settings.value.tilt_warn_deg),
      tilt_alert_deg: Number(settings.value.tilt_alert_deg),
    })
    saved.value = true
    setTimeout(() => { saved.value = false }, 2500)
  } catch (e) {
    error.value = e.message
  }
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
          {{ displayText(note) }}
        </p>
      </div>

      <div class="card">
        <div class="card-title"><i class="bi bi-sliders"></i>Параметры обработки</div>
        <label class="field">Порог уверенности модели ({{ settings.model_conf }})</label>
        <input v-model.number="settings.model_conf" type="number" min="0.05" max="0.9" step="0.05" />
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

  </div>
  <div v-else class="empty-state"><span class="spinner"></span></div>
</template>
