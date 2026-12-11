<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../lib/api'

// Прогресс фонового CV-задания: опрос /api/jobs/{id} до завершения.
const props = defineProps({
  jobId: { type: String, required: true },
  title: { type: String, default: 'Обработка' },
})
const emit = defineEmits(['done', 'error'])

const job = ref(null)
const error = ref(null)

onMounted(async () => {
  try {
    const timer = setInterval(async () => {
      const state = await api.get(`/api/jobs/${props.jobId}`)
      job.value = state
      if (state.state === 'done' || state.state === 'error') {
        clearInterval(timer)
        if (state.state === 'error') {
          error.value = state.error || 'Ошибка обработки'
          emit('error', state)
        } else {
          emit('done', state)
        }
      }
    }, 1500)
  } catch (e) {
    error.value = e.message
    emit('error', e)
  }
})
</script>

<template>
  <div class="card">
    <div class="row" style="gap: 10px">
      <span class="spinner"></span>
      <div>
        <div style="font-weight: 600">{{ title }}</div>
        <div style="font-size: 12.5px; color: var(--muted)">
          Обработка выполняется на сервере и может занять от нескольких секунд
          до нескольких минут в зависимости от объёма данных.
        </div>
      </div>
    </div>
    <div v-if="error" class="badge danger" style="margin-top: 10px">
      <i class="bi bi-exclamation-triangle"></i>{{ error }}
    </div>
  </div>
</template>
