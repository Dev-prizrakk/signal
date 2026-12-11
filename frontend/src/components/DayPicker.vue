<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  modelValue: { type: String, required: true },
  maxDay: { type: String, required: true },
  label: { type: String, required: true },
})
const emit = defineEmits(['update:modelValue'])
const details = ref(null)
const trigger = ref(null)
const month = ref(props.modelValue.slice(0, 7))
const weekdays = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
const monthFormat = new Intl.DateTimeFormat('ru-RU', { month: 'long', year: 'numeric' })
const dayFormat = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' })

const monthDate = computed(() => new Date(month.value + '-01T12:00:00'))
const monthLabel = computed(() => monthFormat.format(monthDate.value))
const tiles = computed(() => {
  const d = monthDate.value
  const days = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate()
  const offset = (d.getDay() + 6) % 7
  return Array.from({ length: offset + days }, (_, i) => {
    if (i < offset) return null
    const n = i - offset + 1
    const value = month.value + '-' + String(n).padStart(2, '0')
    return { n, value, label: dayFormat.format(new Date(value + 'T12:00:00')) }
  })
})

function changeMonth(offset) {
  const d = monthDate.value
  const shifted = new Date(d.getFullYear(), d.getMonth() + offset, 1, 12)
  const key = String(shifted.getFullYear()).padStart(4, '0') + '-' + String(shifted.getMonth() + 1).padStart(2, '0')
  if (key >= '1900-01' && key <= props.maxDay.slice(0, 7)) month.value = key
}

function syncMonth() {
  if (details.value.open) month.value = props.modelValue.slice(0, 7)
}

function closeCalendar(focus = false) {
  if (!details.value.open) return
  details.value.open = false
  if (focus) trigger.value.focus()
}

function pick(value) {
  emit('update:modelValue', value)
  closeCalendar(true)
}

function onFocusOut(event) {
  if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) closeCalendar()
}

function onOutsidePointer(event) {
  if (details.value && !details.value.contains(event.target)) closeCalendar()
}

onMounted(() => document.addEventListener('pointerdown', onOutsidePointer))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onOutsidePointer))
</script>

<template>
  <details ref="details" class="calendar" @toggle="syncMonth" @keydown.esc.stop="closeCalendar(true)" @focusout="onFocusOut">
    <summary ref="trigger" class="date-chip" :aria-label="'Дата статистики: ' + label">
      <i class="bi bi-calendar3" aria-hidden="true"></i><span>{{ label }}</span><i class="bi bi-chevron-down" aria-hidden="true"></i>
    </summary>
    <div class="calendar-popover">
      <div class="calendar-head">
        <button type="button" class="calendar-nav" aria-label="Предыдущий месяц" :disabled="month <= '1900-01'" @click="changeMonth(-1)"><i class="bi bi-chevron-left" aria-hidden="true"></i></button>
        <strong aria-live="polite">{{ monthLabel }}</strong>
        <button type="button" class="calendar-nav" aria-label="Следующий месяц" :disabled="month >= maxDay.slice(0, 7)" @click="changeMonth(1)"><i class="bi bi-chevron-right" aria-hidden="true"></i></button>
      </div>
      <div class="calendar-grid">
        <span v-for="name in weekdays" :key="name" class="week-day" aria-hidden="true">{{ name }}</span>
        <template v-for="(tile, i) in tiles" :key="tile?.value || i">
          <button v-if="tile" type="button" class="calendar-day" :aria-label="tile.label"
                  :aria-pressed="tile.value === modelValue" :aria-current="tile.value === maxDay ? 'date' : undefined"
                  :disabled="tile.value > maxDay" @click="pick(tile.value)">{{ tile.n }}</button>
          <span v-else></span>
        </template>
      </div>
    </div>
  </details>
</template>

<style scoped>
.calendar { position:relative; }
.date-chip {
  display:flex; align-items:center; gap:8px; padding:7px 10px; white-space:nowrap;
  border:1px solid var(--border); border-radius:9px; color:var(--primary); background:#fff;
  font-size:12px; cursor:pointer; list-style:none;
}
.date-chip::-webkit-details-marker { display:none; }
.date-chip:hover,.calendar[open] .date-chip { background:#edf4ff; border-color:#a6c3e9; }
.calendar-popover {
  position:absolute; inset-inline-end:0; top:calc(100% + 8px); z-index:12; width:min(278px, calc(100vw - 42px));
  border:1px solid var(--border); border-radius:15px; padding:10px;
  background:#fff; box-shadow:0 12px 30px #18376a29;
}
.calendar-head { display:flex; align-items:center; justify-content:space-between; gap:5px; margin-bottom:5px; }
.calendar-head strong { text-transform:capitalize; }
.calendar-grid { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:2px; text-align:center; }
.week-day { color:var(--muted); font-size:11px; line-height:25px; }
.calendar-day,.calendar-nav {
  border:0; border-radius:7px; color:var(--text); background:transparent;
  font-family:inherit; font-size:13px; font-weight:500;
  height:31px; min-width:31px; cursor:pointer;
}
.calendar-day:hover:not(:disabled),.calendar-nav:hover:not(:disabled) { background:var(--primary-soft); color:var(--primary); }
.calendar-day[aria-current=date] { box-shadow:inset 0 0 0 1px #b5c8ee; }
.calendar-day[aria-pressed=true] { background:var(--primary); color:#fff; font-weight:700; }
.calendar-day[aria-pressed=true]:hover:not(:disabled) { background:#0f3dae; color:#fff; }
.calendar-day:disabled,.calendar-nav:disabled { opacity:.32; cursor:default; }
@media (max-width:455px) { .calendar-popover { inset-inline:0 auto; } }
</style>
