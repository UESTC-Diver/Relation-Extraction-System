/**
 * 入口切换规则：工作台 /app 的 el-* 组件只在首次加载 /app 时注册
 * （见 main.js 的 needsElementPlus）。从首页 / 原理页经站内切页进入 /app 时
 * 组件库尚未注册，el-input 会退化成空标签（输入框消失）、el-button 失去样式，
 * 因此这种情况必须整页加载一次；已注册后再切页仍走 SPA 过渡。
 */
export function needsElementReload(pathname, epReady = false) {
  if (epReady) return false
  const p = String(pathname || '').replace(/\/+$/, '') || '/'
  return p === '/app' || p.startsWith('/app/')
}
