<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { displayText } from '../lib/displayText'
import { api } from '../lib/api'
import LightsTable from '../components/LightsTable.vue'
import ImageCompare from '../components/ImageCompare.vue'

const route = useRoute()
const analysis = ref(null)
const error = ref('')
const reference = computed(() => analysis.value?.annotated_ref_url || analysis.value?.ref_url)
const current = computed(() => analysis.value?.annotated_url || analysis.value?.cur_url)
const cameraLabel = computed(() =>
  displayText(analysis.value?.source_name)?.match(/^Cam_\d+\b/u)?.[0] || analysis.value?.camera_code
)
const warning = computed(() => {
  const item = analysis.value
  if (item?.status !== 'done' || item?.mode !== 'compare') return ''
  if (!item.alignment || item.alignment.method === 'none') {
    return 'Кадры не удалось совместить. Проверьте состояние по фото вручную.'
  }
  if (item.alignment.camera_moved) {
    return 'Ракурс камеры изменился. Предупреждения о наклоне стоит проверить вручную.'
  }
  return ''
})

onMounted(async () => {
  try {
    analysis.value = await api.get(`/api/analyses/${route.params.id}`)
  } catch (e) {
    error.value = displayText(e.message)
  }
})
</script>

<template>
  <div v-if="error" class="card" role="alert">Не удалось открыть результаты: {{ error }}</div>
  <div v-else-if="analysis" class="analysis-page">
    <section class="card analysis-workbench">
      <div class="card-title">
        <i class="bi bi-images" aria-hidden="true"></i>Кадры с разметкой
        <span v-if="cameraLabel" class="badge info">{{ cameraLabel }}</span>
        <span v-if="analysis.demo" class="badge muted">Демонстрационные данные</span>
      </div>
      <p v-if="analysis.status === 'error'" class="analysis-error" role="alert">
        {{ displayText(analysis.error) || 'Проверка завершилась с ошибкой.' }}
      </p>
      <p v-else-if="analysis.status !== 'done'" role="status">Проверка ещё не завершена.</p>
      <p v-if="warning" class="analysis-warning"><i class="bi bi-info-circle" aria-hidden="true"></i> {{ warning }}</p>
      <div v-if="reference || current" class="analysis-frames" :class="{ 'analysis-frames-single': !reference || !current }">
        <section v-if="reference" class="analysis-frame">
          <h2>Рабочее состояние</h2>
          <img :src="reference" :alt="analysis.annotated_ref_url ? 'Фото рабочего состояния с разметкой' : 'Фото рабочего состояния'" />
        </section>
        <section v-if="current" class="analysis-frame">
          <h2>{{ analysis.mode === 'compare' ? 'Текущее состояние' : 'Проверенный кадр' }}</h2>
          <img :src="current" :alt="analysis.annotated_url ? 'Фото с разметкой' : 'Фото без разметки'" />
        </section>
      </div>
      <details v-if="reference && current" class="analysis-slider">
        <summary>Сравнить кадры шторкой</summary>
        <ImageCompare :before="reference" :after="current" before-label="Рабочее состояние" after-label="Текущее состояние" />
      </details>
    </section>

    <section v-if="analysis.status === 'done'" class="card analysis-workbench">
      <div class="card-title"><i class="bi bi-list-check" aria-hidden="true"></i>Состояние светофоров</div>
      <LightsTable :lights="analysis.lights || []" />
    </section>
  </div>
  <div v-else class="empty-state" role="status"><span class="spinner"></span> Загрузка результатов…</div>
</template>
