<script setup>
// Небольшой значок статуса: kind = success | warning | danger | info | muted
defineProps({ kind: { type: String, default: 'muted' }, title: { type: String, required: true } })
</script>

<template>
  <span class="badge" :class="kind">{{ title }}</span>
</template>
