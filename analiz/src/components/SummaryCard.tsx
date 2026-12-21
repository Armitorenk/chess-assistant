import { motion } from 'framer-motion'
import { CLASS_META, SUMMARY_ORDER, type GameAnalysis } from '../lib/types'

/** Analiz bitince gösterilen özet: doğruluk, tahmini performans, kategori sayıları. */
export function SummaryCard({ analysis, onStart }: { analysis: GameAnalysis; onStart: () => void }) {
  const { white, black, headers } = analysis
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      className="flex flex-col gap-4"
    >
      <div className="text-center">
        <div className="text-xs uppercase tracking-widest text-neutral-400">Oyun İncelemesi</div>
        <div className="text-neutral-300 text-sm mt-1">
          {headers.Event ?? 'Oyun'} · {headers.Date ?? ''} · <b>{headers.Result ?? '*'}</b>
        </div>
      </div>

      <div className="grid grid-cols-[1fr_auto_1fr] gap-x-3 gap-y-2 items-center">
        <PlayerHead name={white.name} color="w" />
        <span />
        <PlayerHead name={black.name} color="b" />

        <Big value={`${white.accuracy.toFixed(1)}`} light />
        <span className="text-xs text-neutral-400 text-center">Doğruluk</span>
        <Big value={`${black.accuracy.toFixed(1)}`} />

        <span className="text-center text-lg font-bold text-neutral-100">{white.estElo}</span>
        <span className="text-xs text-neutral-400 text-center">Performans<br />(tahmini)</span>
        <span className="text-center text-lg font-bold text-neutral-100">{black.estElo}</span>
      </div>

      <div className="rounded-lg bg-black/20 p-2">
        {SUMMARY_ORDER.map((c, i) => (
          <motion.div
            key={c}
            initial={{ opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.05 * i }}
            className="grid grid-cols-[1fr_auto_1fr] items-center py-1 text-sm"
          >
            <span className="text-right pr-6 font-bold" style={{ color: CLASS_META[c].color }}>{white.counts[c]}</span>
            <span className="flex items-center gap-2 w-36">
              <span
                className="inline-flex items-center justify-center w-5 h-5 rounded-full text-[9px] text-white font-black"
                style={{ background: CLASS_META[c].color }}
              >
                {CLASS_META[c].symbol}
              </span>
              <span className="text-neutral-200">{CLASS_META[c].label}</span>
            </span>
            <span className="pl-6 font-bold" style={{ color: CLASS_META[c].color }}>{black.counts[c]}</span>
          </motion.div>
        ))}
      </div>

      <button
        onClick={onStart}
        className="w-full py-3 rounded-lg bg-[#81B64C] hover:bg-[#95c95f] text-white font-bold text-lg shadow-[0_4px_0_#537a2f] active:translate-y-0.5 active:shadow-[0_2px_0_#537a2f] transition"
      >
        İncelemeye Başla
      </button>
    </motion.div>
  )
}

function PlayerHead({ name, color }: { name: string; color: 'w' | 'b' }) {
  return (
    <div className="flex flex-col items-center gap-1">
      <div className={`w-10 h-10 rounded-md flex items-center justify-center ${color === 'w' ? 'bg-neutral-100' : 'bg-neutral-800 ring-1 ring-white/20'}`}>
        <img src={`/piece/${color}K.svg`} className="w-8 h-8" alt="" />
      </div>
      <span className="text-sm font-semibold text-neutral-200 truncate max-w-28">{name}</span>
    </div>
  )
}

function Big({ value, light }: { value: string; light?: boolean }) {
  return (
    <div className={`text-center text-2xl font-black rounded-md py-1.5 ${light ? 'bg-neutral-100 text-neutral-900' : 'bg-neutral-800 text-white ring-1 ring-white/10'}`}>
      {value}
    </div>
  )
}
