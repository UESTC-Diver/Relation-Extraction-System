import { onBeforeUnmount, onMounted } from 'vue'

/**
 * 滚动显现：元素进入视口前一行时加 .is-in，只加一次，不回放。
 *
 * 用 getBoundingClientRect 而不是 IntersectionObserver：整屏跳转（锚点、
 * PageDown、自动化滚动）会让元素从视口下方直接跨到视口上方，IO 两端都不
 * 相交，回调一次都不发，区块会永远停在初始态。直接读位置没有这个漏洞。
 *
 * CSS 默认态就是终态；只有 JS 挂载成功且未开启 reduced-motion 才加
 * html.reveal-anim，让初始态生效。脚本报错时内容依然完整可读。
 */
export function useReveal(rootSelector) {
  let frame = 0
  let els = []
  let onScroll = null
  let onResize = null

  function sync() {
    frame = 0
    const enterLine = window.innerHeight - 48
    for (const el of els) {
      if (el.classList.contains('is-in')) continue
      if (el.getBoundingClientRect().top < enterLine) el.classList.add('is-in')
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
  })

  return { queue }
}
