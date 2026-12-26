/**
 * 首页 3D 主视觉：「双轨」——成电校徽里的两条电子轨道在深蓝空间里交汇，
 * 银杏叶沿轨道飘散，轨道交点处浮出由真实抽取结果构成的实体关系图。
 *
 * 与页面滚动联动：首屏 → 5 个功能章节各自对应一个镜头状态（STAGES）。
 * 只有本模块依赖 three.js，LandingPage 只在浏览器且支持 WebGL 时动态加载它，
 * 首页其余内容不依赖 WebGL，加载失败自动降级为静态海报。
 */
import * as THREE from 'three'
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js'

const BG = 0x041228

const C = {
  blue: 0x3f7dff,
  paleBlue: 0x9fc0ff,
  orange: 0xff6a3d,
  gold: 0xf3bf5c,
  white: 0xe8f0ff,
  teal: 0x38d6b0,
  purple: 0xb388ff,
}

/* 与工作台实体颜色同一语义：人物 / 机构 / 地点 / 时间 / 金额 / 概念 */
const TYPE_COLOR = {
  ORG: 0x3f8cff,
  PERSON: 0xff8a5c,
  LOC: 0x38d6b0,
  TIME: 0xf3bf5c,
  AMOUNT: 0xb388ff,
  CONCEPT: 0x9fc0ff,
}

/* 镜头状态：0 = 首屏，1–5 = 五个功能章节 */
const STAGES = [
  { camZ: 11.4, edgeReveal: 0.34, nodeGlow: 0.72, bloom: 0.34, rotY: 0.0, focus: 0, ring: 0.9 },
  { camZ: 9.8, edgeReveal: 0.0, nodeGlow: 0.95, bloom: 0.4, rotY: 0.2, focus: 0, ring: 0.7 },
  { camZ: 9.2, edgeReveal: 1.0, nodeGlow: 0.8, bloom: 0.44, rotY: 0.42, focus: 0, ring: 0.8 },
  { camZ: 8.6, edgeReveal: 1.0, nodeGlow: 0.5, bloom: 0.5, rotY: 0.3, focus: 1, ring: 0.55 },
  { camZ: 9.3, edgeReveal: 1.0, nodeGlow: 0.76, bloom: 0.42, rotY: 0.74, focus: 0, ring: 1.0 },
  { camZ: 10.4, edgeReveal: 1.0, nodeGlow: 0.72, bloom: 0.38, rotY: 1.05, focus: 0, ring: 0.9 },
]

/* 真实示例（腾讯收购搜狗）的实体关系子图：布局坐标只用来说明关系结构 */
const GRAPH_NODES = [
  { id: 'tx', color: TYPE_COLOR.ORG, r: 0.44, pos: [0.1, 0.35, 0.1] },
  { id: 'so', color: TYPE_COLOR.ORG, r: 0.34, pos: [1.85, 0.95, -0.45] },
  { id: 'mht', color: TYPE_COLOR.PERSON, r: 0.28, pos: [-1.45, 1.25, 0.5] },
  { id: 'wxc', color: TYPE_COLOR.PERSON, r: 0.3, pos: [1.15, -0.95, 0.6] },
  { id: 'bj', color: TYPE_COLOR.LOC, r: 0.24, pos: [-1.85, -0.65, -0.35] },
  { id: 'y2004', color: TYPE_COLOR.TIME, r: 0.2, pos: [0.2, -1.65, -0.2] },
  { id: 'amt', color: TYPE_COLOR.AMOUNT, r: 0.22, pos: [-0.25, 1.95, -0.55] },
  { id: 'sh', color: TYPE_COLOR.ORG, r: 0.22, pos: [2.75, -0.15, 0.15] },
  { id: 'search', color: TYPE_COLOR.CONCEPT, r: 0.17, pos: [2.55, 1.75, 0.05] },
]

const GRAPH_EDGES = [
  { a: 'tx', b: 'so', color: C.orange, arc: 0.55, primary: true },
  { a: 'tx', b: 'mht', color: C.gold, arc: 0.35 },
  { a: 'so', b: 'wxc', color: C.blue, arc: 0.4 },
  { a: 'so', b: 'bj', color: C.teal, arc: 0.35 },
  { a: 'so', b: 'y2004', color: C.gold, arc: 0.3 },
  { a: 'tx', b: 'amt', color: C.purple, arc: 0.35 },
  { a: 'tx', b: 'sh', color: C.paleBlue, arc: 0.32 },
  { a: 'so', b: 'search', color: C.blue, arc: 0.3 },
]

function makeRand(seed) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 4294967296
  }
}

function clamp(v, lo, hi) {
  return Math.min(hi, Math.max(lo, v))
}

function makeGlowTexture() {
  const size = 128
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d')
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  g.addColorStop(0, 'rgba(255,255,255,1)')
  g.addColorStop(0.22, 'rgba(255,255,255,0.72)')
  g.addColorStop(0.55, 'rgba(255,255,255,0.18)')
  g.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, size, size)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/* 程序化银杏叶：扇形叶面 + 中央缺口 + 叶柄 */
function makeGinkgoGeometry() {
  const s = new THREE.Shape()
  s.moveTo(0, -0.52)
  s.lineTo(0, 0.02)
  s.bezierCurveTo(-0.34, 0.02, -0.62, 0.3, -0.54, 0.56)
  s.bezierCurveTo(-0.36, 0.46, -0.15, 0.4, -0.06, 0.26)
  s.quadraticCurveTo(-0.02, 0.34, 0, 0.38)
  s.quadraticCurveTo(0.02, 0.34, 0.06, 0.26)
  s.bezierCurveTo(0.15, 0.4, 0.36, 0.46, 0.54, 0.56)
  s.bezierCurveTo(0.62, 0.3, 0.34, 0.02, 0, 0.02)
  s.lineTo(0, -0.52)
  const geo = new THREE.ShapeGeometry(s, 14)
  geo.center()
  return geo
}

function makeRing(rx, ry, color, opacity) {
  const curve = new THREE.EllipseCurve(0, 0, rx, ry, 0, Math.PI * 2, false, 0)
  const pts = curve.getPoints(220).map((p) => new THREE.Vector3(p.x, p.y, 0))
  const geo = new THREE.BufferGeometry().setFromPoints(pts)
  const mat = new THREE.LineBasicMaterial({
    color,
    transparent: true,
    opacity,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  })
  const line = new THREE.LineLoop(geo, mat)
  return { line, curve }
}

export function createOrbitScene({ canvas, reducedMotion = false }) {
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: 'high-performance',
  })
  renderer.setClearColor(BG, 1)
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 0.92

  const scene = new THREE.Scene()
  scene.fog = new THREE.FogExp2(BG, 0.022)

  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 120)
  camera.position.set(0, 0.15, STAGES[0].camZ)

  for (const [color, pos, power] of [
    [0x9fc0ff, [-5, 6, 6], 70],
    [C.orange, [6, 2, 5], 55],
    [C.blue, [-6, -3, 4], 45],
  ]) {
    const l = new THREE.PointLight(color, power, 40, 2)
    l.position.set(...pos)
    scene.add(l)
  }
  scene.add(new THREE.AmbientLight(0x2a4a7a, 0.55))

  const glowTex = makeGlowTexture()
  const world = new THREE.Group()
  scene.add(world)

  /* ---------- 两条交错轨道 + 电子 ---------- */
  const orbits = new THREE.Group()
  world.add(orbits)
  const ringSpecs = [
    { rx: 4.15, ry: 1.5, color: C.blue, opacity: 0.5, rot: [0.95, 0.16, 0.5], spin: 0.055, electrons: 5, es: 0.22 },
    { rx: 3.55, ry: 1.25, color: C.orange, opacity: 0.58, rot: [-0.92, 0.34, -0.55], spin: -0.048, electrons: 4, es: 0.2 },
    { rx: 5.4, ry: 2.05, color: C.paleBlue, opacity: 0.16, rot: [0.42, -0.2, 1.15], spin: 0.02, electrons: 0, es: 0 },
  ]
  const ringObjs = ringSpecs.map((spec, idx) => {
    const group = new THREE.Group()
    group.rotation.set(spec.rot[0], spec.rot[1], spec.rot[2])
    const { line, curve } = makeRing(spec.rx, spec.ry, spec.color, spec.opacity)
    group.add(line)
    const electrons = []
    const rand = makeRand(17 + idx * 13)
    for (let i = 0; i < spec.electrons; i++) {
      const mat = new THREE.SpriteMaterial({
        map: glowTex,
        color: spec.color,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        opacity: 0.58,
      })
      const sp = new THREE.Sprite(mat)
      sp.scale.setScalar(spec.es)
      group.add(sp)
      electrons.push({ sp, offset: rand(), speed: 0.035 + rand() * 0.035, phase: rand() * Math.PI * 2 })
    }
    orbits.add(group)
    return { group, curve, line, electrons, spin: spec.spin, opacity: spec.opacity, mat: line.material }
  })

  /* ---------- 星尘 ---------- */
  const randDust = makeRand(91)
  const dustCount = 620
  const dustPos = new Float32Array(dustCount * 3)
  for (let i = 0; i < dustCount; i++) {
    const r = 4 + randDust() * 10
    const th = randDust() * Math.PI * 2
    const ph = Math.acos(2 * randDust() - 1)
    dustPos[i * 3] = Math.sin(ph) * Math.cos(th) * r
    dustPos[i * 3 + 1] = Math.cos(ph) * r * 0.72
    dustPos[i * 3 + 2] = Math.sin(ph) * Math.sin(th) * r - 2
  }
  const dustGeo = new THREE.BufferGeometry()
  dustGeo.setAttribute('position', new THREE.BufferAttribute(dustPos, 3))
  const dustMat = new THREE.PointsMaterial({
    color: 0x9fc0ff,
    size: 0.035,
    transparent: true,
    opacity: 0.4,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    sizeAttenuation: true,
  })
  const dust = new THREE.Points(dustGeo, dustMat)
  scene.add(dust)

  /* ---------- 银杏叶（InstancedMesh，全屏飘散） ---------- */
  const leafCount = 96
  const leafGeo = makeGinkgoGeometry()
  const leafMat = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.9,
    depthWrite: false,
  })
  const leaves = new THREE.InstancedMesh(leafGeo, leafMat, leafCount)
  leaves.frustumCulled = false
  const leafData = []
  const randLeaf = makeRand(2026)
  const leafColors = [new THREE.Color(0xf3bf5c), new THREE.Color(0xffd27a), new THREE.Color(0xd9a445), new THREE.Color(0xffe1a6)]
  const dummy = new THREE.Object3D()
  for (let i = 0; i < leafCount; i++) {
    const base = new THREE.Vector3(
      (randLeaf() - 0.5) * 18,
      (randLeaf() - 0.5) * 10,
      -4.5 + randLeaf() * 5.5,
    )
    const scale = 0.16 + randLeaf() * 0.3
    leafData.push({
      base,
      scale,
      phase: randLeaf() * Math.PI * 2,
      drift: 0.25 + randLeaf() * 0.55,
      speed: 0.25 + randLeaf() * 0.4,
      spin: (randLeaf() - 0.5) * 0.9,
      spin2: (randLeaf() - 0.5) * 0.7,
      rx: randLeaf() * Math.PI * 2,
      ry: randLeaf() * Math.PI * 2,
    })
    leaves.setColorAt(i, leafColors[i % leafColors.length])
  }
  leaves.instanceColor.needsUpdate = true
  scene.add(leaves)

  /* ---------- 知识图谱：实体节点 + 关系弧线 ---------- */
  const graph = new THREE.Group()
  world.add(graph)

  const nodeMap = new Map()
  const nodeGeo = new THREE.SphereGeometry(1, 26, 26)
  const nodeObjs = []
  for (const n of GRAPH_NODES) {
    const p = new THREE.Vector3(...n.pos)
    const mat = new THREE.MeshStandardMaterial({
      color: n.color,
      emissive: n.color,
      emissiveIntensity: 1.1,
      roughness: 0.32,
      metalness: 0.15,
    })
    const mesh = new THREE.Mesh(nodeGeo, mat)
    mesh.position.copy(p)
    mesh.scale.setScalar(n.r)
    const glowMat = new THREE.SpriteMaterial({
      map: glowTex,
      color: n.color,
      transparent: true,
      opacity: 0.5,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
    const glow = new THREE.Sprite(glowMat)
    glow.position.copy(p)
    glow.scale.setScalar(n.r * 4.2)
    graph.add(mesh, glow)
    nodeMap.set(n.id, p)
    nodeObjs.push({ id: n.id, mesh, mat, glow, glowMat, baseR: n.r, phase: Math.random() * 6.28 })
  }

  const edgeObjs = []
  for (const e of GRAPH_EDGES) {
    const a = nodeMap.get(e.a)
    const b = nodeMap.get(e.b)
    const dir = b.clone().sub(a)
    const mid = a.clone().add(b).multiplyScalar(0.5)
    const perp = new THREE.Vector3(-dir.y, dir.x, 0).normalize().multiplyScalar(e.arc)
    mid.add(perp).add(new THREE.Vector3(0, 0, 0.25))
    const curve = new THREE.QuadraticBezierCurve3(a, mid, b)
    const pts = curve.getPoints(44)
    const geo = new THREE.BufferGeometry().setFromPoints(pts)
    const mat = new THREE.LineBasicMaterial({
      color: e.color,
      transparent: true,
      opacity: 0.44,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
    const line = new THREE.Line(geo, mat)
    line.geometry.setDrawRange(0, 0)
    const pulseMat = new THREE.SpriteMaterial({
      map: glowTex,
      color: e.color,
      transparent: true,
      opacity: 0.95,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
    const pulse = new THREE.Sprite(pulseMat)
    pulse.scale.setScalar(e.primary ? 0.42 : 0.26)
    pulse.visible = false
    graph.add(line, pulse)
    edgeObjs.push({
      line,
      mat,
      geo,
      pts: pts.length,
      curve,
      pulse,
      pulseMat,
      primary: !!e.primary,
      color: e.color,
      offset: Math.random(),
      speed: 0.26 + Math.random() * 0.18,
      baseOpacity: 0.44,
    })
  }

  /* ---------- 后处理 ---------- */
  const composer = new EffectComposer(renderer)
  composer.addPass(new RenderPass(scene, camera))
  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), STAGES[0].bloom, 0.62, 0.42)
  composer.addPass(bloom)
  composer.addPass(new OutputPass())

  /* ---------- 状态 ---------- */
  const state = {
    stage: 0,
    progress: 0,
    pointerX: 0,
    pointerY: 0,
    layoutX: 1.9,
    viewW: 1,
    viewH: 1,
  }
  const cur = {
    camZ: STAGES[0].camZ,
    edgeReveal: STAGES[0].edgeReveal,
    nodeGlow: STAGES[0].nodeGlow,
    bloom: STAGES[0].bloom,
    rotY: STAGES[0].rotY,
    focus: STAGES[0].focus,
    ring: STAGES[0].ring,
  }
  const target = { ...cur }

  function applyLayout() {
    const w = window.innerWidth
    const h = window.innerHeight
    state.viewW = w
    state.viewH = h
    state.layoutX = w >= 1080 ? 2.25 : w >= 820 ? 1.3 : 0.2
    camera.aspect = w / Math.max(1, h)
    const aspect = camera.aspect
    // 窄屏把镜头拉远一点，避免轨道与节点被裁掉
    const distBoost = aspect < 1 ? 2.4 : aspect < 1.35 ? 1.0 : 0
    camera.userData.distBoost = distBoost
    camera.updateProjectionMatrix()
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(w, h, false)
    composer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    composer.setSize(w, h)
  }

  function updateScene(t, dt, smooth = true) {
    const st = STAGES[state.stage] || STAGES[0]
    target.camZ = st.camZ + (state.viewW < 820 ? 1.6 : 0) + state.progress * -0.35
    target.edgeReveal = st.edgeReveal
    target.nodeGlow = st.nodeGlow
    target.bloom = st.bloom
    target.rotY = st.rotY + state.progress * 0.25
    target.focus = st.focus
    target.ring = st.ring

    const k = smooth ? 1 - Math.exp(-dt * 2.2) : 1
    for (const key of Object.keys(cur)) {
      cur[key] += (target[key] - cur[key]) * k
    }

    const pointerK = smooth ? 1 - Math.exp(-dt * 3.2) : 1
    const px = state.pointerX
    const py = state.pointerY

    camera.position.x += (px * 0.55 - camera.position.x) * pointerK
    camera.position.y += (0.12 - py * 0.32 + (state.progress - 0.5) * 0.4 - camera.position.y) * pointerK
    camera.position.z += (cur.camZ + camera.userData.distBoost - camera.position.z) * pointerK
    camera.lookAt(state.viewW < 1080 ? 0 : 0.45, 0, 0)

    world.position.x += (state.layoutX - world.position.x) * Math.min(1, (smooth ? dt * 3 : 1))
    world.position.y = -0.1
    world.rotation.y = cur.rotY + px * 0.14 + Math.sin(t * 0.16) * 0.03
    world.rotation.x = -0.05 + py * 0.08 + Math.cos(t * 0.13) * 0.015

    /* 轨道旋转与电子 */
    for (const r of ringObjs) {
      r.group.rotation.z += dt * r.spin
      r.mat.opacity = r.opacity * (0.55 + 0.45 * cur.ring)
      for (const e of r.electrons) {
        const p = r.curve.getPointAt((t * e.speed + e.offset) % 1)
        e.sp.position.set(p.x, p.y, 0)
        const s = 0.2 * (0.8 + 0.35 * Math.sin(t * 2.4 + e.phase)) * (0.7 + 0.4 * cur.ring)
        e.sp.scale.setScalar(s)
      }
    }

    /* 星尘缓慢转动 */
    dust.rotation.y = t * 0.012
    dust.rotation.x = Math.sin(t * 0.05) * 0.04

    /* 银杏叶 */
    for (let i = 0; i < leafCount; i++) {
      const l = leafData[i]
      dummy.position.set(
        l.base.x + Math.sin(t * l.speed + l.phase) * l.drift,
        l.base.y + Math.cos(t * l.speed * 0.8 + l.phase) * l.drift * 0.72 + Math.sin(t * 0.22 + l.phase) * 0.35,
        l.base.z,
      )
      dummy.rotation.set(
        l.rx + t * l.spin,
        l.ry + t * l.spin2,
        Math.sin(t * l.speed * 0.9 + l.phase) * 0.9,
      )
      const sc = l.scale * (0.85 + 0.18 * Math.sin(t * 0.9 + l.phase))
      dummy.scale.setScalar(sc)
      dummy.updateMatrix()
      leaves.setMatrixAt(i, dummy.matrix)
    }
    leaves.instanceMatrix.needsUpdate = true

    /* 节点：呼吸 + 焦点增亮 */
    const focusNodes = new Set(['tx', 'so'])
    for (const n of nodeObjs) {
      const isFocus = cur.focus > 0.05 && focusNodes.has(n.id)
      const glowScale = n.baseR * 4.2 * (0.82 + 0.16 * Math.sin(t * 1.6 + n.phase))
        * (isFocus ? 1 + cur.focus * 0.55 : 1)
      n.glow.scale.setScalar(glowScale)
      n.glowMat.opacity = clamp(0.14 + cur.nodeGlow * 0.32 + (isFocus ? cur.focus * 0.32 : 0), 0, 1)
      n.mat.emissiveIntensity = cur.nodeGlow * (0.85 + 0.14 * Math.sin(t * 2.1 + n.phase)) + (isFocus ? cur.focus * 0.9 : 0)
      const s = n.baseR * (1 + 0.035 * Math.sin(t * 1.7 + n.phase))
      n.mesh.scale.setScalar(s)
    }

    /* 关系弧线：按顺序绘制 + 光子沿线巡游 */
    const total = edgeObjs.length
    for (let i = 0; i < total; i++) {
      const e = edgeObjs[i]
      const local = clamp(cur.edgeReveal * total - i, 0, 1)
      const shown = Math.max(0, Math.floor(e.pts * local))
      e.geo.setDrawRange(0, local > 0.01 ? Math.max(2, shown) : 0)
      e.line.visible = local > 0.01
      const dim = cur.focus > 0.05 && !e.primary ? 1 - cur.focus * 0.62 : 1
      e.mat.opacity = e.baseOpacity * (e.primary ? 1 + cur.focus * 1.3 : 1) * dim
      if (e.primary) {
        e.mat.color.setHex(cur.focus > 0.05 ? 0xff8a4d : e.color)
      } else {
        e.mat.color.setHex(e.color)
      }
      const pulseOn = local >= 0.98 && cur.edgeReveal > 0.8
      e.pulse.visible = pulseOn
      if (pulseOn) {
        const u = (t * e.speed + e.offset) % 1
        const p = e.curve.getPointAt(u)
        e.pulse.position.copy(p)
        const sc = (e.primary ? 0.44 : 0.25) * (1 + 0.18 * Math.sin(t * 5 + e.offset * 9)) * (e.primary ? 1 + cur.focus * 0.8 : 1)
        e.pulse.scale.setScalar(sc)
        e.pulseMat.opacity = (e.primary ? 0.85 : 0.6) * dim
      }
    }

    bloom.strength = cur.bloom
  }

  let raf = 0
  let running = false
  let disposed = false
  const start = performance.now()

  function frame(now) {
    if (disposed) return
    const t = (now - start) / 1000
    const dt = 1 / 60
    updateScene(t, dt, true)
    composer.render()
    if (running) raf = requestAnimationFrame(frame)
  }

  function renderStatic() {
    updateScene(0, 1, false)
    composer.render()
  }

  function onPointerMove(e) {
    state.pointerX = (e.clientX / window.innerWidth) * 2 - 1
    state.pointerY = (e.clientY / window.innerHeight) * 2 - 1
  }

  function onVisibility() {
    if (reducedMotion) return
    if (document.hidden) {
      running = false
      cancelAnimationFrame(raf)
    } else if (!running) {
      running = true
      raf = requestAnimationFrame(frame)
    }
  }

  applyLayout()
  window.addEventListener('resize', applyLayout)
  window.addEventListener('pointermove', onPointerMove, { passive: true })
  document.addEventListener('visibilitychange', onVisibility)

  if (reducedMotion) {
    renderStatic()
  } else {
    running = true
    raf = requestAnimationFrame(frame)
  }

  return {
    canvas,
    setStage(i) {
      state.stage = clamp(i | 0, 0, STAGES.length - 1)
      if (reducedMotion) renderStatic()
    },
    setProgress(p) {
      state.progress = clamp(p, 0, 1)
      if (reducedMotion) renderStatic()
    },
    resize() {
      applyLayout()
      if (reducedMotion) renderStatic()
    },
    dispose() {
      disposed = true
      running = false
      cancelAnimationFrame(raf)
      window.removeEventListener('resize', applyLayout)
      window.removeEventListener('pointermove', onPointerMove)
      document.removeEventListener('visibilitychange', onVisibility)
      scene.traverse((obj) => {
        if (obj.geometry) obj.geometry.dispose()
        if (obj.material) {
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
          for (const m of mats) {
            if (m.map && m.map !== glowTex) m.map.dispose()
            m.dispose()
          }
        }
      })
      glowTex.dispose()
      composer.dispose?.()
      renderer.dispose()
    },
  }
}
