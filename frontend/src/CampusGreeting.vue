<script setup>
import { onMounted, onUnmounted, ref } from 'vue'

function greetingNow() {
  const hour = new Date().getHours()
  if (hour < 5 || hour >= 18) return '晚上好'
  return hour < 12 ? '早安' : '下午好'
}

const greeting = ref(greetingNow())
let timer
function refresh() {
  clearTimeout(timer)
  greeting.value = greetingNow()
  const nextHour = new Date()
  nextHour.setMinutes(60, 0, 0)
  timer = setTimeout(refresh, Math.max(1, nextHour.getTime() - Date.now()))
}

onMounted(() => {
  refresh()
  document.addEventListener('visibilitychange', refresh)
})
onUnmounted(() => {
  clearTimeout(timer)
  document.removeEventListener('visibilitychange', refresh)
})
</script>

<template>
  <h1>{{ greeting }}，珞珈人。<svg viewBox="0 0 32 32" fill="none" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <g v-if="greeting === '早安'" stroke="#dc803d">
      <path d="M8 21a8 8 0 0 1 16 0" fill="#ffd592"/>
      <path d="M3 21h26M8 26h16M16 5v4M5 10l3 3M27 10l-3 3M2 16l2 1M30 16l-2 1"/>
    </g>
    <g v-else-if="greeting === '下午好'" stroke="#da9418">
      <circle cx="16" cy="16" r="7" fill="#ffcf60"/>
      <path d="M16 2v3M16 27v3M2 16h3M27 16h3M6 6l2.2 2.2M23.8 23.8L26 26M6 26l2.2-2.2M23.8 8.2L26 6"/>
    </g>
    <g v-else stroke="#6376a5">
      <path d="M13 4a12 12 0 1 0 15 15A11 11 0 0 1 13 4Z" fill="#cdd9f5"/>
      <path d="M23 4v8M19 8h8"/>
    </g>
  </svg></h1>
</template>

<style scoped>
svg { width: .88em; height: .88em; vertical-align: -.04em; margin-left: -.25em; }
</style>
