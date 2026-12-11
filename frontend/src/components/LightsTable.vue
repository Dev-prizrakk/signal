<script setup>
// Пара «до / после»: эталонный и текущий кадр со ссылками на материалы.
import { formatDateTime, kindTitle, mountTitle } from '../lib/format'
import StatusBadge from './StatusBadge.vue'
import { LIGHT_STATUS } from '../lib/format'

defineProps({ lights: { type: Array, default: () => [] } })
</script>

<template>
  <div class="table-wrap">
    <table class="panel">
      <thead>
        <tr>
          <th>№</th><th>Тип</th><th>Крепление</th><th>Вердикт</th>
          <th>Эталон</th><th>Сейчас</th><th>Уверенность (эталон)</th><th>Уверенность (текущий)</th><th>Описание</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="!lights.length" class="empty">
          <td colspan="9">Светофоры на кадре не обнаружены</td>
        </tr>
        <tr v-for="light in lights" :key="light.number">
          <td>{{ light.number }}</td>
          <td>{{ kindTitle(light.kind) }}</td>
          <td>{{ mountTitle(light.mount) }}</td>
          <td>
            <StatusBadge v-if="LIGHT_STATUS[light.status]"
                         :kind="LIGHT_STATUS[light.status].kind"
                         :title="LIGHT_STATUS[light.status].title" />
            <span v-else>{{ light.status }}</span>
          </td>
          <td>
            <router-link v-if="light.ref_crop_url" :to="light.ref_crop_url" target="_blank">
              <img :src="light.ref_crop_url" style="height: 44px; border-radius: 5px" alt="эталон" />
            </router-link>
            <span v-else class="badge muted">нет</span>
          </td>
          <td>
            <router-link v-if="light.crop_url" :to="light.crop_url" target="_blank">
              <img :src="light.crop_url" style="height: 44px; border-radius: 5px" alt="текущий" />
            </router-link>
            <span v-else class="badge muted">нет</span>
          </td>
          <td>{{ light.ref_confidence != null ? light.ref_confidence.toFixed(2) : '—' }}</td>
          <td>{{ light.cur_confidence != null ? light.cur_confidence.toFixed(2) : '—' }}</td>
          <td style="max-width: 320px; font-size: 12.5px; color: var(--muted)">{{ light.reason }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
