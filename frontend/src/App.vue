<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import CampusMap from './CampusMap.vue'
import CampusWelcome from './CampusWelcome.vue'
import CampusGreeting from './CampusGreeting.vue'
import { calendarFile } from './calendar'
import { locateWithAmap } from './geolocation'

const examples = [
  { label: '报销、快递和作业纸', text: '明天下午 2 点出发，先去报销，然后去梅园取快递，再去买武汉大学作业纸。' },
  { label: '补办学生证', text: '明天下午 2 点出发，去补办本科生学生证。' },
  { label: '科研经费上账', text: '明天下午 2 点出发，去办理科研经费上账。' },
]
const text = ref('')
const origin = ref('万林艺术博物馆')
const mapView = ref(null)
const mapPanel = ref(null)
const agenda = ref(null)
const located = ref(null)
const locating = ref(false)
const picking = ref(false)
const destinationPicking = ref(null)
const locationError = ref('')
const day = ref('')
const departure = ref('')
const options = ref({ starts: ['万林艺术博物馆'] })
const plan = ref(null)
const alternate = ref(false)
const travelMode = ref(null)
const active = ref(0)
const reminder = ref(15)
const calendarExport = ref(null)
const calendarImportHint = '请将下载的 .ics 文件导入日历，提醒才会生效。'
const loading = ref(false)
const error = ref('')
const candidateLists = ref({})
const candidateDrafts = ref({})
const followUpStop = ref(null)
const followUpError = ref('')
let planRequest = null
let appliedChoices = {}
let appliedDestinations = {}

const walkingStops = computed(() => (alternate.value ? plan.value?.alternative : plan.value?.stops) ?? [])
const cyclingStops = computed(() => alternate.value ? plan.value?.alternative_cycling : plan.value?.cycling)
const stops = computed(() => travelMode.value === 'bicycling' && cyclingStops.value ? cyclingStops.value : walkingStops.value)
const pickingOnMap = computed(() => picking.value || destinationPicking.value !== null)
const usable = computed(() => stops.value.filter(stop => stop.arrival && new Date(stop.arrival) > new Date()))
const walkingEstimate = computed(() => walkingStops.value.some(stop => stop.leg?.estimated))
const travelMinutes = visits => visits.reduce((total, stop) => total + (stop.leg?.minutes ?? 0), 0)
const routeProblems = computed(() => (plan.value?.problems ?? []).filter(problem =>
  (!alternate.value || !problem.includes('当前顺序')) &&
  (travelMode.value !== 'bicycling' || !/部分步行时间|当前顺序/.test(problem))
))
const clock = value => value ? value.slice(11, 16) : ''
const formatDate = value => value.slice(0, 10).replace(/^(\d{4})-(\d{2})-(\d{2})$/, '$1 年 $2 月 $3 日')

onMounted(async () => {
  try {
    const reply = await fetch('/api/options')
    if (reply.ok) options.value = await reply.json()
    else throw new Error()
  } catch {
    error.value = '暂时连不上规划服务，可稍后重试。'
  }
})

function useExample(example) {
  text.value = example.text
  day.value = ''
  departure.value = ''
}

async function locateOrigin() {
  picking.value = false
  locating.value = true
  locationError.value = ''
  try {
    const location = await locateWithAmap()
    setOrigin(location, '当前位置')
  } catch (failure) {
    locationError.value = failure.message
  } finally {
    locating.value = false
  }
}

function startPicking() {
  if (!mapView.value?.isReady()) {
    locationError.value = '地图暂不可用，请手动输入附近的校园地标。'
    return
  }
  picking.value = true
  locationError.value = ''
  mapPanel.value?.scrollIntoView({ block: 'nearest' })
}

function setOrigin(location, label) {
  located.value = location
  origin.value = label
  picking.value = false
  plan.value = null
  destinationPicking.value = null
  calendarExport.value = null
}

function editOrigin() {
  located.value = null
  picking.value = false
  locationError.value = ''
}

function revealStop(index) {
  const stop = stops.value[index]
  const row = document.getElementById(`stop-${stop?.stop_index}`)
  if (!row || !agenda.value) return
  if (window.matchMedia('(min-width: 1100px)').matches) {
    const panel = agenda.value
    const headerHeight = panel.querySelector('.section-head').offsetHeight
    panel.scrollTop += row.getBoundingClientRect().top - panel.getBoundingClientRect().top - headerHeight - 1
  } else {
    row.scrollIntoView({ block: 'center' })
  }
}

function selectMapStop(index) {
  active.value = index
  if (window.matchMedia('(min-width: 1100px)').matches) revealStop(index)
}

async function submit() {
  if (loading.value || locating.value || pickingOnMap.value) return
  if (!text.value.trim() || !origin.value.trim()) {
    error.value = '请填写办事需求和出发地点。'
    return
  }
  error.value = ''
  followUpStop.value = null
  followUpError.value = ''
  loading.value = true
  calendarExport.value = null
  try {
    const request = {
      text: text.value.trim(), origin: origin.value.trim(), origin_point: located.value?.point ?? null,
      day: day.value || null, departure: departure.value || null,
    }
    const result = await requestPlan(request)
    planRequest = {
      ...request, origin_point: result.origin_point ?? request.origin_point,
      day: result.departure.slice(0, 10), departure: clock(result.departure),
    }
    appliedChoices = {}
    appliedDestinations = {}
    candidateLists.value = {}
    candidateDrafts.value = {}
    updatePlan(result)
    alternate.value = false
    active.value = 0
    const pending = result.stops.findIndex(stop => stop.teacher_candidates?.length || stop.place_candidates?.length)
    if (pending >= 0) {
      active.value = pending
      await nextTick()
      revealStop(pending)
    } else if (agenda.value) {
      agenda.value.scrollTop = 0
    }
  } catch (failure) {
    error.value = failure instanceof TypeError ? '无法连接规划服务，请稍后重试。' : failure.message
  } finally {
    loading.value = false
  }
}

async function requestPlan(body) {
  const reply = await fetch('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!reply.ok) {
    const failure = await reply.json().catch(() => ({}))
    throw new Error(typeof failure.detail === 'string' ? failure.detail : '规划暂未完成，请稍后重试。')
  }
  return reply.json()
}

function updatePlan(result) {
  plan.value = result
  travelMode.value = null
  for (const stop of result.stops) {
    if (stop.teacher_candidates?.length) candidateLists.value[stop.stop_index] = stop.teacher_candidates
  }
}

function chosenCandidate(index) {
  return candidateLists.value[index]?.find(candidate => candidate.candidate_id === candidateDrafts.value[index])
}

async function continuePlan(index, candidate, point = null) {
  if (!candidate) return
  const { name, candidate_id } = candidate
  const next = { ...appliedChoices, [index]: { stop_index: index, name, candidate_id, point } }
  const destinations = { ...appliedDestinations }
  delete destinations[index]
  await refreshStop(index, next, destinations)
}

function confirmDestination(index, place, point = null) {
  const destinations = { ...appliedDestinations, [index]: { stop_index: index, place, point } }
  return refreshStop(index, appliedChoices, destinations)
}

async function refreshStop(index, choices = appliedChoices, destinations = appliedDestinations) {
  if (!planRequest || loading.value) return
  followUpStop.value = index
  followUpError.value = ''
  loading.value = true
  try {
    const result = await requestPlan({
      ...planRequest, plan_token: plan.value?.plan_token ?? null,
      teacher_choices: Object.values(choices), destination_choices: Object.values(destinations), retry_stop: index,
    })
    appliedChoices = choices
    appliedDestinations = destinations
    updatePlan(result)
    if (!result.alternative) alternate.value = false
    active.value = Math.max(0, stops.value.findIndex(stop => stop.stop_index === index))
    calendarExport.value = null
    if (stops.value[active.value]?.point) {
      await nextTick()
      if (window.matchMedia('(min-width: 1100px)').matches) revealStop(active.value)
      else mapPanel.value?.scrollIntoView({ block: 'start' })
    }
  } catch (failure) {
    followUpError.value = failure instanceof TypeError ? '无法连接规划服务，请稍后重试。' : failure.message
  } finally {
    loading.value = false
  }
}

function startDestinationPicking(stop) {
  followUpStop.value = stop.stop_index
  followUpError.value = ''
  if (!mapView.value?.isReady()) {
    followUpError.value = '地图暂不可用，稍后可以重试选点。'
    return
  }
  destinationPicking.value = stop.stop_index
  mapPanel.value?.scrollIntoView({ block: 'nearest' })
}

function handleMapPick(point) {
  const index = destinationPicking.value
  if (index === null) {
    setOrigin({ point }, '地图选点')
    return
  }
  destinationPicking.value = null
  const stop = plan.value?.stops.find(item => item.stop_index === index)
  if (stop?.id === 'destination') {
    confirmDestination(index, stop.selected_place ?? 'manual', point)
  } else {
    continuePlan(index, appliedChoices[index], point)
  }
}

function cancelPicking() {
  picking.value = false
  destinationPicking.value = null
}

function switchOrder(useAlternative) {
  alternate.value = useAlternative
  if (travelMode.value === 'bicycling' && !cyclingStops.value) travelMode.value = null
  active.value = 0
  calendarExport.value = null
}

function selectTravelMode(mode) {
  travelMode.value = mode
  calendarExport.value = null
}

function saveCalendar(entries, stopIndex = null) {
  const future = entries.filter(stop => stop.arrival && new Date(stop.arrival) > new Date())
  if (!future.length) return
  const blob = new Blob([calendarFile(future, reminder.value)], { type: 'text/calendar;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = '珞珈办事.ics'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  calendarExport.value = { stopIndex }
}
</script>

<template>
  <CampusWelcome />
  <div class="planner-page">
    <main class="shell">
      <section class="intro">
        <div>
          <CampusGreeting />
          <p>告诉我今天的计划，剩下的交给我。</p>
        </div>
      </section>
      <div class="dashboard">
        <section class="panel request">
          <h2>告诉我你要办什么</h2>
          <form class="form" @submit.prevent="submit">
            <div class="field">
              <label for="request">办事需求</label>
              <textarea id="request" v-model="text" rows="4" maxlength="500" required
                placeholder="例如，明天下午先去报销，然后去梅园取快递。"></textarea>
            </div>
            <div class="examples" aria-label="填入示例">
              <button v-for="example in examples" :key="example.label" class="chip" type="button" @click="useExample(example)">{{ example.label }}</button>
            </div>
            <div class="field">
              <label for="origin">出发地点</label>
              <div class="origin-field">
                <input id="origin" v-model="origin" list="starts" maxlength="80" required :readonly="locating"
                  placeholder="输入校园地标" @input="editOrigin">
                <button class="secondary locate" type="button" :disabled="locating || loading || destinationPicking !== null" @click="locateOrigin">{{ locating ? '定位中…' : '定位我' }}</button>
              </div>
              <button class="text-button" type="button" :disabled="locating || loading || destinationPicking !== null" :aria-pressed="picking" @click="startPicking">地图选点</button>
              <p v-if="locationError" class="hint location-hint" role="status">{{ locationError }}</p>
              <p v-if="located" class="hint location-hint" role="status">
                <template v-if="located.accuracy != null">定位精度约 {{ located.accuracy }} 米。</template>
                <template v-else>已选中地图上的出发点。</template>
                编辑地点可切回手动输入。
              </p>
              <datalist id="starts"><option v-for="item in options.starts" :key="item" :value="item"></option></datalist>
            </div>
            <div class="time-fields">
              <div class="field"><label for="day">出发日期</label><input id="day" v-model="day" type="date"></div>
              <div class="field"><label for="time">出发时间</label><input id="time" v-model="departure" type="time"></div>
            </div>
            <p class="hint">日期和时间可留空，由助手从需求中提取。取件码请留在你的手机上。</p>
            <button class="primary" type="submit" :disabled="loading || locating || pickingOnMap">{{ loading && followUpStop === null ? '正在查询并安排路线…' : '生成办事计划' }}</button>
            <p v-if="error" class="notice danger" role="alert">{{ error }}</p>
          </form>
        </section>
        <div class="route-column">
          <section class="panel weather">
            <div class="weather-summary">
              <h2>出门天气</h2>
              <template v-if="plan?.weather">
                <div class="weather-main"><strong>{{ plan.weather.low }}–{{ plan.weather.high }}°</strong><span>{{ plan.weather.condition }}<template v-if="plan.weather.night && plan.weather.night !== plan.weather.condition"> · 夜间{{ plan.weather.night }}</template></span></div>
                <ul><li v-for="tip in plan.weather.advice" :key="tip">{{ tip }}</li></ul>
                <span class="muted">{{ formatDate(plan.departure) }} · 高德预报</span>
              </template>
              <p v-else class="muted">{{ plan ? '该日期的天气预报暂不可用。' : '生成计划后，查看出发当天的天气与出门建议。' }}</p>
            </div>
            <section class="reminders" aria-labelledby="reminder-title">
              <h3 id="reminder-title">日历提醒</h3>
              <div class="calendar-controls">
                <select v-model.number="reminder" aria-label="提前提醒分钟数">
                  <option :value="10">提前 10 分钟</option>
                  <option :value="15">提前 15 分钟</option>
                  <option :value="30">提前 30 分钟</option>
                </select>
                <button class="secondary" type="button" :disabled="!usable.length" @click="saveCalendar(stops)">导出日历提醒</button>
              </div>
              <p v-if="calendarExport?.stopIndex === null" class="notice calendar-message" role="status">{{ calendarImportHint }}</p>
              <p v-else-if="!usable.length" class="hint">{{ plan ? '暂无可设置提醒的未来事项。' : '生成计划后即可导出提醒。' }}</p>
            </section>
          </section>
          <section ref="mapPanel" class="panel map-section">
            <div class="section-head">
              <div><h2>校园路线</h2><p>{{ plan ? `${formatDate(plan.departure)} · ${clock(plan.departure)} 出发` : '地图将显示出发点、办事站点与路线。' }}</p></div>
              <div v-if="plan?.travel_ready" class="travel-modes" role="group" aria-label="出行方式">
                <button type="button" class="chip" :aria-pressed="travelMode === 'walking'" :disabled="loading || pickingOnMap"
                  @click="selectTravelMode('walking')">步行 <strong>{{ travelMinutes(walkingStops) }} 分钟</strong><small v-if="walkingEstimate">含估算</small></button>
                <button type="button" class="chip" :aria-pressed="travelMode === 'bicycling'" :disabled="!cyclingStops || loading || pickingOnMap"
                  @click="selectTravelMode('bicycling')">骑行 <strong>{{ cyclingStops ? `${travelMinutes(cyclingStops)} 分钟` : '暂无完整路线' }}</strong></button>
              </div>
            </div>
            <p v-if="plan?.travel_ready && !travelMode" class="hint travel-hint">地点已确认。选择出行方式后查看路线，预计用时只计路上时间。</p>
            <p v-else-if="plan && !plan.travel_ready" class="hint travel-hint">确认出发点和所有办事地点后，可比较步行与骑行。</p>
            <div v-if="pickingOnMap" class="map-notices pick-notice">
              <p class="notice" role="status">{{ picking ? '在地图上点击你所在的位置。' : '在地图上点击你已确认的办事地点。' }}</p>
              <button type="button" class="secondary" @click="cancelPicking">取消选点</button>
            </div>
            <CampusMap ref="mapView" :plan="plan" :stops="stops" :active="active" :picking="pickingOnMap"
              :show-route="!plan?.travel_ready || Boolean(travelMode)" :travel-mode="travelMode"
              :origin-preview="located?.point" @select="selectMapStop" @pick="handleMapPick" />
            <div v-if="plan && (routeProblems.length || plan.alternative)" class="map-notices">
              <p v-for="problem in routeProblems" :key="problem" class="notice">{{ problem }}</p>
              <div v-if="plan.alternative" class="route-options" aria-label="路线顺序">
                <button class="chip" :aria-pressed="!alternate" @click="switchOrder(false)">原顺序</button>
                <button class="chip" :aria-pressed="alternate" @click="switchOrder(true)">先办有时限的事项</button>
              </div>
            </div>
          </section>
        </div>
        <section ref="agenda" class="panel agenda" aria-label="办事清单" :aria-busy="loading">
          <div class="section-head">
            <div><h2>办事清单</h2><p>{{ stops.length ? `${stops.length} 个事项 · 从 ${plan.origin} 出发` : '地点、受理窗口和要带的材料会显示在这里。' }}</p></div>
          </div>
          <div v-if="!stops.length" class="empty">
            <span class="empty-symbol" aria-hidden="true">▤</span>
            <div><strong>{{ plan ? '没有可安排的事项' : '还没有办事计划' }}</strong><p>{{ plan ? '可以修改需求后再生成。' : '填写办事需求，或选一个示例试试。' }}</p></div>
          </div>
          <div v-for="(stop, index) in stops" :key="stop.stop_index" :id="`stop-${stop.stop_index}`" class="stop" :class="{ selected: active === index }">
            <button class="stop-number" :aria-label="`在地图定位第 ${index + 1} 站`" @click="active = index">{{ index + 1 }}</button>
            <div class="stop-body">
              <div class="stop-head">
                <div><h3>{{ stop.title }}</h3><p>{{ stop.place }} · {{ stop.address_type && stop.address === stop.person_address ? stop.address_type + ' ' : '' }}{{ stop.address }}</p></div>
                <div class="arrival"><strong>{{ stop.arrival ? clock(stop.arrival) : '待定' }}</strong><small v-if="stop.arrival">预计办理</small></div>
              </div>
              <div class="stop-meta">
                <span v-if="stop.leg">{{ travelMode === 'bicycling' ? '骑行' : stop.leg.provisional ? '临时步行' : '步行' }} {{ stop.leg.minutes }} 分钟{{ stop.leg.estimated ? '（估算）' : '' }}<template v-if="stop.leg.meters != null"> · {{ stop.leg.meters }} 米</template></span>
                <span v-if="stop.wait">等待 {{ stop.wait }} 分钟</span>
                <span v-if="stop.deadline">{{ stop.deadline }} 前办完</span>
                <span v-if="stop.status" class="needs">{{ stop.status }}</span>
              </div>
              <p v-if="stop.warning" class="notice">{{ stop.warning }}</p>
              <div v-if="stop.place_candidates?.length" class="teacher-choice">
                <strong>你指的是哪个地点</strong>
                <div class="teacher-actions">
                  <button v-for="place in stop.place_candidates" :key="place.id" type="button" class="secondary place-candidate"
                    :disabled="loading || locating || pickingOnMap"
                    @click="confirmDestination(stop.stop_index, place.id)">
                    {{ place.name }}{{ place.point ? '' : place.source ? '（校方资料，需选点）' : '（需地图选点）' }}
                    <small v-if="place.address">{{ place.address }}</small>
                  </button>
                </div>
              </div>
              <form v-if="candidateLists[stop.stop_index]?.length" class="teacher-choice"
                @submit.prevent="continuePlan(stop.stop_index, chosenCandidate(stop.stop_index))">
                <label :for="`teacher-${stop.stop_index}`">{{ stop.selected_teacher ? '更换老师' : '选择你要找的老师' }}（{{ candidateLists[stop.stop_index].length }} 位）</label>
                <div class="teacher-actions">
                  <select :id="`teacher-${stop.stop_index}`" v-model="candidateDrafts[stop.stop_index]" :disabled="loading || locating || pickingOnMap">
                    <option :value="undefined" disabled>选一位老师</option>
                    <option v-for="(candidate, i) in candidateLists[stop.stop_index]" :key="candidate.candidate_id" :value="candidate.candidate_id">
                      {{ candidate.name }}{{ candidate.role ? ` · ${candidate.role}` : '' }}
                      <template v-if="candidateLists[stop.stop_index].some(other => other.name === candidate.name && other !== candidate)"> · {{ candidate.research || '主页 ' + (i + 1) }}</template>
                    </option>
                  </select>
                  <button class="secondary" type="submit"
                    :disabled="!candidateDrafts[stop.stop_index] || loading || locating || pickingOnMap || candidateDrafts[stop.stop_index] === stop.selected_candidate_id">
                    确认并规划
                  </button>
                </div>
                <p v-if="chosenCandidate(stop.stop_index)" class="hint">
                  <span v-if="chosenCandidate(stop.stop_index).research">{{ chosenCandidate(stop.stop_index).research }} · </span>
                  <a :href="chosenCandidate(stop.stop_index).source" target="_blank" rel="noopener noreferrer">查看官网资料</a>
                </p>
              </form>
              <p v-if="loading && followUpStop === stop.stop_index" class="note" role="status">正在查询办公信息并更新路线…</p>
              <p v-if="followUpError && followUpStop === stop.stop_index" class="notice danger" role="alert">{{ followUpError }}</p>
              <div v-if="stop.destination_confirmation" class="teacher-choice">
                <strong>{{ stop.destination_confirmation.official ? '两个地点不同，请确认要去哪' : '公开地点待核实，请确认要去哪' }}</strong>
                <p>你指定的是 {{ stop.destination_confirmation.requested }}</p>
                <p v-if="stop.destination_confirmation.official">公开资料写的是 {{ stop.destination_confirmation.official }}</p>
                <div class="teacher-actions">
                  <button v-if="stop.destination_confirmation.can_use_official" type="button" class="secondary"
                    :disabled="loading || locating || pickingOnMap" @click="confirmDestination(stop.stop_index, 'official')">去公开资料地点</button>
                  <button v-if="stop.destination_confirmation.can_use_requested" type="button" class="secondary"
                    :disabled="loading || locating || pickingOnMap" @click="confirmDestination(stop.stop_index, 'requested')">去我指定的地点</button>
                  <button v-for="place in stop.destination_confirmation.requested_candidates" :key="place.id"
                    type="button" class="secondary" :disabled="loading || locating || pickingOnMap"
                    @click="confirmDestination(stop.stop_index, place.id)">{{ place.name }}</button>
                </div>
              </div>
              <div v-if="stop.id !== 'destination' && !stop.teacher_candidates?.length" class="details">
                <div><h4>准备材料</h4><ul><li v-for="material in stop.materials" :key="material">{{ material }}</li></ul></div>
                <div>
                  <h4>办公联系</h4>
                  <p>{{ stop.contact || '暂无已核验的联系方式' }}</p>
                  <a v-if="stop.phone" :href="`tel:${stop.phone}`">{{ stop.phone }}</a>
                  <p v-if="stop.person_address && stop.person_address !== stop.address && !stop.destination_confirmation">
                    公开办公地点 {{ stop.person_address }}
                  </p>
                </div>
              </div>
              <p v-if="stop.hours" class="note">{{ stop.hours }}</p>
              <p v-if="stop.note" class="note">{{ stop.note }}</p>
              <button v-if="(stop.id === 'destination' && !stop.point) || (stop.id === 'department_lookup' && (stop.destination_confirmation || stop.status === '办事信息待核实' || stop.status === '办公地点待核实' || (stop.selected_teacher && (!stop.point || !stop.leg || stop.leg.estimated))))"
                type="button" class="text-button" :disabled="loading || locating || pickingOnMap"
                @click="refreshStop(stop.stop_index)">重查此站</button>
              <button v-if="(stop.selected_teacher || (stop.id === 'destination' && !stop.place_candidates?.length)) && !stop.point" type="button" class="text-button"
                :disabled="loading || locating || pickingOnMap" @click="startDestinationPicking(stop)">我知道地点，在地图上选点</button>
              <div class="stop-footer">
                <div class="sources"><a v-for="[label, url] in stop.sources" :key="url" :href="url" target="_blank" rel="noopener noreferrer">{{ label }}</a></div>
                <button v-if="usable.includes(stop)" class="text-button" type="button" @click="saveCalendar([stop], stop.stop_index)">添加此站提醒</button>
              </div>
              <p v-if="calendarExport?.stopIndex === stop.stop_index" class="notice calendar-message" role="status">{{ calendarImportHint }}</p>
            </div>
          </div>
        </section>
      </div>
    </main>
  </div>
</template>
