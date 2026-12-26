import { describe, expect, it } from 'vitest'
import { needsElementReload } from '../src/utils/entry'

describe('needsElementReload', () => {
  it('组件库未就绪时进入 /app 必须整页加载', () => {
    expect(needsElementReload('/app', false)).toBe(true)
    expect(needsElementReload('/app/', false)).toBe(true)
    expect(needsElementReload('/app/sub', false)).toBe(true)
  })

  it('组件库已注册后 /app 走站内切页过渡', () => {
    expect(needsElementReload('/app', true)).toBe(false)
    expect(needsElementReload('/app/', true)).toBe(false)
  })

  it('首页、原理页与形近路径不触发整页加载', () => {
    expect(needsElementReload('/', false)).toBe(false)
    expect(needsElementReload('/theory', false)).toBe(false)
    expect(needsElementReload('/application', false)).toBe(false)
    expect(needsElementReload('', false)).toBe(false)
  })
})
