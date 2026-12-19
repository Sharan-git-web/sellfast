import { describe, it, expect, vi } from 'vitest'
import { speakWithFallback, activeProviderId, createServerProvider } from './voice'

const prov = (id, available, impl) => ({ id, isAvailable: () => available, speak: impl || (async () => {}), cancel() {} })

describe('voice provider fallback', () => {
  it('uses the first available provider (browser first)', async () => {
    const a = vi.fn(async () => {}), b = vi.fn(async () => {})
    const r = await speakWithFallback([prov('browser', true, a), prov('server', true, b)], 'x')
    expect(r).toMatchObject({ ok: true, provider: 'browser' })
    expect(a).toHaveBeenCalled(); expect(b).not.toHaveBeenCalled()
  })
  it('falls back to the server provider when browser is unavailable', async () => {
    const r = await speakWithFallback([prov('browser', false), prov('server', true)], 'x')
    expect(r).toMatchObject({ ok: true, provider: 'server' })
  })
  it('falls back when the browser provider throws', async () => {
    const r = await speakWithFallback([prov('browser', true, async () => { throw new Error('boom') }), prov('server', true)], 'x')
    expect(r.provider).toBe('server'); expect(r.errors[0]).toContain('boom')
  })
  it('reports failure (never success) when nothing speaks -> text fallback', async () => {
    const r = await speakWithFallback([prov('browser', false), prov('server', false)], 'x')
    expect(r.ok).toBe(false); expect(r.provider).toBeNull(); expect(r.errors).toHaveLength(2)
    const r2 = await speakWithFallback([prov('server', true, async () => { throw new Error('502') })], 'x')
    expect(r2.ok).toBe(false)
  })
  it('activeProviderId', () => {
    expect(activeProviderId([prov('browser', false), prov('server', true)])).toBe('server')
    expect(activeProviderId([prov('browser', false), prov('server', false)])).toBe('none')
  })
  it('server provider is unavailable unless backend status says so; failed status never flips it on', async () => {
    const p = createServerProvider(async () => ({ ok: true, json: async () => ({ available: false }) }), 'http://x')
    expect(await p.refresh()).toBe(false)
    const p2 = createServerProvider(async () => { throw new Error('down') }, 'http://x')
    expect(await p2.refresh()).toBe(false)
    const p3 = createServerProvider(async () => ({ ok: true, json: async () => ({ available: true }) }), 'http://x')
    expect(await p3.refresh()).toBe(true)
    const p4 = createServerProvider(async () => ({ ok: false, status: 501, json: async () => ({}) }), 'http://x')
    await expect(p4.speak('x')).rejects.toThrow('501')
  })
})
