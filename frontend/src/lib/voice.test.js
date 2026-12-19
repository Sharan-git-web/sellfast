import { describe, it, expect, vi } from 'vitest'
import { speakWithFallback, activeProviderId, createServerProvider, VoiceError } from './voice'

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

// ---- Phase 6: real playback pipeline with a fake <audio> and URL ----
function rig({ status = 200, type = 'audio/wav', size = 100, playImpl } = {}) {
  const urls = { created: [], revoked: [] }
  class FakeAudio {
    constructor() { FakeAudio.last = this; this.paused = true }
    play() { this.paused = false; return playImpl ? playImpl(this) : Promise.resolve() }
    pause() { this.paused = true }
  }
  const URLf = { createObjectURL: (b) => { const u = `blob:${urls.created.length}`; urls.created.push(u); return u }, revokeObjectURL: (u) => urls.revoked.push(u) }
  const fetchImpl = async (u) => u.endsWith('/status') ? { ok: true, json: async () => ({ available: true }) }
    : ({ ok: status === 200, status, headers: { get: () => type }, json: async () => ({ detail: 'no_credits: x' }), blob: async () => ({ size }) })
  const p = createServerProvider(fetchImpl, 'http://x', { Audio: FakeAudio, URL: URLf })
  return { p, urls, FakeAudio }
}

describe('server audio playback (Phase 6)', () => {
  it('plays a valid audio response, resolves only after onended, and revokes the object URL', async () => {
    const { p, urls, FakeAudio } = rig()
    const states = []; p.setOnState((s) => states.push(s))
    let resolved = false
    const run = p.speak('నమస్కారం').then(() => { resolved = true })
    await new Promise((r) => setTimeout(r, 5))
    expect(resolved).toBe(false)                 // not "success" before the audio has finished
    expect(FakeAudio.last.src).toBe('blob:0')
    FakeAudio.last.onended()
    await run
    expect(resolved).toBe(true)
    expect(states).toEqual(['loading', 'playing'])
    expect(urls.revoked).toEqual(['blob:0'])
  })
  it('rejects non-audio content type', async () => {
    const { p } = rig({ type: 'application/json' })
    await expect(p.speak('x')).rejects.toMatchObject({ code: 'content-type' })
  })
  it('rejects empty audio', async () => {
    const { p } = rig({ size: 0 })
    await expect(p.speak('x')).rejects.toMatchObject({ code: 'empty' })
  })
  it('surfaces HTTP errors with the server reason', async () => {
    const { p } = rig({ status: 502 })
    await expect(p.speak('x')).rejects.toThrow(/502.*no_credits/)
  })
  it('reports autoplay blocking distinctly and revokes the URL', async () => {
    const { p, urls } = rig({ playImpl: () => Promise.reject(Object.assign(new Error('x'), { name: 'NotAllowedError' })) })
    await expect(p.speak('x')).rejects.toMatchObject({ code: 'autoplay' })
    expect(urls.revoked).toHaveLength(1)
  })
  it('reports undecodable audio', async () => {
    const { p, FakeAudio } = rig({ playImpl: () => new Promise(() => {}) })
    const run = p.speak('x'); await new Promise((r) => setTimeout(r, 5))
    FakeAudio.last.onerror()
    await expect(run).rejects.toMatchObject({ code: 'decode' })
  })
  it('network failure is a rejection, never success', async () => {
    const p = createServerProvider(async () => { throw new Error('down') }, 'http://x', { Audio: class {}, URL: {} })
    await expect(p.speak('x')).rejects.toBeInstanceOf(VoiceError)
  })
  it('a new utterance stops the previous one (no overlap) and Stop cancels playback', async () => {
    const { p, FakeAudio, urls } = rig({ playImpl: () => new Promise(() => {}) })
    const first = p.speak('one'); await new Promise((r) => setTimeout(r, 5))
    const a = FakeAudio.last
    const second = p.speak('two'); await new Promise((r) => setTimeout(r, 5))
    await first                                  // first was cancelled -> settled
    expect(urls.revoked).toContain('blob:0')         // first utterance's temp URL released when superseded
    expect(FakeAudio.last).toBe(a)                   // one shared <audio> element: two voices can never overlap
    p.cancel(); await second
    expect(FakeAudio.last.paused).toBe(true)
    expect(urls.revoked.length).toBe(urls.created.length) // every temporary URL released
  })
  it('unlock plays a silent clip inside a tap and reports whether the browser allowed it', async () => {
    const ok = rig().p
    expect(await ok.unlock()).toBe(true)
    const blocked = rig({ playImpl: () => Promise.reject(new Error('blocked')) }).p
    expect(await blocked.unlock()).toBe(false)
  })
})
