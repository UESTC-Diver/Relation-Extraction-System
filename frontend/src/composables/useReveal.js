import { onBeforeUnmount, onMounted } from 'vue'

/**
 * 逐屏显现：一屏一屏地出现，而不是一打开就全在。
 *
 * 以 [data-screen] 为单位触发，不是以单个元素为单位：
 * 屏顶进到视口 62% 以内，这一屏就整组开始，屏内区块按 DOM 顺序
 * 各错开 90ms（最多五级，450ms 封顶）。这样一屏比视口略高时，
 * 底部的两行也不会因为"还没滚到"而空着——翻到这一屏，内容就铺满。
 *
 * 62% 而不是 85%：85% 时屏顶才刚进视口下沿，轻轻一滚下一屏就开始播，
 * 人还没看到就先演完了。取 62% 是让内容走到视口下半部才浮现。
 *
 * 早先按元素触发、触发线取 innerHeight - 48，元素刚露头就播完，
 * 滚下去只看到终态，观感是"页面本来就有这些内容"，不是"翻到才出现"。
 *
 * 用 getBoundingClientRect 而不是 IntersectionObserver：整屏跳转（锚点、
 * PageDown、自动化滚动）会让元素从视口下方直接跨到视口上方，IO 两端都不
 * 相交，回调一次都不发，区块会永远停在初始态。直接读位置没有这个漏洞。
 *
 * CSS 默认态就是终态；只有 JS 挂载成功且未开启 reduced-motion 才加
 * html.reveal-anim，让初始态生效。脚本报错时内容依然完整可读。
 */
const STEP = 90
const MAX_STEPS = 5
const ENTER_RATIO = 0.62

export function useReveal(rootSelector) {
  let frame = 0
  let els = []
  let screens = []
  let onScroll = null
  let onResize = null

  /* 按屏分组，并按屏内顺序分配错开时长：越靠后的区块等得越久。 */
  function buildScreens() {
    const map = new Map()
    for (const el of els) {
      const screen = el.closest('[data-screen]') || document.body
      const bucket = map.get(screen)
      if (bucket) bucket.push(el)
      else map.set(screen, [el])
    }
    screens = [...map.entries()].map(([el, items]) => {
      items.forEach((item, i) => {
        item.style.setProperty('--d', `${Math.min(i, MAX_STEPS) * STEP}ms`)
      })
      return { el, items, done: false }
    })
  }

  function sync() {
    frame = 0
    const enterLine = window.innerHeight * ENTER_RATIO
    for (const screen of screens) {
      if (screen.done) continue
      if (screen.el.getBoundingClientRect().top >= enterLine) continue
      // 用 data 属性而非 class：Vue 在 :class 变化时会整体覆盖 className，
      // 把外部加上的 is-in 擦掉，导致已显现元素（看板行 / 能力项 / FAQ / 示例卡）
      // 在点击后瞬间回到 opacity: 0 且无法复原。
      for (const el of screen.items) el.setAttribute('data-reveal', 'in')
      screen.done = true
    }
  }

  function queue() {
    if (frame) return
    frame = requestAnimationFrame(sync)
  }

  onMounted(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    document.documentElement.classList.add('reveal-anim')
    els = [...document.querySelectorAll(`${rootSelector} .reveal`)]
    buildScreens()
    onScroll = queue
    onResize = queue
    window.addEventListener('scroll', queue, { passive: true })
    window.addEventListener('resize', queue, { passive: true })
    queue()
  })

  onBeforeUnmount(() => {
    document.documentElement.classList.remove('reveal-anim')
    if (onScroll) window.removeEventListener('scroll', onScroll)
    if (onResize) window.removeEventListener('resize', onResize)
    cancelAnimationFrame(frame)
    els = []
    screens = []
  })

  return { queue }
}
