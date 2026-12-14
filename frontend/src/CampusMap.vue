<script setup>
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import AMapLoader from '@amap/amap-jsapi-loader'

const props = defineProps({
  plan: Object, stops: { type: Array, required: true }, active: Number,
  originPreview: Array, picking: Boolean,
  showRoute: Boolean, travelMode: String,
})
const emit = defineEmits(['select', 'pick'])
const host = ref(null)
const state = ref('loading')
const center = [114.365, 30.538]
let map, AMap, timeout, disposed = false
let overlays = []

defineExpose({ isReady: () => state.value === 'ready' })

function marker(point, label, title, index) {
  const badge = document.createElement('div')
  badge.className = 'map-pin' + (index === props.active ? ' active' : '')
  badge.textContent = label
  const item = new AMap.Marker({
    position: point, content: badge, anchor: 'center', title,
    zIndex: index === props.active ? 120 : 100,
  })
  if (index >= 0) item.on('click', () => emit('select', index))
  return item
}

function draw(fit) {
  if (!map || state.value !== 'ready') return
  if (overlays.length) map.remove(overlays)
  overlays = []
  const originPoint = props.plan?.origin_point || props.originPreview
  if (originPoint) {
    overlays.push(marker(originPoint, '起', props.plan?.origin || '出发点', -1))
  }
  props.stops.forEach((stop, index) => {
    if (props.showRoute && stop.leg?.path?.length > 1) {
      overlays.unshift(new AMap.Polyline({
        path: stop.leg.path, strokeColor: props.travelMode === 'bicycling' ? '#285eaa' : '#167251', strokeWeight: 6,
        strokeOpacity: stop.leg.provisional ? .5 : .86,
        lineJoin: 'round', lineCap: 'round', showDir: true,
      }))
    }
    if (stop.point) overlays.push(marker(stop.point, String(index + 1), stop.place, index))
  })
  if (overlays.length) {
    map.add(overlays)
    if (fit) map.setFitView(overlays, false, [65, 65, 65, 65], 17)
  }
}

onMounted(async () => {
  const key = import.meta.env.VITE_AMAP_WEB_JS_KEY
  if (!key) {
    state.value = 'unavailable'
    return
  }
  timeout = setTimeout(() => { state.value = 'unavailable' }, 8000)
  try {
    AMap = await AMapLoader.load({ key, version: '2.0' })
    if (disposed) return
    map = new AMap.Map(host.value, {
      center, zoom: 15, viewMode: '2D', mapStyle: 'amap://styles/fresh',
    })
    map.on('click', ({ lnglat }) => {
      if (props.picking && lnglat) emit('pick', [lnglat.getLng(), lnglat.getLat()])
    })
    map.on('complete', () => {
      clearTimeout(timeout)
      state.value = 'ready'
      draw(true)
    })
    map.on('error', () => { state.value = 'unavailable' })
  } catch {
    clearTimeout(timeout)
    state.value = 'unavailable'
  }
})
watch(() => [props.plan, props.stops, props.showRoute, props.travelMode], () => draw(true))
watch(() => props.originPreview, () => {
  draw(false)
  if (map && state.value === 'ready' && props.originPreview && !props.plan) {
    map.panTo(props.originPreview)
  }
})
watch(() => props.active, () => {
  draw(false)
  const point = props.stops[props.active]?.point
  if (map && state.value === 'ready' && point) map.panTo(point)
})
onBeforeUnmount(() => {
  disposed = true
  clearTimeout(timeout)
  map?.destroy()
})
</script>

<template>
  <div class="map-frame">
    <div ref="host" class="map-canvas" :class="{ 'map-hidden': state !== 'ready', 'map-picking': picking }"></div>
    <div v-if="state !== 'ready'" class="map-placeholder">
      <div class="map-placeholder-content">
        <span class="map-placeholder-icon" aria-hidden="true">⌖</span>
        <strong>{{ state === 'loading' ? '正在加载高德地图' : '高德地图暂时不可用' }}</strong>
        <span>武汉大学 · 文理学部</span>
        <a v-if="state !== 'loading'" href="https://uri.amap.com/search?keyword=武汉大学文理学部&city=武汉" target="_blank" rel="noopener noreferrer">在高德查看校园</a>
      </div>
    </div>
    <div v-else class="map-label"><span></span> 武汉大学 · 文理学部</div>
  </div>
</template>
