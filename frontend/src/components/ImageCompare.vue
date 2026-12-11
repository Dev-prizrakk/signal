<script setup>
// Шторка «до / после»: эталонный и текущий кадр под общим ползунком.
// Слева от ползунка виден первый кадр, справа — второй.
import { ref } from 'vue'

const props = defineProps({
  before: { type: String, required: true },
  after: { type: String, required: true },
  beforeLabel: { type: String, default: 'До' },
  afterLabel: { type: String, default: 'После' },
})

const box = ref(null)
const pos = ref(50)
const dragging = ref(false)

const clamp = (value) => Math.min(100, Math.max(0, value))

const pointTo = (clientX) => {
  const rect = box.value.getBoundingClientRect()
  pos.value = clamp(((clientX - rect.left) / rect.width) * 100)
}

const onDown = (event) => {
  dragging.value = true
  pointTo(event.clientX)
  try { box.value.setPointerCapture(event.pointerId) } catch { /* захват недоступен — тянем без него */ }
}
const onMove = (event) => {
  if (dragging.value) pointTo(event.clientX)
}
const onUp = (event) => {
  dragging.value = false
  try {
    if (box.value.hasPointerCapture(event.pointerId)) {
      box.value.releasePointerCapture(event.pointerId)
    }
  } catch { /* ничего не делаем */ }
}
const onKey = (event) => {
  const step = event.shiftKey ? 10 : 2
  if (event.key === 'ArrowLeft') pos.value = clamp(pos.value - step)
  else if (event.key === 'ArrowRight') pos.value = clamp(pos.value + step)
  else return
  event.preventDefault()
}
</script>

<template>
  <div ref="box" class="img-compare" :class="{ dragging }" tabindex="0"
       role="slider" :aria-valuenow="Math.round(pos)" aria-valuemin="0" aria-valuemax="100"
       :aria-label="`Сравнение кадров: ${beforeLabel} / ${afterLabel}`"
       @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp"
       @pointercancel="onUp" @keydown="onKey">
    <img class="ic-after" :src="after" :alt="afterLabel" draggable="false" />
    <img class="ic-before" :src="before" :alt="beforeLabel" draggable="false"
         :style="{ clipPath: `inset(0 ${100 - pos}% 0 0)` }" />
    <span class="ic-badge ic-left">{{ beforeLabel }}</span>
    <span class="ic-badge ic-right">{{ afterLabel }}</span>
    <div class="ic-divider" :style="{ left: pos + '%' }">
      <span class="ic-handle"><i class="bi bi-arrow-left-right"></i></span>
    </div>
  </div>
</template>
