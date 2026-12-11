<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, pollJob } from '../lib/api'
import { displayText } from '../lib/displayText'
import CameraPicker from '../components/CameraPicker.vue'
import '../analysis.css'

const router = useRouter()
const endpoint = '/api/analyze/current-state'
const pairs = ref([])
const selectedId = ref('')
const loading = ref(true)
const busy = ref(false)
const currentLoaded = ref(false)
const failure = ref('')
const loadError = ref('')
const result = ref(null)
const lifetime = new AbortController()

const cameraItems = computed(() => pairs.value.map(({ id }) => ({ id, label: id.replace(/^pair_/, 'Cam_') })))
const selected = computed(() => pairs.value.find(pair => pair.id === selectedId.value))
onUnmounted(() => lifetime.abort())
onMounted(loadPairs)

watch(selectedId, () => {
  currentLoaded.value = false
  result.value = null
  failure.value = ''
})

async function loadPairs() {
  loading.value = true
  loadError.value = ''
  try {
    pairs.value = await api.get(endpoint)
    selectedId.value = pairs.value[0]?.id || ''
  } catch {
    loadError.value = 'Не удалось загрузить каталог.'
  } finally {
    loading.value = false
  }
}

function frameUrl(role) {
  const pair = selected.value
  const revision = role === 'ref' ? 'original' : pair.revision
  return `${endpoint}/${pair.id}/frames/${role}?v=${revision}`
}

function primaryAction() {
  if (result.value) return router.push({ name: 'analysis', params: { id: result.value.id } })
  return runCheck()
}

async function runCheck() {
  if (busy.value || !selected.value) return
  const { id } = selected.value
  busy.value = true
  currentLoaded.value = false
  failure.value = ''
  result.value = null
  try {
    const job = await api.post(`${endpoint}/${id}/run`)
    if (lifetime.signal.aborted) return
    currentLoaded.value = true
    const state = await pollJob(job.id, { signal: lifetime.signal })
    if (state.state !== 'done' || !state.analysis_id) {
      throw new Error(state.error || 'Проверка не завершилась')
    }
    result.value = await api.get(`/api/analyses/${state.analysis_id}`)
  } catch (error) {
    if (!lifetime.signal.aborted) failure.value = error.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="analysis-page">
    <p class="analysis-intro">Выберите камеру. Система подгрузит текущий кадр и сравнит его с рабочим состоянием.</p>
    <section class="card analysis-workbench" :aria-busy="loading || busy">
      <p v-if="loading" role="status">Загружаем каталог…</p>
      <div v-else-if="loadError">
        <p role="alert">{{ loadError }}</p>
        <button type="button" class="btn secondary" @click="loadPairs">Повторить</button>
      </div>
      <p v-else-if="!pairs.length">В каталоге пока нет камер для проверки.</p>
      <template v-else>
        <div class="analysis-pair-control">
          <CameraPicker v-model="selectedId" :items="cameraItems" :disabled="busy" />
        </div>

        <div v-if="selected" class="analysis-frames">
          <section class="analysis-frame">
            <h2><span>01</span> Рабочее состояние</h2>
            <img :src="frameUrl('ref')" alt="Фото рабочего состояния" />
          </section>
          <section class="analysis-frame">
            <h2><span>02</span> Текущее состояние</h2>
            <img v-if="currentLoaded" :src="frameUrl('cur')" alt="Текущее фото выбранной камеры" />
            <div v-else class="analysis-placeholder">
              <i class="bi bi-image" aria-hidden="true"></i>
              <span>{{ busy ? 'Подгружаем текущий кадр…' : 'Кадр появится при запуске проверки' }}</span>
            </div>
          </section>
        </div>

        <div class="analysis-run">
          <button type="button" class="btn" :disabled="!selected" :aria-disabled="busy || undefined" @click="primaryAction">
            <i v-if="!result" class="bi bi-arrow-left-right" aria-hidden="true"></i>
            {{ result ? 'Подробнее' : 'Подгрузить текущий кадр и сравнить' }}
          </button>
          <span role="status">{{ busy ? (currentLoaded ? 'Сравниваем кадры…' : 'Подгружаем кадр…') : result ? 'Проверка завершена' : '' }}</span>
        </div>
        <p v-if="failure" role="alert" class="analysis-error">{{ displayText(failure) }}</p>
      </template>
    </section>

  </div>
</template>
