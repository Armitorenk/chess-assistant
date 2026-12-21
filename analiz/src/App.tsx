import { useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { Library } from './components/Library'
import { Review } from './components/Review'
import { analyzeGame, gameId } from './lib/analyze'
import { storage } from './lib/storage'
import type { GameAnalysis } from './lib/types'

type View =
  | { kind: 'library' }
  | { kind: 'analyzing'; done: number; total: number }
  | { kind: 'review'; analysis: GameAnalysis }
  | { kind: 'error'; message: string }

export default function App() {
  const [view, setView] = useState<View>({ kind: 'library' })
  const abort = useRef<AbortController | null>(null)

  const open = async (pgn: string, depth: number) => {
    const cached = await storage.getAnalysis(gameId(pgn), depth)
    if (cached) return setView({ kind: 'review', analysis: cached })
    abort.current = new AbortController()
    setView({ kind: 'analyzing', done: 0, total: 1 })
    try {
      const a = await analyzeGame(pgn, depth, (done, total) => setView({ kind: 'analyzing', done, total }), abort.current.signal)
      await storage.saveAnalysis(a)
      setView({ kind: 'review', analysis: a })
    } catch (e) {
      if ((e as Error).name === 'AbortError') setView({ kind: 'library' })
      else setView({ kind: 'error', message: String(e) })
    }
  }

  if (view.kind === 'review') return <Review analysis={view.analysis} onBack={() => setView({ kind: 'library' })} />

  if (view.kind === 'analyzing') {
    const pct = Math.round((view.done / view.total) * 100)
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-5">
        <motion.img
          src="/piece/wN.svg"
          className="w-20 h-20"
          animate={{ rotate: [0, -10, 10, 0], y: [0, -6, 0] }}
          transition={{ repeat: Infinity, duration: 1.4 }}
        />
        <div className="text-white font-bold text-xl">Stockfish analiz ediyor…</div>
        <div className="w-80 h-3 rounded-full bg-white/10 overflow-hidden">
          <motion.div className="h-full bg-[#81B64C]" animate={{ width: `${pct}%` }} transition={{ ease: 'easeOut' }} />
        </div>
        <div className="text-neutral-400 text-sm">
          Pozisyon {view.done} / {view.total} · %{pct}
        </div>
        <button onClick={() => abort.current?.abort()} className="text-neutral-500 hover:text-neutral-200 text-sm">
          İptal
        </button>
      </div>
    )
  }

  if (view.kind === 'error') {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 text-center p-6">
        <div className="text-red-400 font-bold">Analiz başarısız oldu</div>
        <pre className="text-neutral-400 text-xs max-w-xl whitespace-pre-wrap">{view.message}</pre>
        <button onClick={() => setView({ kind: 'library' })} className="px-4 py-2 rounded-lg bg-white/10 text-white">
          Geri dön
        </button>
      </div>
    )
  }

  return <Library onOpen={open} />
}
