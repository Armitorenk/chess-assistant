import type { MoveClass } from './types'

/** Ses dosyası gerektirmeyen, WebAudio ile sentezlenmiş kısa efektler. */
let ctx: AudioContext | null = null
let enabled = localStorage.getItem('sfx') !== 'off'

export const sfx = {
  get enabled() {
    return enabled
  },
  set enabled(v: boolean) {
    enabled = v
    localStorage.setItem('sfx', v ? 'on' : 'off')
  },
}

function tone(freq: number, start: number, dur: number, type: OscillatorType = 'sine', vol = 0.15) {
  ctx ??= new AudioContext()
  const t = ctx.currentTime + start
  const o = ctx.createOscillator()
  const g = ctx.createGain()
  o.type = type
  o.frequency.setValueAtTime(freq, t)
  g.gain.setValueAtTime(0, t)
  g.gain.linearRampToValueAtTime(vol, t + 0.01)
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur)
  o.connect(g).connect(ctx.destination)
  o.start(t)
  o.stop(t + dur + 0.05)
}

function noise(dur: number, vol = 0.25) {
  ctx ??= new AudioContext()
  const len = Math.floor(ctx.sampleRate * dur)
  const buf = ctx.createBuffer(1, len, ctx.sampleRate)
  const d = buf.getChannelData(0)
  for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / len) ** 4
  const src = ctx.createBufferSource()
  const g = ctx.createGain()
  const f = ctx.createBiquadFilter()
  f.type = 'bandpass'
  f.frequency.value = 1800
  g.gain.value = vol
  src.buffer = buf
  src.connect(f).connect(g).connect(ctx.destination)
  src.start()
}

export function playMoveSound(opts: { capture: boolean; check: boolean; cls?: MoveClass }) {
  if (!enabled) return
  if (opts.capture) {
    noise(0.09, 0.35)
    noise(0.05, 0.2)
  } else noise(0.06, 0.25)
  if (opts.check) tone(880, 0.02, 0.18, 'triangle', 0.08)
  switch (opts.cls) {
    case 'brilliant':
      ;[784, 988, 1175, 1568].forEach((f, i) => tone(f, 0.08 + i * 0.07, 0.35, 'sine', 0.09))
      break
    case 'great':
      ;[659, 988].forEach((f, i) => tone(f, 0.08 + i * 0.08, 0.3, 'sine', 0.09))
      break
    case 'blunder':
      tone(196, 0.08, 0.35, 'sawtooth', 0.05)
      tone(185, 0.1, 0.35, 'sawtooth', 0.05)
      break
  }
}

export function playSuccess() {
  if (!enabled) return
  ;[523, 659, 784, 1047].forEach((f, i) => tone(f, i * 0.08, 0.3, 'triangle', 0.08))
}

export function playFail() {
  if (!enabled) return
  tone(220, 0, 0.2, 'square', 0.04)
}
