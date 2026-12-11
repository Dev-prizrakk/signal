<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, pollJob } from '../lib/api'
import JobProgress from '../components/JobProgress.vue'
import ImageCompare from '../components/ImageCompare.vue'

const router = useRouter()
const demos = ref([])
const job = ref(null)
const jobTitle = ref('')
const jobError = ref(null)
const resultAnalysis = ref(null)
const afterMode = ref('cur')

const imageFile = ref(null)
const refFile = ref(null)
const curFile = ref(null)
const videoFile = ref(null)
const cameraId = ref('')
const cameras = ref([])

onMounted(async () => {
  demos.value = await api.get('/api/analyze/demos').catch(() => [])
  cameras.value = await api.get('/api/cameras').catch(() => [])
})

function reset() {
  job.value = null
  jobError.value = null
  resultAnalysis.value = null
  afterMode.value = 'cur'
}

// С чем сравнивать эталон в шторке: сырой текущий кадр или совмещённый с эталоном.
const compareAfter = computed(() => {
  if (!resultAnalysis.value) return null
  if (afterMode.value === 'aligned' && resultAnalysis.value.aligned_url) return resultAnalysis.value.aligned_url
  return resultAnalysis.value.cur_url
})
const compareAfterTitle = computed(() =>
  afterMode.value === 'aligned' && resultAnalysis.value?.aligned_url ? 'Совмещённый кадр' : 'Текущий кадр')

async function runJob(promise, title) {
  reset()
  jobTitle.value = title
  try {
    job.value = await promise
  } catch (e) {
    jobError.value = { error: e.message }
  }
}

async function onJobDone(state) {
  if (state.analysis_id) {
    resultAnalysis.value = await api.get(`/api/analyses/${state.analysis_id}`)
  } else {
    setTimeout(() => router.push('/analyses'), 400)
  }
}

function submitImage() {
  if (!imageFile.value?.files?.length) return
  const form = new FormData()
  form.append('file', imageFile.value.files[0])
  if (cameraId.value) form.append('camera_id', cameraId.value)
  runJob(api.upload('/api/analyze/image', form),
    'Обнаружение светофоров на изображении')
}

function submitPair() {
  if (!refFile.value?.files?.length || !curFile.value?.files?.length) return
  const form = new FormData()
  form.append('ref', refFile.value.files[0])
  form.append('cur', curFile.value.files[0])
  if (cameraId.value) form.append('camera_id', cameraId.value)
  runJob(api.upload('/api/analyze/pair', form), 'Сравнение пары кадров')
}

function submitVideo() {
  if (!videoFile.value?.files?.length) return
  const form = new FormData()
  form.append('file', videoFile.value.files[0])
  if (cameraId.value) form.append('camera_id', cameraId.value)
  runJob(api.upload('/api/analyze/video', form), 'Обработка видеозаписи')
}

function runDemo(demo) {
  runJob(api.post(`/api/analyze/demos/${demo.id}`), `Демонстрационная пара: ${demo.name}`)
}
</script>

<template>
  <div class="card">
    <div class="card-title"><i class="bi bi-camera"></i>Привязка к камере (необязательно)</div>
    <div class="row">
      <select v-model="cameraId" style="width: auto">
        <option value="">Без привязки к камере</option>
        <option v-for="camera in cameras.filter(c => c.status === 'online')" :key="camera.id"
                :value="camera.id">{{ camera.code }} · {{ camera.title }}</option>
      </select>
      <span style="font-size: 12.5px; color: var(--muted)">
        С привязкой результаты попадают в каталог светофоров камеры.
      </span>
    </div>
  </div>

  <div class="grid cols-3" style="margin-top: 16px">
    <div class="card">
      <div class="card-title"><i class="bi bi-image"></i>Изображение</div>
      <p style="font-size: 13px; color: var(--muted)">
        Загрузите кадр, чтобы найти на нём все светофоры. Сравнение с эталоном
        в этом режиме не выполняется.
      </p>
      <div class="dropzone">
        <input ref="imageFile" type="file" accept="image/*" />
      </div>
      <button class="btn" style="margin-top: 12px" :disabled="!!job" @click="submitImage">
        <i class="bi bi-search"></i>Найти светофоры
      </button>
    </div>

    <div class="card">
      <div class="card-title"><i class="bi bi-arrow-left-right"></i>Пара кадров</div>
      <p style="font-size: 13px; color: var(--muted)">
        Эталонный и текущий кадр одной камеры. Система совместит их и проверит
        состояние каждого светофора.
      </p>
      <label class="field">Эталонный кадр</label>
      <input ref="refFile" type="file" accept="image/*" />
      <label class="field" style="margin-top: 10px">Текущий кадр</label>
      <input ref="curFile" type="file" accept="image/*" />
      <button class="btn" style="margin-top: 12px" :disabled="!!job" @click="submitPair">
        <i class="bi bi-arrow-left-right"></i>Сравнить кадры
      </button>
    </div>

    <div class="card">
      <div class="card-title"><i class="bi bi-film"></i>Видеозапись</div>
      <p style="font-size: 13px; color: var(--muted)">
        Из видео берутся кадры с заданным интервалом (настройки), первый кадр —
        эталон записи. Обработка идёт в фоне.
      </p>
      <div class="dropzone">
        <input ref="videoFile" type="file" accept="video/*" />
      </div>
      <button class="btn" style="margin-top: 12px" :disabled="!!job" @click="submitVideo">
        <i class="bi bi-play-btn"></i>Обработать видео
      </button>
    </div>
  </div>

  <div class="card" v-if="demos.length" style="margin-top: 16px">
    <div class="card-title"><i class="bi bi-collection"></i>Демонстрационные пары из материалов проекта</div>
    <div class="row">
      <button v-for="demo in demos.filter(d => d.has_files)" :key="demo.id"
              class="btn secondary small" :disabled="!!job || !demo.has_files" @click="runDemo(demo)">
        <i class="bi bi-play-circle"></i>{{ demo.name }}
      </button>
    </div>
    <p style="font-size: 12px; color: var(--muted); margin: 10px 0 0">
      Пары кадров из task-source (реальные городские камеры; в примере
      «поломка смоделирована» неисправность нарисована на кадре).
    </p>
  </div>

  <template v-if="job">
    <JobProgress :job-id="job.id" :title="jobTitle" @done="onJobDone" @error="jobError = $event" />
  </template>

  <div v-if="jobError" class="card">
    <div class="badge danger"><i class="bi bi-exclamation-triangle"></i>
      Ошибка обработки: {{ jobError.error || 'неизвестная ошибка' }}</div>
  </div>

  <div v-if="resultAnalysis" class="card">
    <div class="card-title">
      <i class="bi bi-clipboard-check"></i>Результаты
      <span style="flex: 1"></span>
      <router-link class="btn ghost small" :to="`/analyses/${resultAnalysis.id}`">
        Открыть полностью
      </router-link>
    </div>
    <div v-if="resultAnalysis.annotated_url" class="compare">
      <div class="img-frame">
        <img v-if="resultAnalysis.annotated_ref_url" :src="resultAnalysis.annotated_ref_url"
             alt="Эталон с рамками детекции" />
        <img v-else :src="resultAnalysis.annotated_url" alt="Кадр с разметкой" />
        <div class="img-caption">Эталон с пронумерованными светофорами</div>
      </div>
      <div class="img-frame" v-if="resultAnalysis.annotated_ref_url">
        <img :src="resultAnalysis.annotated_url" alt="Текущий кадр с разметкой" />
        <div class="img-caption">Как система видит текущий кадр: оценка состояния</div>
      </div>
    </div>
    <div v-if="resultAnalysis.ref_url && resultAnalysis.cur_url" style="margin-top: 12px">
      <div v-if="resultAnalysis.aligned_url" class="row" style="margin-bottom: 8px">
        <span style="font-size: 12.5px; color: var(--muted)">Сравнивать эталон с:</span>
        <button class="btn small" :class="{ secondary: afterMode !== 'cur' }"
                @click="afterMode = 'cur'">текущим кадром</button>
        <button class="btn small" :class="{ secondary: afterMode !== 'aligned' }"
                @click="afterMode = 'aligned'">совмещённым кадром</button>
      </div>
      <ImageCompare :before="resultAnalysis.ref_url" :after="compareAfter"
                    before-label="Эталон" :after-label="compareAfterTitle" />
      <p style="font-size: 12px; color: var(--muted); margin: 7px 0 0">
        <i class="bi bi-arrows"></i>
        Потяните шторку (или воспользуйтесь клавишами ← →), чтобы сравнить кадры.
      </p>
    </div>
    <div v-if="resultAnalysis.aligned_url || resultAnalysis.cur_url" class="compare" style="margin-top: 12px">
      <div class="img-frame">
        <img v-if="resultAnalysis.ref_url" :src="resultAnalysis.ref_url" alt="Эталон" />
        <div v-else class="empty-state">Режим обнаружения</div>
        <div class="img-caption">Эталонный кадр</div>
      </div>
      <div class="img-frame">
        <img v-if="resultAnalysis.aligned_url" :src="resultAnalysis.aligned_url" alt="Совмещённый кадр" />
        <img v-else-if="resultAnalysis.cur_url" :src="resultAnalysis.cur_url" alt="Текущий кадр" />
        <div class="img-caption">Текущий кадр (совмещён с эталоном)</div>
      </div>
    </div>
    <div class="row" style="margin-top: 12px">
      <span class="badge info">найдено светофоров: {{ resultAnalysis.lights_found }}</span>
      <span class="badge danger">тревог: {{ resultAnalysis.alerts }}</span>
      <span class="badge warning">предупреждений: {{ resultAnalysis.warnings }}</span>
    </div>
  </div>
</template>
