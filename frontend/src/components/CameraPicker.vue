<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  modelValue: { type: String, required: true },
  items: { type: Array, required: true },
  disabled: Boolean,
})
const emit = defineEmits(['update:modelValue'])

const root = ref(null)
const trigger = ref(null)
const list = ref(null)
const open = ref(false)
const active = ref(0)
const selectedIndex = computed(() => props.items.findIndex(item => item.id === props.modelValue))

function setActive(index) {
  active.value = Math.max(0, Math.min(props.items.length - 1, index))
  nextTick(() => {
    const option = list.value?.children[active.value]
    if (!option) return
    const box = list.value.getBoundingClientRect()
    const item = option.getBoundingClientRect()
    if (item.top < box.top) list.value.scrollTop -= box.top - item.top
    if (item.bottom > box.bottom) list.value.scrollTop += item.bottom - box.bottom
  })
}

async function show() {
  if (props.disabled || !props.items.length) return
  open.value = true
  setActive(Math.max(0, selectedIndex.value))
  await nextTick()
  list.value?.focus({ preventScroll: true })
}

function close(returnFocus = false) {
  open.value = false
  if (returnFocus) trigger.value?.focus()
}

function choose(item) {
  emit('update:modelValue', item.id)
  close(true)
}

function move(event) {
  const offset = { ArrowDown: 1, ArrowUp: -1 }
  if (event.key in offset) {
    event.preventDefault()
    setActive(active.value + offset[event.key])
  } else if (event.key === 'Home' || event.key === 'End') {
    event.preventDefault()
    setActive(event.key === 'Home' ? 0 : props.items.length - 1)
  } else if (event.key === ' ' || event.key === 'Enter') {
    event.preventDefault()
    choose(props.items[active.value])
  } else if (event.key === 'Escape') {
    event.stopPropagation()
    event.preventDefault()
    close(true)
  } else if (event.key === 'Tab' && event.shiftKey) {
    event.preventDefault()
    close(true)
  }
}

function outside(event) {
  if (open.value && !root.value?.contains(event.target)) close()
}

function focusLeft(event) {
  if (open.value && !root.value?.contains(event.relatedTarget)) close()
}

watch(() => props.disabled, value => { if (value) close() })
onMounted(() => document.addEventListener('pointerdown', outside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))
</script>

<template>
  <div ref="root" class="camera-picker" @focusout="focusLeft">
    <span id="camera-picker-label" class="field">Камера</span>
    <button ref="trigger" class="camera-picker-trigger" type="button" :disabled="disabled"
            aria-labelledby="camera-picker-label camera-picker-value"
            aria-haspopup="listbox" :aria-expanded="open" :aria-controls="open ? 'camera-picker-list' : undefined"
            @keydown.down.prevent="show" @keydown.up.prevent="show" @click="open ? close(true) : show()">
      <i class="bi bi-camera" aria-hidden="true"></i>
      <span id="camera-picker-value">{{ items[selectedIndex]?.label || 'Выберите камеру' }}</span>
      <i class="bi bi-chevron-down camera-picker-chevron" aria-hidden="true"></i>
    </button>
    <ul v-if="open" id="camera-picker-list" ref="list" class="camera-picker-list"
        role="listbox" tabindex="-1" aria-labelledby="camera-picker-label"
        :aria-activedescendant="`camera-picker-option-${active}`" @keydown="move">
      <li v-for="(item, index) in items" :id="`camera-picker-option-${index}`" :key="item.id"
          role="option" :aria-selected="item.id === modelValue"
          :class="{ 'is-active': index === active }"
          @pointerdown.prevent @click="choose(item)">
        <span>{{ item.label }}</span>
        <i v-if="item.id === modelValue" class="bi bi-check2" aria-hidden="true"></i>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.camera-picker { position: relative; width: min(100%, 300px); }
.camera-picker-trigger {
  width: 100%; min-height: 46px; padding: 9px 13px;
  display: flex; align-items: center; gap: 10px;
  background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
  border-radius: 12px; cursor: pointer; font: inherit; font-weight: 650;
}
.camera-picker-trigger:disabled { cursor: default; opacity: .65; }
.camera-picker-trigger:not(:disabled):hover,
.camera-picker-trigger[aria-expanded="true"] { border-color: #9ab9eb; background: var(--primary-soft); }
.camera-picker-trigger i { color: var(--primary); }
.camera-picker-chevron { margin-left: auto; font-size: 13px; transition: transform .16s ease; }
.camera-picker-trigger[aria-expanded="true"] .camera-picker-chevron { transform: rotate(180deg); }
.camera-picker-list {
  position: absolute; z-index: 15; inset: calc(100% + 6px) 0 auto; margin: 0;
  padding: 6px; max-height: min(278px, 45vh); overflow: auto; overscroll-behavior: contain;
  list-style: none; background: var(--surface); border: 1px solid var(--border);
  border-radius: 13px; box-shadow: 0 12px 30px #19396b29; outline: none;
}
.camera-picker-list li {
  cursor: pointer; min-height: 37px; border-radius: 8px; padding: 7px 10px;
  color: var(--text); display: flex; justify-content: space-between; align-items: center;
}
.camera-picker-list li.is-active, .camera-picker-list li:hover { background: var(--surface-2); }
.camera-picker-list li[aria-selected="true"] { background: var(--primary-soft); color: var(--primary); font-weight: 700; }
.camera-picker-list:focus-visible li.is-active { outline: 2px solid #82a7ea; outline-offset: -2px; }
@media (prefers-reduced-motion: reduce) { .camera-picker-chevron { transition: none; } }
</style>
