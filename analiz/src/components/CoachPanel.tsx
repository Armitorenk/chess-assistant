import { AnimatePresence, motion } from 'framer-motion'
import { CLASS_META, type AnalyzedMove } from '../lib/types'
import { formatEval } from '../lib/winprob'
import { Rich } from './Rich'

export const RETRYABLE = new Set(['inaccuracy', 'mistake', 'miss', 'blunder'])

export type Mode =
  | { kind: 'review' }
  | { kind: 'retry'; attempts: number; solved: boolean; message: string }
  | { kind: 'pv'; line: 'best' | 'played'; idx: number; total: number; sans: string[] }

interface Props {
  move?: AnalyzedMove
  mode: Mode
  onRetry: () => void
  onShowLine: (line: 'best' | 'played') => void
  onPvStep: (d: number) => void
  onExit: () => void
}

/** "Koç" baloncuğu: hamle kalitesi, yorum ve eğitici modların düğmeleri. */
export function CoachPanel({ move, mode, onRetry, onShowLine, onPvStep, onExit }: Props) {
  if (!move) {
    return (
      <Bubble>
        <p className="text-neutral-300">Başlangıç pozisyonu. İlerlemek için <Kbd>→</Kbd> tuşunu kullan.</p>
      </Bubble>
    )
  }
  const meta = CLASS_META[move.classification]
  const moveNo = `${Math.ceil(move.ply / 2)}${move.color === 'w' ? '.' : '...'}`

  if (mode.kind === 'retry') {
    return (
      <Bubble color={mode.solved ? '#96BC4B' : '#5C8BB0'}>
        <div className="font-bold text-white mb-1">{mode.solved ? '🎉 Doğru!' : '🎯 Hatanı Düzelt'}</div>
        <p className="text-neutral-300 text-sm">
          <Rich text={mode.message} />
        </p>
        <div className="flex gap-2 mt-3">
          {!mode.solved && mode.attempts >= 2 && (
            <SmallBtn onClick={() => onShowLine('best')}>Çözümü göster</SmallBtn>
          )}
          <SmallBtn onClick={onExit}>{mode.solved ? 'Devam et' : 'Vazgeç'}</SmallBtn>
        </div>
      </Bubble>
    )
  }

  if (mode.kind === 'pv') {
    return (
      <Bubble color="#5C8BB0">
        <div className="font-bold text-white mb-1">
          {mode.line === 'best' ? '🧭 Doğru devam' : '🔍 Neden kötüydü?'}
        </div>
        <div className="flex flex-wrap gap-1 text-sm mb-3">
          {mode.sans.map((s, i) => (
            <span key={i} className={`px-1.5 rounded ${i === mode.idx - 1 ? 'bg-sky-500 text-white' : 'text-neutral-300'}`}>
              {s}
            </span>
          ))}
        </div>
        <div className="flex gap-2">
          <SmallBtn onClick={() => onPvStep(-1)} disabled={mode.idx === 0}>◀</SmallBtn>
          <SmallBtn onClick={() => onPvStep(1)} disabled={mode.idx >= mode.total}>▶</SmallBtn>
          <SmallBtn onClick={onExit}>Çık</SmallBtn>
        </div>
      </Bubble>
    )
  }

  const bad = RETRYABLE.has(move.classification)
  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={move.ply}
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -6 }}
        transition={{ duration: 0.18 }}
      >
        <Bubble color={meta.color}>
          <div className="flex items-center gap-2 mb-1.5">
            <motion.span
              initial={{ scale: 0 }}
              animate={{ scale: 1 }}
              transition={{ type: 'spring', stiffness: 500, damping: 15 }}
              className="inline-flex items-center justify-center w-7 h-7 rounded-full text-white text-xs font-black shadow"
              style={{ background: meta.color }}
            >
              {meta.symbol}
            </motion.span>
            <span className="font-bold text-white">
              {moveNo} {move.san}
            </span>
            <span className="font-semibold" style={{ color: meta.color }}>{meta.label}</span>
            <span className="ml-auto text-xs font-mono px-1.5 py-0.5 rounded bg-black/30 text-neutral-200">
              {formatEval(move.evalAfter)}
            </span>
          </div>
          <p className="text-neutral-300 text-sm leading-relaxed">
            <Rich text={move.comment} />
          </p>
          {move.bestPvSan.length > 0 && move.classification !== 'book' && move.classification !== 'forced' && (
            <p className="text-xs text-neutral-500 mt-2">
              En iyi çizgi: <span className="text-neutral-400">{move.bestPvSan.join(' ')}</span>
            </p>
          )}
          <div className="flex flex-wrap gap-2 mt-3">
            {bad && <SmallBtn primary onClick={onRetry}>↻ Hatanı Düzelt</SmallBtn>}
            {bad && <SmallBtn onClick={() => onShowLine('played')}>Neden kötü?</SmallBtn>}
            {move.classification !== 'book' && move.bestPv.length > 1 && (
              <SmallBtn onClick={() => onShowLine('best')}>Devam yolunu göster</SmallBtn>
            )}
          </div>
        </Bubble>
      </motion.div>
    </AnimatePresence>
  )
}

function Bubble({ children, color = '#555' }: { children: React.ReactNode; color?: string }) {
  return (
    <div className="rounded-xl bg-[#2B2926] p-3.5 border-l-4 shadow-lg" style={{ borderColor: color }}>
      {children}
    </div>
  )
}

function SmallBtn({
  children, onClick, primary, disabled,
}: { children: React.ReactNode; onClick: () => void; primary?: boolean; disabled?: boolean }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`px-3 py-1.5 rounded-md text-sm font-semibold transition disabled:opacity-30 ${
        primary ? 'bg-[#81B64C] hover:bg-[#95c95f] text-white' : 'bg-white/10 hover:bg-white/20 text-neutral-200'
      }`}
    >
      {children}
    </button>
  )
}

export function Kbd({ children }: { children: React.ReactNode }) {
  return <kbd className="px-1.5 py-0.5 rounded bg-white/10 text-xs font-mono">{children}</kbd>
}
