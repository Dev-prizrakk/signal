<script setup>
import { displayText } from '../lib/displayText'
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../lib/api'
import DayPicker from '../components/DayPicker.vue'
import { formatDateTime, severityTitle } from '../lib/format'

const overview = ref(null)
const error = ref(false)
const loading = ref(false)

function localDayKey(date) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()]
    .map((part, i) => String(part).padStart(i ? 2 : 4, '0')).join('-')
}

const todayKey = localDayKey(new Date())
const selectedDay = ref(todayKey)
const daily = ref(null)
const dailyLoading = ref(false)
const dailyError = ref(false)
let dailyRequest = 0

const dateFormat = new Intl.DateTimeFormat('ru-RU', {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
})
const dateLabel = computed(() => dateFormat.format(new Date(selectedDay.value + 'T12:00:00')))
const isToday = computed(() => selectedDay.value === todayKey)
const stats = computed(() => [
  { label: 'Новые происшествия за день', value: daily.value?.incidents, to: { path: '/incidents', query: { day: selectedDay.value } }, icon: 'bi-exclamation-triangle' },
  { label: isToday.value ? 'Проверки сегодня' : 'Проверки за день', value: daily.value?.analyses, to: { path: '/analyses', query: { day: selectedDay.value } }, icon: 'bi-clock-history' },
])

async function loadDaily() {
  const request = ++dailyRequest
  daily.value = null
  dailyError.value = false
  dailyLoading.value = true
  try {
    const data = await api.get('/api/overview/day?' + new URLSearchParams({ day: selectedDay.value }))
    if (request === dailyRequest) daily.value = data
  } catch {
    if (request === dailyRequest) dailyError.value = true
  } finally {
    if (request === dailyRequest) dailyLoading.value = false
  }
}

watch(selectedDay, loadDaily, { immediate: true })

async function loadOverview() {
  error.value = false
  loading.value = true
  try {
    overview.value = await api.get('/api/overview')
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

onMounted(loadOverview)
</script>

<template>
  <div class="dispatch">
    <section class="signal-hero">
      <div class="hero-copy">
        <p class="eyebrow">Сигнал · Панель диспетчера</p>
        <h1>Мониторинг светофоров на городских дорогах</h1>
        <p class="intro">Проверяйте кадры с камер, сравнивайте текущее состояние светофоров с рабочим и отслеживайте происшествия в одном месте.</p>
        <router-link :to="{ name: 'current-state' }" class="btn hero-action">Запустить анализ</router-link>
      </div>
      <svg class="signal-art" viewBox="0 0 530 430" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="halo" x1="120" y1="70" x2="412" y2="370" gradientUnits="userSpaceOnUse"><stop stop-color="#EDF5FF"/><stop offset="1" stop-color="#D1E2FF"/></linearGradient>
          <linearGradient id="metal" x1="180" y1="73" x2="334" y2="330" gradientUnits="userSpaceOnUse"><stop stop-color="#374C68"/><stop offset=".58" stop-color="#172944"/><stop offset="1" stop-color="#0C192E"/></linearGradient>
          <linearGradient id="pole" x1="258" x2="291" gradientUnits="userSpaceOnUse"><stop stop-color="#6381A6"/><stop offset=".56" stop-color="#B0C7E4"/><stop offset="1" stop-color="#47698F"/></linearGradient>
          <filter id="shadow" x="85" y="5" width="370" height="420" filterUnits="userSpaceOnUse"><feDropShadow dx="12" dy="20" stdDeviation="17" flood-color="#174478" flood-opacity=".28"/></filter>
        </defs>
        <circle cx="269" cy="214" r="173" fill="url(#halo)"/>
        <circle cx="269" cy="214" r="190" stroke="#C7D9F3" stroke-dasharray="4 8"/>
        <path d="M75 186H126M415 186h42M99 313h61m227 0h44M137 98v34h-34m293-34v34h34M137 349v-34h-34m293 34v-34h34" stroke="#9EBAE0" stroke-width="2.5" stroke-linecap="round"/>
        <ellipse cx="273" cy="399" rx="118" ry="15" fill="#204980" opacity=".12"/>
        <path d="M259 300h31v92a7 7 0 0 1-7 7h-17a7 7 0 0 1-7-7v-92Z" fill="url(#pole)"/>
        <g filter="url(#shadow)">
          <path d="M181 115c-24 0-35 11-35 25l35-5m0 43c-24 0-35 11-35 25l35-5m0 43c-24 0-35 11-35 25l35-5" fill="#213C60" stroke="#213C60" stroke-width="5"/>
          <rect x="177" y="66" width="178" height="264" rx="31" fill="#53749B"/>
          <rect x="168" y="61" width="170" height="264" rx="31" fill="url(#metal)" stroke="#567290" stroke-width="2"/>
          <rect x="189" y="79" width="128" height="227" rx="36" fill="#0B1729"/>
          <circle cx="253" cy="128" r="31" fill="#713747"/>
          <circle cx="253" cy="128" r="24" fill="#F16A72"/>
          <circle cx="253" cy="192" r="31" fill="#79582A"/>
          <circle cx="253" cy="192" r="24" fill="#F1BD68"/>
          <circle cx="253" cy="256" r="31" fill="#256450"/>
          <circle cx="253" cy="256" r="24" fill="#5AD6A2"/>
          <path d="M242 118a14 14 0 0 1 11-6m-11 70a14 14 0 0 1 11-6m-11 70a14 14 0 0 1 11-6" stroke="white" stroke-opacity=".61" stroke-width="3" stroke-linecap="round"/>
        </g>
        <g transform="translate(373 245)">
          <rect width="91" height="45" rx="11" fill="white" stroke="#CADDF7"/>
          <path d="M18 22h7l4-7 5 15 4-8h8" stroke="#1D63CA" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
          <circle cx="68" cy="22" r="4" fill="#309E80"/>
        </g>
      </svg>
    </section>
    <section class="overview-section" aria-labelledby="overview-title" :aria-busy="dailyLoading">
      <div class="summary-head"><div><p class="eyebrow">Рабочие показатели</p><h2 id="overview-title">Сводка системы</h2></div>
        <div class="date-tools">
          <DayPicker v-model="selectedDay" :max-day="todayKey" :label="dateLabel" />
          <button v-if="!isToday" type="button" class="btn secondary small" @click="selectedDay = todayKey">Сегодня</button>
        </div>
      </div>

      <div class="metrics">
        <router-link v-for="stat in stats" :key="stat.label" :to="stat.to" class="metric">
          <div class="metric-top">
            <i class="bi metric-icon" :class="stat.icon" aria-hidden="true"></i>
            <i class="bi bi-arrow-up-right metric-arrow" aria-hidden="true"></i>
          </div>
          <strong>{{ stat.value ?? '—' }}</strong>
          <span>{{ stat.label }}</span>
        </router-link>
      </div>
      <div v-if="dailyError" class="load-error" role="alert">
        <span>Не удалось загрузить показатели за выбранный день.</span>
        <button type="button" class="btn secondary small" @click="loadDaily">Повторить</button>
      </div>
      <p v-else-if="dailyLoading" class="dispatch-note" role="status">Загружаем показатели…</p>
    </section>

    <div v-if="error" class="load-error" role="alert">
      <span>Не удалось загрузить последние события.</span>
      <button type="button" class="btn secondary small" @click="loadOverview">Повторить</button>
    </div>

    <div class="dispatch-columns">
      <section class="ops-panel events">
        <div class="section-head">
          <div>
            <p class="eyebrow">Журнал происшествий</p>
            <h2>Последние события</h2>
          </div>
          <router-link to="/incidents" class="text-link">Весь журнал <i class="bi bi-arrow-right" aria-hidden="true"></i></router-link>
        </div>

        <ul v-if="overview?.recent_incidents.length" class="event-list">
          <li v-for="incident in overview.recent_incidents" :key="incident.id">
            <router-link :to="`/incidents/${incident.id}`" class="event-row">
              <i class="bi bi-exclamation-circle event-icon" :class="{ alert: incident.severity === 'alert' }" aria-hidden="true"></i>
              <div>
                <strong>{{ displayText(incident.title) }}</strong>
                <span v-if="incident.demo" class="badge muted">демо</span>
                <p>{{ incident.camera_title || 'Ручная загрузка' }} · {{ severityTitle(incident.severity) }}</p>
              </div>
              <span class="event-time">{{ formatDateTime(incident.created_at) }}</span>
            </router-link>
          </li>
        </ul>
        <div v-else class="event-empty">
          <span class="event-empty-mark"><i class="bi bi-inbox" aria-hidden="true"></i></span>
          <strong>{{ loading ? 'Загружаем события…' : error ? 'Журнал недоступен' : 'Происшествий пока нет' }}</strong>
          <p v-if="!loading && !error">Здесь появятся отклонения, найденные при анализе кадров.</p>
        </div>
      </section>

      <section class="ops-panel analysis-panel">
        <div class="scan-mark" aria-hidden="true"><i class="bi bi-stoplights"></i></div>
        <p class="eyebrow">Проверка кадров</p>
        <h2>Новый анализ</h2>
        <p class="analysis-description">Выберите камеру в каталоге. Система сравнит текущий кадр с рабочим состоянием и отметит возможные отклонения.</p>
        <router-link :to="{ name: 'current-state' }" class="btn analysis-btn"><i class="bi bi-search" aria-hidden="true"></i> Запустить анализ</router-link>
      </section>
    </div>
    <p class="dispatch-note"><i class="bi bi-info-circle" aria-hidden="true"></i> Результаты анализа помогают найти отклонения, но не заменяют проверку оператором.</p>
  </div>
</template>

<style scoped>
.dispatch {
  --home-edge: #dce5f1;
  --home-blue: #1d5fc6;
  --home-pale: #eaf2ff;
  container-type: inline-size;
}
.signal-hero {
  display:grid; grid-template-columns:minmax(0,1.42fr) minmax(0,1fr);
  align-items:center; gap:clamp(12px,3cqi,40px); min-height:420px;
  padding:12px 0 clamp(38px,6cqi,76px);
}
.hero-copy { padding:16px 0; }
.eyebrow {
  margin:0 0 8px; color:var(--home-blue); font-size:12px; font-weight:700;
  letter-spacing:.075em; text-transform:uppercase;
}
h1,h2 { text-wrap:balance; }
.hero-copy h1 {
  margin:0; max-width:21ch; font-size:clamp(34px,5.25cqi,67px);
  line-height:1.04; letter-spacing:-.043em;
}
.intro {
  max-width:47ch; margin:clamp(14px,2.4cqi,30px) 0 clamp(18px,2.7cqi,34px);
  color:var(--muted); font-size:clamp(16px,1.65cqi,21px); line-height:1.55;
}
.signal-art { display:block; width:100%; min-width:0; max-width:540px; justify-self:end; height:auto; }
.hero-action,.analysis-btn {
  background:white; color:var(--primary); border:1px solid #b5c8ee; border-radius:13px;
  padding:11px 18px; font-weight:700; gap:8px;
}
.hero-action { font-size:16px; }
.hero-action:hover,.analysis-btn:hover { background:#edf4ff; border-color:var(--primary); filter:none; }
.overview-section { border-top:1px solid var(--home-edge); padding-top:clamp(25px,3.8cqi,45px); }
.summary-head { display:flex; align-items:flex-end; justify-content:space-between; gap:12px; margin:0 0 16px; }
h2 { margin:0; font-size:23px; line-height:1.15; letter-spacing:-.025em; }
.summary-head h2 { font-size:clamp(28px,3.35cqi,39px); }
.date-tools { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }
.metrics { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; }
.metric,.ops-panel {
  background:white; border:1px solid var(--home-edge); border-radius:18px;
  box-shadow:0 6px 20px #2349760c; min-width:0;
}
.metric {
  position:relative; display:grid; grid-template-columns:auto minmax(0,1fr);
  grid-template-areas:"icon number" "icon label"; column-gap:14px; align-content:center;
  padding:17px 38px 17px 18px; min-height:96px; color:var(--text); transition:border-color .15s,background .15s;
}
.metric:hover { background:#fafdff; border-color:#a6c3e9; text-decoration:none; }
.metric-top { display:contents; }
.metric-icon,.scan-mark,.event-empty-mark {
  display:grid; place-items:center; width:42px; height:42px; border-radius:11px;
  background:var(--home-pale); color:var(--home-blue); font-size:18px;
}
.metric-icon { grid-area:icon; align-self:center; }
.metric-arrow { position:absolute; top:14px; right:14px; color:#3963a0; font-size:13px; }
.metric strong { grid-area:number; font-size:29px; line-height:1.03; letter-spacing:-.035em; font-variant-numeric:tabular-nums; }
.metric span { grid-area:label; margin-top:4px; color:var(--muted); font-size:13px; }
.dispatch-columns { display:grid; grid-template-columns:minmax(0,1.55fr) minmax(0,1fr); gap:14px; margin-top:14px; }
.ops-panel { padding:clamp(16px,2.5cqi,28px); }
.section-head { display:flex; align-items:flex-end; justify-content:space-between; gap:10px; padding-bottom:14px; border-bottom:1px solid var(--home-edge); }
.text-link { display:inline-flex; align-items:center; gap:6px; color:var(--primary); font-size:13px; font-weight:600; white-space:nowrap; }
.event-empty { display:grid; justify-items:start; gap:4px; padding:19px 0 0; }
.event-empty-mark { margin-bottom:5px; }
.event-empty p,.event-row p,.analysis-description,.dispatch-note { margin:0; color:var(--muted); font-size:13px; }
.event-list { list-style:none; padding:0; margin:0; }
.event-list li + li { border-top:1px solid var(--home-edge); }
.event-row { display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:10px; padding:11px 0; color:var(--text); }
.event-row strong,.event-row p { overflow-wrap:anywhere; }
.event-row:hover strong { color:var(--primary); }
.event-row .badge { margin-left:6px; }
.event-icon { color:var(--warning); }
.event-icon.alert { color:var(--danger); }
.event-time { font-size:11px; color:var(--muted); text-align:right; }
.analysis-panel { background:#ebf3ff; border-color:#d4e4fa; display:flex; flex-direction:column; align-items:flex-start; }
.scan-mark { background:#dbeaff; margin-bottom:14px; }
.analysis-description { margin:8px 0 16px; max-width:39ch; }
.analysis-btn { margin-top:auto; }
.dispatch-note { display:flex; align-items:baseline; gap:8px; margin:14px 0 0; font-size:12px; }
.load-error { display:flex; gap:10px; align-items:center; flex-wrap:wrap; color:var(--warning); margin-top:12px; }
@container (max-width: 700px) {
  .signal-hero { min-height:0; gap:12px; }
  .dispatch-columns { grid-template-columns:minmax(0,1fr); }
}
@container (max-width: 575px) {
  .signal-hero { grid-template-columns:minmax(0,1fr); gap:0; padding:9px 0 25px; }
  .hero-copy { padding:12px 0 0; }
  .signal-art { width:min(73%,300px); justify-self:center; margin:0 auto; }
}
@container (max-width: 425px) {
  .summary-head { align-items:flex-start; flex-direction:column; }
  .metric { grid-template-columns:minmax(0,1fr); grid-template-areas:"icon" "number" "label"; row-gap:6px; padding:12px 12px 14px; }
  .metric strong { font-size:24px; }
  .metric span { margin-top:0; }
  .metric-icon { width:32px; height:32px; font-size:15px; }
  .section-head { align-items:flex-start; flex-direction:column; }
  .event-row { grid-template-columns:auto minmax(0,1fr); }
  .event-time { grid-column:2; text-align:left; }
}
@media (prefers-reduced-motion: reduce) { .metric { transition:none; } }
</style>
