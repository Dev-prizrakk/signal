<script setup>
import { displayText } from '../lib/displayText'
import { LIGHT_STATUS } from '../lib/format'
import StatusBadge from './StatusBadge.vue'

defineProps({ lights: { type: Array, default: () => [] } })
</script>

<template>
  <p v-if="!lights.length" class="analysis-intro">Светофоры не обнаружены. Проверьте кадры вручную.</p>
  <div v-else class="table-wrap">
    <table class="panel">
      <thead>
        <tr><th scope="col">№</th><th scope="col">Состояние</th><th scope="col">Описание</th></tr>
      </thead>
      <tbody>
        <tr v-for="light in lights" :key="light.number">
          <td>{{ light.number }}</td>
          <td>
            <StatusBadge v-if="LIGHT_STATUS[light.status]"
                         :kind="LIGHT_STATUS[light.status].kind"
                         :title="LIGHT_STATUS[light.status].title" />
            <span v-else>{{ light.status }}</span>
          </td>
          <td>{{ displayText(light.reason) || '—' }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
