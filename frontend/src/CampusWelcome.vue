<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import logo from './assets/campus/wuhan-university.png'
import daylight from './assets/campus/campus-daylight.jpg'
import sunset from './assets/campus/campus-sunset.jpg'
import ginkgo from './assets/campus/library-ginkgo.jpg'

const campusPost = 'https://www.xiaohongshu.com/explore/6ac65bc70000000015003d7a?xsec_token=ABmO8pWsk1krUxvqzL_id8mC6O3lmhMK0s4r3Pe3Fsj84=&xsec_source=pc_search&source=web_explore_feed'
const ginkgoPost = 'https://www.xiaohongshu.com/explore/6b07da7c000000001f017f8c?xsec_token=AB2xzq1mUaTCbybyX8V-az6G6NYULzWFPQtgwy8TcwrNo=&xsec_source=pc_search&source=web_explore_feed'
const photos = [
  { image: daylight, description: '阳光下的武大校园建筑', url: campusPost, sideways: true },
  { image: sunset, description: '夕阳下的武大校园建筑', url: campusPost, sideways: true },
  { image: ginkgo, description: '武汉大学图书馆前的金黄银杏', url: ginkgoPost },
]
const title = '构建你的校园生活。'
const slideDuration = 5000
const hero = ref(null)
const active = ref(0)
const direction = ref('next')
const playing = ref(true)
const onScreen = ref(false)
const pageVisible = ref(true)
const photoFocused = ref(false)
let timer
let observer

function scheduleSlide() {
  clearTimeout(timer)
  if (playing.value && onScreen.value && pageVisible.value && !photoFocused.value) {
    timer = setTimeout(() => move(1), slideDuration)
  }
}

function move(offset) {
  direction.value = offset > 0 ? 'next' : 'previous'
  active.value = (active.value + photos.length + offset) % photos.length
  photoFocused.value = false
  scheduleSlide()
}

function updateVisibility() {
  pageVisible.value = !document.hidden
}

watch([playing, onScreen, pageVisible, photoFocused], scheduleSlide)

onMounted(() => {
  playing.value = !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  updateVisibility()
  document.addEventListener('visibilitychange', updateVisibility)
  observer = new IntersectionObserver(([entry]) => {
    onScreen.value = entry.isIntersecting
  }, { threshold: .15 })
  observer.observe(hero.value)
  for (const photo of photos.slice(1)) {
    const image = new Image()
    image.src = photo.image
  }
})

onBeforeUnmount(() => {
  clearTimeout(timer)
  observer?.disconnect()
  document.removeEventListener('visibilitychange', updateVisibility)
})
</script>

<template>
  <section ref="hero" class="campus-welcome" aria-label="武汉大学校园风光轮播"
    @keydown.left.prevent="move(-1)" @keydown.right.prevent="move(1)">
    <Transition :name="direction">
      <a :key="active" class="welcome-photo" :class="{ 'photo-sideways': photos[active].sideways }"
        :href="photos[active].url" target="_blank" rel="noopener noreferrer"
        :aria-label="`${photos[active].description}，在新标签页打开小红书原帖`"
        @focus="photoFocused = $event.currentTarget.matches(':focus-visible')" @blur="photoFocused = false">
        <img :src="photos[active].image" alt="" :fetchpriority="active === 0 ? 'high' : 'auto'" draggable="false">
      </a>
    </Transition>

    <div class="welcome-shade" aria-hidden="true"></div>
    <img class="welcome-logo" :src="logo" alt="武汉大学">
    <div class="welcome-title">
      <h1 class="welcome-name">珞珈每步路</h1>
      <p class="welcome-tagline">
        <span class="welcome-title-text">{{ title }}</span>
      </p>
    </div>

    <button class="welcome-arrow arrow-left" type="button" aria-label="上一张照片" @click="move(-1)">
      <span aria-hidden="true"></span>
    </button>
    <button class="welcome-arrow arrow-right" type="button" aria-label="下一张照片" @click="move(1)">
      <span aria-hidden="true"></span>
    </button>
    <span class="welcome-scroll" aria-hidden="true">↓</span>
    <button class="welcome-play" type="button" :aria-label="playing ? '暂停自动轮播' : '继续自动轮播'"
      @click="playing = !playing">
      <span :class="playing ? 'pause-symbol' : 'play-symbol'" aria-hidden="true"></span>
    </button>
  </section>
</template>

<style scoped>
.campus-welcome {
  --welcome-edge: clamp(20px, 4.8vw, 88px);
  position: relative;
  isolation: isolate;
  height: 100vh;
  height: 100svh;
  overflow: hidden;
  background: #17261f;
  color: #fff;
}
.welcome-photo {
  position: absolute;
  inset: 0;
  container-type: size;
  display: block;
  overflow: hidden;
  touch-action: pan-y;
}
.welcome-photo:focus-visible { outline: 3px solid white; outline-offset: -6px; z-index: 2; }
.welcome-photo img {
  position: absolute;
  top: 50%;
  left: 50%;
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  transform: translate(-50%, -50%);
}
.photo-sideways img {
  width: 100cqh;
  height: 100cqw;
  transform: translate(-50%, -50%) rotate(-90deg);
}
.next-enter-active, .next-leave-active, .previous-enter-active, .previous-leave-active {
  transition: transform .65s cubic-bezier(.65, 0, .35, 1);
}
.next-leave-active, .previous-leave-active { pointer-events: none; }
.next-enter-from, .previous-leave-to { transform: translateX(100%); }
.next-leave-to, .previous-enter-from { transform: translateX(-100%); }
.welcome-shade {
  position: absolute;
  z-index: 3;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(0deg, #091c16b8 0%, #091c1659 24%, transparent 55%);
}
.welcome-logo {
  position: absolute;
  z-index: 4;
  top: max(22px, env(safe-area-inset-top));
  left: var(--welcome-edge);
  width: clamp(160px, 18vw, 285px);
  height: auto;
  pointer-events: none;
}
.welcome-title {
  position: absolute;
  z-index: 4;
  left: var(--welcome-edge);
  bottom: clamp(80px, 13vh, 144px);
  display: grid;
  gap: clamp(8px, 1.35vw, 22px);
  text-shadow: 0 3px 22px #0009;
  pointer-events: none;
}
.welcome-name {
  color: #ffe0a0;
  font: 900 clamp(36px, 7.8vw, 124px)/1.05 "SimHei", "黑体", "Microsoft YaHei", "PingFang SC", sans-serif;
  font-synthesis: weight;
  letter-spacing: .04em;
}
.welcome-tagline {
  color: white;
  font: 900 clamp(26px, 6.4vw, 104px)/1.15 "Songti SC", "SimSun", "宋体", "Noto Serif CJK SC", serif;
  font-synthesis: weight;
  white-space: nowrap;
}
.welcome-title-text {
  display: inline-block;
  animation: type-title 1.62s steps(9, end) .28s both;
}
@keyframes type-title {
  from { clip-path: inset(-25% 100% -25% 0); }
  to { clip-path: inset(-25% 0 -25% 0); }
}
.welcome-arrow, .welcome-play {
  position: absolute;
  z-index: 5;
  display: grid;
  place-items: center;
  color: white;
  border: 1px solid transparent;
  background: transparent;
}
.welcome-arrow {
  top: 50%;
  width: clamp(46px, 5vw, 74px);
  height: clamp(78px, 13vh, 138px);
  border-radius: 12px;
  opacity: 0;
  transform: translateY(-50%);
  transition: opacity .2s, background-color .2s;
}
.arrow-left { left: clamp(4px, 1.5vw, 24px); }
.arrow-right { right: clamp(4px, 1.5vw, 24px); }
.welcome-arrow:hover, .welcome-arrow:focus-visible {
  opacity: 1;
  background: #10292155;
  border-color: #ffffff55;
  backdrop-filter: blur(5px);
}
.welcome-arrow span {
  width: 16px;
  height: 16px;
  border-top: 2px solid currentColor;
  border-right: 2px solid currentColor;
}
.arrow-left span { transform: translateX(3px) rotate(-135deg); }
.arrow-right span { transform: translateX(-3px) rotate(45deg); }
.welcome-scroll {
  position: absolute;
  z-index: 4;
  bottom: max(22px, env(safe-area-inset-bottom));
  left: 50%;
  transform: translateX(-50%);
  font: 300 28px/1 system-ui, sans-serif;
  text-shadow: 0 1px 5px #071b17;
  pointer-events: none;
}
.welcome-play {
  right: var(--welcome-edge);
  bottom: max(21px, env(safe-area-inset-bottom));
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: #071b1744;
  border-color: #ffffff50;
}
.welcome-play:hover, .welcome-play:focus-visible { background: #071b17a0; }
.welcome-arrow:focus-visible, .welcome-play:focus-visible { outline: 2px solid white; outline-offset: 3px; }
.pause-symbol { width: 11px; height: 13px; border-inline: 3px solid currentColor; }
.play-symbol {
  border-top: 7px solid transparent;
  border-bottom: 7px solid transparent;
  border-left: 10px solid currentColor;
  margin-left: 3px;
}

@supports (animation-timeline: view()) {
  @media (prefers-reduced-motion: no-preference) {
    .campus-welcome { view-timeline-name: --welcome-view; }
    .campus-welcome::after {
      content: "";
      position: absolute;
      z-index: 3;
      inset: auto 0 0;
      height: clamp(105px, 19vh, 225px);
      background: linear-gradient(transparent, var(--page-background));
      pointer-events: none;
      animation: soften-welcome-edge linear both;
      animation-timeline: --welcome-view;
      animation-range: exit 0% exit 34%;
    }
  }
}
@keyframes soften-welcome-edge {
  from { opacity: 0; }
  to { opacity: .92; }
}

@media (hover: none) {
  .welcome-arrow { opacity: .8; background: #10292144; }
  .welcome-arrow:active { background: #10292188; }
}
@media (prefers-reduced-motion: reduce) {
  .next-enter-active, .next-leave-active, .previous-enter-active, .previous-leave-active,
  .welcome-arrow { transition: none; }
  .welcome-title-text { animation: none; }
}
</style>
