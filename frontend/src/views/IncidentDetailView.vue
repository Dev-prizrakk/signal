<script setup>
import { displayText } from '../lib/displayText'
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api'
import { formatDateTime, INCIDENT_STATUSES } from '../lib/format'
import StatusBadge from '../components/StatusBadge.vue'

const route = useRoute()
const incident = ref(null)
const users = ref([])
const comment = ref('')
const busy = ref(false)
const error = ref(null)

const STATUS_KIND = {
  new: 'info', review: 'warning', in_work: 'info',
  confirmed: 'success', rejected: 'muted', closed: 'muted',
}
const severity = computed(() =>
  incident.value?.severity === 'alert'
    ? { kind: 'danger', title: 'Тревога' }
    : { kind: 'warning', title: 'Предупреждение' })

async function load() {
  incident.value = await api.get(`/api/incidents/${route.params.id}`)
}

onMounted(async () => {
  await load()
  users.value = await api.get('/api/users').catch(() => [])
})

async function update(fields) {
  busy.value = true
  error.value = null
  try {
    incident.value = await api.patch(`/api/incidents/${route.params.id}`, fields)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function submitComment() {
  if (!comment.value.trim()) return
  await update({ comment: comment.value.trim() })
  comment.value = ''
}

async function setStatus(status) { await update({ status }) }
</script>

<template>
  <div v-if="incident">
    <div class="grid cols-2" style="grid-template-columns: 1.6fr 1fr">
      <div>
        <div class="card">
          <div class="row" style="margin-bottom: 12px">
            <h2 style="margin: 0; font-size: 18px; flex: 1">
              Происшествие #{{ incident.id }} · {{ displayText(incident.title) }}
            </h2>
            <StatusBadge :kind="severity.kind" :title="severity.title" />
            <StatusBadge :kind="STATUS_KIND[incident.status]"
                         :title="INCIDENT_STATUSES[incident.status]" />
          </div>
          <div style="color: var(--muted); font-size: 13px; margin-bottom: 14px">
            <i class="bi bi-geo-alt"></i>
            {{ incident.camera_title || 'Ручная загрузка' }}
            <template v-if="incident.camera_code"> · {{ incident.camera_code }}</template>
            · зарегистрировано {{ formatDateTime(incident.created_at) }}
            <span v-if="incident.demo" class="badge muted" style="margin-left: 6px">
              демонстрационные данные
            </span>
          </div>
          <p style="font-size: 13.5px">{{ displayText(incident.description) }}</p>

          <div class="compare">
            <div class="img-frame">
              <img v-if="incident.ref_image" :src="incident.ref_image" alt="Фото рабочего состояния" />
              <div v-else class="empty-state">Фото рабочего состояния нет</div>
              <div class="img-caption">Рабочее состояние</div>
            </div>
            <div class="img-frame">
              <img v-if="incident.cur_image" :src="incident.cur_image" alt="Текущий кадр" />
              <div v-else class="empty-state">Текущего кадра нет</div>
              <div class="img-caption">Состояние на момент обнаружения</div>
            </div>
          </div>
          <div v-if="incident.ref_crop_image || incident.crop_image" class="incident-crops">
            <figure class="img-frame">
              <img v-if="incident.ref_crop_image" :src="incident.ref_crop_image" alt="Фрагмент рабочего состояния" />
              <div v-else class="empty-state">Фрагмент недоступен</div>
              <figcaption class="img-caption">Рабочее состояние</figcaption>
            </figure>
            <figure class="img-frame">
              <img v-if="incident.crop_image" :src="incident.crop_image" alt="Фрагмент текущего кадра" />
              <div v-else class="empty-state">Фрагмент недоступен</div>
              <figcaption class="img-caption">Сейчас</figcaption>
            </figure>
          </div>

          <div v-if="incident.analysis_id" style="margin-top: 14px">
            <router-link :to="`/analyses/${incident.analysis_id}`" class="btn ghost small">
              <i class="bi bi-clipboard-data"></i>Открыть полную проверку
            </router-link>
          </div>
        </div>
      </div>

      <div>
        <div class="card">
          <div class="card-title"><i class="bi bi-person-check"></i>Работа с заявкой</div>
          <label class="field">Статус</label>
          <select :value="incident.status" :disabled="busy" @change="setStatus($event.target.value)">
            <option v-for="(title, key) in INCIDENT_STATUSES" :key="key" :value="key">{{ title }}</option>
          </select>

          <label class="field" style="margin-top: 12px">Ответственный оператор</label>
          <select :value="incident.assignee_id || ''" :disabled="busy"
                  @change="update({ assignee_id: Number($event.target.value) || null })">
            <option value="">— не назначен —</option>
            <option v-for="user in users" :key="user.id" :value="user.id">
              {{ user.display_name }} ({{ user.login }})
            </option>
          </select>

          <div class="row" style="margin-top: 14px">
            <button class="btn small" :disabled="busy"
                    @click="setStatus('confirmed')">
              <i class="bi bi-check2-circle"></i>Подтвердить неисправность
            </button>
            <button class="btn secondary small" :disabled="busy"
                    @click="setStatus('rejected')">
              <i class="bi bi-x-circle"></i>Отклонить
            </button>
            <button class="btn secondary small" :disabled="busy"
                    @click="setStatus('closed')">
              <i class="bi bi-archive"></i>Закрыть
            </button>
          </div>
          <div v-if="error" class="badge danger" style="margin-top: 10px">{{ displayText(error) }}</div>

          <label class="field" style="margin-top: 18px">Комментарий</label>
          <textarea v-model="comment" rows="3" placeholder="Записать наблюдение по происшествию"></textarea>
          <button class="btn secondary small" style="margin-top: 8px" :disabled="busy || !comment.trim()"
                  @click="submitComment">
            <i class="bi bi-chat-left-text"></i>Добавить комментарий
          </button>
        </div>

        <div class="card">
          <div class="card-title"><i class="bi bi-clock-history"></i>История</div>
          <ul class="timeline">
            <li v-for="event in incident.events" :key="event.id">
              <div class="t-title">{{ event.text }}</div>
              <div class="t-meta">{{ formatDateTime(event.at) }} · {{ event.actor }}</div>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </div>
  <div v-else class="empty-state"><span class="spinner"></span></div>
</template>

<style scoped>
.incident-crops {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  max-width: 448px;
  margin-top: 12px;
}

.incident-crops figure {
  margin: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.incident-crops img {
  min-height: 0;
  height: clamp(90px, 14vw, 200px);
  object-fit: contain;
  image-rendering: auto;
}
</style>
