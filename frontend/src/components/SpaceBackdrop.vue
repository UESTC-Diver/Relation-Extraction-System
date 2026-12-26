<template>
  <div class="space-bg" aria-hidden="true">
    <canvas ref="canvasEl" class="space-bg-canvas"></canvas>
  </div>
</template>

<script setup>
/* 内页共用的星轨底：一片缓慢自转的夜空，两条电子轨道、散落的星尘与飘过的银杏。
   轻量 Canvas 2D，不引 three；只用变换与透明度，静帧即完整画面。
   prefers-reduced-motion 时只画一帧，不启动循环。 */
import { onBeforeUnmount, onMounted, ref } from 'vue'

const canvasEl = ref(null)
let ctx = null
let raf = 0
let running = true
let w = 0
let h = 0
let dpr = 1
let stars = []
let orbits = []
let leaves = []
let last = 0

const TAU = Math.PI * 2

function rand(a, b) {
  return a + Math.random() * (b - a)
}

function makeStars() {
  const count = Math.round(Math.min(260, Math.max(110, (w * h) / 9000)))
  stars = Array.from({ length: count }, () => ({
    x: Math.random() * w,
    y: Math.random() * h,
    r: rand(0.35, 1.5),
    a: rand(0.15, 0.7),
    p: rand(0, TAU),
    s: rand(0.25, 1.1),
    drift: rand(0.004, 0.03),
  }))
}

function makeOrbits() {
  const cx = w * (w >= 900 ? 0.76 : 0.62)
  const cy = h * (w >= 900 ? 0.34 : 0.26)
  const scale = Math.max(w, h) / 1440
  orbits = [
    { cx, cy, rx: 520 * scale, ry: 190 * scale, tilt: -0.42, speed: 0.018, color: '63, 125, 255', alpha: 0.32, e: 3 },
    { cx, cy, rx: 430 * scale, ry: 150 * scale, tilt: 0.5, speed: -0.024, color: '255, 106, 61', alpha: 0.3, e: 2 },
    { cx, cy, rx: 700 * scale, ry: 260 * scale, tilt: 0.1, speed: 0.008, color: '159, 192, 255', alpha: 0.13, e: 0 },
  ]
}

function makeLeaves() {
  leaves = Array.from({ length: 5 }, () => ({
    x: Math.random() * w,
    y: Math.random() * h,
    s: rand(10, 22),
    r: rand(0, TAU),
    vr: rand(-0.003, 0.003),
    vy: rand(0.05, 0.16),
    vx: rand(-0.08, 0.08),
    a: rand(0.08, 0.2),
    p: rand(0, TAU),
  }))
}

function drawLeaf(x, y, s, rot, alpha) {
  ctx.save()
  ctx.translate(x, y)
  ctx.rotate(rot)
  ctx.fillStyle = `rgba(243, 191, 92, ${alpha})`
  ctx.beginPath()
  ctx.moveTo(0, s)
  ctx.lineTo(0, s * 0.2)
  ctx.bezierCurveTo(-s * 0.95, s * 0.2, -s * 1.05, -s * 0.55, -s * 0.25, -s * 1.05)
  ctx.bezierCurveTo(-s * 0.55, -s * 0.5, -s * 0.15, -s * 0.1, 0, s * 0.2)
  ctx.bezierCurveTo(s * 0.15, -s * 0.1, s * 0.55, -s * 0.5, s * 0.25, -s * 1.05)
  ctx.bezierCurveTo(s * 1.05, -s * 0.55, s * 0.95, s * 0.2, 0, s * 0.2)
  ctx.closePath()
  ctx.fill()
  ctx.restore()
}

function draw(t) {
  ctx.clearRect(0, 0, w, h)

  /* 星尘 */
  for (const st of stars) {
    const tw = 0.62 + 0.38 * Math.sin(t * 0.0011 * st.s + st.p)
    const x = (st.x + t * st.drift) % (w + 4)
    ctx.beginPath()
    ctx.fillStyle = `rgba(226, 238, 255, ${st.a * tw})`
    ctx.arc(x, st.y, st.r, 0, TAU)
    ctx.fill()
  }

  /* 轨道 */
  for (const o of orbits) {
    ctx.save()
    ctx.translate(o.cx, o.cy)
    ctx.rotate(o.tilt + t * 0.000012 * o.speed * 100)
    ctx.strokeStyle = `rgba(${o.color}, ${o.alpha})`
    ctx.lineWidth = 1
    ctx.beginPath()
    ctx.ellipse(0, 0, o.rx, o.ry, 0, 0, TAU)
    ctx.stroke()

    for (let i = 0; i < o.e; i += 1) {
      const th = t * 0.00022 * (i % 2 ? -1 : 1) * (o.speed > 0 ? 1 : -1) + (i * TAU) / o.e
      const px = Math.cos(th) * o.rx
      const py = Math.sin(th) * o.ry
      const g = ctx.createRadialGradient(px, py, 0, px, py, 12)
      g.addColorStop(0, `rgba(${o.color}, 0.95)`)
      g.addColorStop(0.35, `rgba(${o.color}, 0.45)`)
      g.addColorStop(1, `rgba(${o.color}, 0)`)
      ctx.fillStyle = g
      ctx.beginPath()
      ctx.arc(px, py, 12, 0, TAU)
      ctx.fill()
      ctx.fillStyle = '#fff6ea'
      ctx.beginPath()
      ctx.arc(px, py, 1.9, 0, TAU)
      ctx.fill()
    }
    ctx.restore()
  }

  /* 银杏叶 */
  for (const lf of leaves) {
    const y = ((lf.y + t * lf.vy * 0.06) % (h + 80)) - 40
    const x = lf.x + Math.sin(t * 0.0004 + lf.p) * 16 + t * lf.vx * 0.01
    drawLeaf(x, y, lf.s, lf.r + t * lf.vr, lf.a * (0.7 + 0.3 * Math.sin(t * 0.0008 + lf.p)))
  }
}

function loop(now) {
  if (!running) return
  raf = requestAnimationFrame(loop)
  if (now - last < 33) return
  last = now
  draw(now)
}

function resize() {
  const el = canvasEl.value
  if (!el) return
  w = window.innerWidth
  h = window.innerHeight
  dpr = Math.min(window.devicePixelRatio || 1, 2)
  el.width = Math.round(w * dpr)
  el.height = Math.round(h * dpr)
  el.style.width = `${w}px`
  el.style.height = `${h}px`
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  makeStars()
  makeOrbits()
  if (!reduced) makeLeaves()
  draw(performance.now())
}

let reduced = false

function onVisibility() {
  running = !document.hidden
  if (running) {
    last = 0
    raf = requestAnimationFrame(loop)
  } else {
    cancelAnimationFrame(raf)
  }
}

onMounted(() => {
  const el = canvasEl.value
  if (!el) return
  ctx = el.getContext('2d')
  if (!ctx) return
  reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  resize()
  window.addEventListener('resize', resize)
  document.addEventListener('visibilitychange', onVisibility)
  if (!reduced) raf = requestAnimationFrame(loop)
})

onBeforeUnmount(() => {
  running = false
  cancelAnimationFrame(raf)
  window.removeEventListener('resize', resize)
  document.removeEventListener('visibilitychange', onVisibility)
})
</script>

<style scoped>
.space-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
  background:
    radial-gradient(ellipse 70% 55% at 78% 12%, rgba(38, 92, 190, 0.26), transparent 62%),
    radial-gradient(ellipse 55% 50% at 12% 88%, rgba(255, 106, 61, 0.1), transparent 66%),
    radial-gradient(ellipse 50% 40% at 50% 50%, rgba(16, 48, 104, 0.4), transparent 70%),
    linear-gradient(180deg, #03102a 0%, #061732 48%, #040f26 100%);
}
.space-bg::after {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(148, 180, 255, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(148, 180, 255, 0.035) 1px, transparent 1px);
  background-size: 72px 72px;
  mask-image: radial-gradient(ellipse 80% 70% at 50% 40%, #000 20%, transparent 78%);
  -webkit-mask-image: radial-gradient(ellipse 80% 70% at 50% 40%, #000 20%, transparent 78%);
}
.space-bg-canvas {
  position: absolute;
  inset: 0;
  display: block;
  opacity: 0.9;
}
</style>
