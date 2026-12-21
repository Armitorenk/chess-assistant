import type { EngineLine } from './types'

/**
 * Stockfish 19 (lite, tek iş parçacıklı WASM) — kendi Web Worker'ında çalışır,
 * böylece analiz sırasında arayüz donmaz. UCI komutları sıraya alınır.
 */
export class Engine {
  private worker: Worker
  private listeners = new Set<(line: string) => void>()
  private queue: Promise<unknown> = Promise.resolve()
  private ready: Promise<void>

  constructor(url = '/engine/stockfish-19-lite-single.js') {
    this.worker = new Worker(url)
    this.worker.onmessage = (e: MessageEvent<string>) => {
      const line = typeof e.data === 'string' ? e.data : String(e.data)
      this.listeners.forEach((l) => l(line))
    }
    this.ready = this.waitFor('uci', (l) => l === 'uciok').then(() =>
      this.waitFor('isready', (l) => l === 'readyok'),
    )
  }

  private send(cmd: string) {
    this.worker.postMessage(cmd)
  }

  private waitFor(cmd: string, done: (line: string) => boolean, onLine?: (l: string) => void) {
    return new Promise<void>((resolve) => {
      const l = (line: string) => {
        onLine?.(line)
        if (done(line)) {
          this.listeners.delete(l)
          resolve()
        }
      }
      this.listeners.add(l)
      this.send(cmd)
    })
  }

  /** Pozisyonu analiz eder; skorlar BEYAZ perspektifine çevrilmiş olarak döner. */
  analyse(fen: string, depth: number, multipv = 2): Promise<EngineLine[]> {
    const job = this.queue.then(async () => {
      await this.ready
      const whiteToMove = fen.split(' ')[1] === 'w'
      const lines = new Map<number, EngineLine>()
      this.send(`setoption name MultiPV value ${multipv}`)
      this.send(`position fen ${fen}`)
      await this.waitFor(
        `go depth ${depth}`,
        (l) => l.startsWith('bestmove'),
        (l) => {
          if (!l.startsWith('info') || !l.includes(' pv ') || l.includes('bound')) return
          const t = l.split(' ')
          const get = (k: string) => t[t.indexOf(k) + 1]
          const idx = t.includes('multipv') ? Number(get('multipv')) : 1
          const sign = whiteToMove ? 1 : -1
          const scoreType = get('score')
          const val = Number(t[t.indexOf('score') + 2])
          lines.set(idx, {
            cp: scoreType === 'cp' ? val * sign : null,
            mate: scoreType === 'mate' ? val * sign : null,
            pv: t.slice(t.indexOf('pv') + 1),
            depth: Number(get('depth')),
          })
        },
      )
      return [...lines.entries()].sort((a, b) => a[0] - b[0]).map((e) => e[1])
    })
    this.queue = job.catch(() => undefined)
    return job
  }

  terminate() {
    this.worker.terminate()
  }
}
