<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api'
import { formatAnalysisStatus, formatDateTime } from '../lib/format'
import LightsTable from '../components/LightsTable.vue'
import ImageCompare from '../components/ImageCompare.vue'

const route = useRoute()
const analysis = ref(null)
const afterMode = ref('cur')
const hasAnnotatedPair = computed(() => Boolean(analysis.value?.annotated_ref_url && analysis.value.annotated_url))
const showAnnotated = computed(() => afterMode.value === 'annotated' && hasAnnotatedPair.value)

const SOURCE_TITLE = {
  image: 'Изображение', pair: 'Пара кадров', video: 'Видео',
  camera: 'Камера', catalog: 'Ручной каталог',
}
const STATUS_KIND = { done: 'success', error: 'danger' }

onMounted(async () => {
  analysis.value = await api.get(`/api/analyses/${route.params.id}`)
  if (hasAnnotatedPair.value) afterMode.value = 'annotated'
})

const metricsList = (metrics) => metrics ? Object.entries(metrics).slice(0, 8) : []

const compareAfter = computed(() => {
  if (!analysis.value) return null
  if (showAnnotated.value) return analysis.value.annotated_url
  if (afterMode.value === 'aligned' && analysis.value.aligned_url) return analysis.value.aligned_url
  return analysis.value.cur_url
})
const compareAfterTitle = computed(() => {
  if (showAnnotated.value) return 'Сейчас (разметка)'
  if (afterMode.value === 'aligned' && analysis.value?.aligned_url) return 'Совмещённый кадр'
  return 'Текущий кадр'
})
</script>

<template>
  <div v-if="analysis">
    <div class="card">
      <div class="row">
        <h2 style="margin: 0; font-size: 17px; flex: 1">
          Проверка #{{ analysis.id }}
        </h2>
        <span class="badge" :class="STATUS_KIND[analysis.status] || 'muted'">{{ formatAnalysisStatus(analysis.status) }}</span>
      </div>
      <p style="font-size: 13px; color: var(--muted); margin: 8px 0 0">
        {{ formatDateTime(analysis.created_at) }} ·
        {{ SOURCE_TITLE[analysis.source] || analysis.source }} ·
        {{ analysis.source_name || '—' }}
        <template v-if="analysis.camera_title"> · камера {{ analysis.camera_code }}</template>
        <span v-if="analysis.demo" class="badge muted" style="margin-left: 6px">демонстрационные данные</span>
      </p>
      <div class="row" style="margin-top: 10px">
        <span class="badge info">светофоров: {{ analysis.lights_found }}</span>
        <span class="badge danger">тревог: {{ analysis.alerts }}</span>
        <span class="badge warning">предупреждений: {{ analysis.warnings }}</span>
        <span v-if="analysis.error" class="badge danger">{{ analysis.error }}</span>
      </div>
    </div>

    <div v-if="analysis.annotated_url" class="card">
      <div class="card-title">
        <i class="bi bi-bounding-boxes"></i>Как система видит кадры
        <span style="flex:1"></span>
        <span class="badge info">Эталон</span>
        <span class="badge success">В норме</span>
        <span class="badge warning">Требует проверки</span>
        <span class="badge danger">Неисправность</span>
        <span class="badge muted">Не виден</span>
      </div>
      <div class="compare">
        <div class="img-frame">
          <img v-if="analysis.annotated_ref_url" :src="analysis.annotated_ref_url"
               alt="Эталонный кадр с рамками детекции" />
          <img v-else :src="analysis.annotated_url" alt="Кадр с рамками детекции" />
          <div class="img-caption">
            <template v-if="analysis.annotated_ref_url">
              Эталонный кадр — пронумерованные светофоры, обнаруженные нейросетью.
            </template>
            <template v-else>
              Кадр с пронумерованными светофорами.
            </template>
          </div>
        </div>
        <div class="img-frame" v-if="analysis.annotated_ref_url">
          <img :src="analysis.annotated_url" alt="Текущий кадр с разметкой состояний" />
          <div class="img-caption">
            Текущий кадр — оценка состояния каждого светофора; для пропавших
            рамка показана в последнем известном месте.
          </div>
        </div>
      </div>
      <p v-if="analysis.alignment && analysis.alignment.camera_moved" class="row" style="font-size: 12.5px; color: var(--warning); margin: 10px 0 0">
        <i class="bi bi-info-circle"></i>
        Камера заметно сместилась или повернулась между кадрами: часть предупреждений
        о наклоне может быть следствием смены ракурса, а не реального наклона.
        Сверьте кадры «до» и «после» ниже.
      </p>
    </div>

    <div v-if="analysis.mode === 'compare'" class="card">
      <div class="card-title"><i class="bi bi-images"></i>Кадры</div>
      <p v-if="analysis.alignment && analysis.alignment.method && analysis.alignment.method !== 'none'"
         style="font-size: 12.5px; color: var(--muted); margin: 0 0 12px">
        Совмещение кадров: {{ analysis.alignment.method === 'homography' ? 'гомография' : 'частичное аффинное' }},
        {{ analysis.alignment.inliers }} совпадений фона
        <template v-if="analysis.alignment.camera_moved">, камера сместилась между кадрами</template>
      </p>
      <p v-else-if="analysis.mode === 'compare'" style="font-size: 12.5px; color: var(--warning); margin: 0 0 12px">
        Кадры не удалось совместить: вердикты по светофорам недостоверны, проверьте пару вручную.
      </p>
      <div v-if="analysis.ref_url && analysis.cur_url" style="margin-bottom: 12px">
        <div v-if="analysis.aligned_url || hasAnnotatedPair" class="row" style="margin-bottom: 8px">
          <span style="font-size: 12.5px; color: var(--muted)">Сравнивать эталон с:</span>
          <button class="btn small" :class="{ secondary: afterMode !== 'cur' }"
                  :aria-pressed="afterMode === 'cur'"
                  @click="afterMode = 'cur'">текущим кадром</button>
          <button v-if="analysis.aligned_url" class="btn small" :class="{ secondary: afterMode !== 'aligned' }"
                  :aria-pressed="afterMode === 'aligned'"
                  @click="afterMode = 'aligned'">совмещённым кадром</button>
          <button v-if="hasAnnotatedPair" class="btn small" :class="{ secondary: !showAnnotated }"
                  :aria-pressed="showAnnotated"
                  @click="afterMode = 'annotated'">с разметкой</button>
        </div>
        <ImageCompare :before="showAnnotated ? analysis.annotated_ref_url : analysis.ref_url" :after="compareAfter"
                      :before-label="showAnnotated ? 'Эталон (разметка)' : 'Эталон'" :after-label="compareAfterTitle" />
        <p style="font-size: 12px; color: var(--muted); margin: 7px 0 0">
          <i class="bi bi-arrows"></i>
          Потяните шторку (или воспользуйтесь клавишами ← →), чтобы сравнить кадры.
        </p>
      </div>
      <div class="grid cols-3">
        <div class="img-frame">
          <img v-if="analysis.ref_url" :src="analysis.ref_url" alt="Эталонный кадр" />
          <div class="img-caption">Эталонный кадр</div>
        </div>
        <div class="img-frame">
          <img v-if="analysis.cur_url" :src="analysis.cur_url" alt="Текущий кадр" />
          <div class="img-caption">Текущий кадр</div>
        </div>
        <div class="img-frame">
          <img v-if="analysis.aligned_url" :src="analysis.aligned_url" alt="Совмещённый кадр" />
          <div v-else class="empty-state" style="padding: 20px">Кадры не совмещались</div>
          <div class="img-caption">Текущий кадр, совмещённый с эталоном</div>
        </div>
      </div>
    </div>
    <div v-else class="card">
      <div class="card-title"><i class="bi bi-image"></i>Кадр</div>
      <div v-if="analysis.annotated_url" class="img-frame" style="max-width: 720px; margin-bottom: 12px">
        <img :src="analysis.annotated_url" alt="Кадр с разметкой" />
      </div>
      <div class="img-frame" style="max-width: 720px" v-if="analysis.cur_url">
        <img :src="analysis.cur_url" alt="Кадр" />
      </div>
    </div>

    <div class="card">
      <div class="card-title"><i class="bi bi-list-check"></i>Обнаруженные светофоры</div>
      <LightsTable :lights="analysis.lights" />

      <details v-for="light in analysis.lights.filter(l => l.metrics && Object.keys(l.metrics).length)"
               :key="'m' + light.number" style="margin-top: 8px">
        <summary style="font-size: 12.5px; color: var(--muted); cursor: pointer">
          Метрики светофора №{{ light.number }}
        </summary>
        <div class="table-wrap" style="margin-top: 6px">
          <table class="panel">
            <tbody>
              <tr v-for="[key, value] in metricsList(light.metrics)" :key="key">
                <td style="width: 200px; color: var(--muted)">{{ key }}</td>
                <td>{{ typeof value === 'number' ? value.toFixed(3) : value }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </details>
    </div>
  </div>
  <div v-else class="empty-state"><span class="spinner"></span></div>
</template>
