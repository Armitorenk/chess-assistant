import { useRef } from 'react'
import { CLASS_META, type AnalyzedMove, type EngineLine } from '../lib/types'
import { formatEval, whiteWin } from '../lib/winprob'

const MARKED = new Set(['brilliant', 'great', 'blunder', 'mistake', 'miss'])

/** Advantage graph of the whole game. Click to jump to a move; markers on key moments. */
export function EvalGraph({
  evals, moves, ply, onSelect,
}: { evals: EngineLine[]; moves: AnalyzedMove[]; ply: number; onSelect: (ply: number) => void }) {
  const ref = useRef<SVGSVGElement>(null)
  const W = 600, H = 110
  const n = Math.max(1, evals.length - 1)
  const pts = evals.map((e, i) => [(i / n) * W, H - (whiteWin(e) / 100) * H] as const)
  const area = `M0,${H} ` + pts.map(([x, y]) => `L${x.toFixed(1)},${y.toFixed(1)}`).join(' ') + ` L${W},${H} Z`

  const pick = (clientX: number) => {
    const r = ref.current!.getBoundingClientRect()
    const i = Math.round(((clientX - r.left) / r.width) * n)
    onSelect(Math.max(0, Math.min(n, i)))
  }

  return (
    <div className="relative">
      <svg
        ref={ref}
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        className="block w-full h-28 rounded-md bg-[#403D39] cursor-pointer"
        onClick={(e) => pick(e.clientX)}
        onMouseMove={(e) => e.buttons === 1 && pick(e.clientX)}
      >
        <path d={area} fill="#F0F0F0" />
        <line x1="0" x2={W} y1={H / 2} y2={H / 2} stroke="#888" strokeWidth="1" strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />
        <line x1={(ply / n) * W} x2={(ply / n) * W} y1="0" y2={H} stroke="#81B64C" strokeWidth="2" vectorEffect="non-scaling-stroke" />
      </svg>
      {/* Markers live outside the SVG so preserveAspectRatio=none does not squash them */}
      {moves.map((m) =>
        MARKED.has(m.classification) ? (
          <button
            key={m.ply}
            title={`${Math.ceil(m.ply / 2)}${m.color === 'w' ? '.' : '...'} ${m.san} — ${CLASS_META[m.classification].label} (${formatEval(m.evalAfter)})`}
            onClick={() => onSelect(m.ply)}
            className="absolute w-2.5 h-2.5 rounded-full ring-1 ring-black/40 -translate-x-1/2 -translate-y-1/2 hover:scale-150 transition-transform"
            style={{
              left: `${(m.ply / n) * 100}%`,
              top: `${(1 - whiteWin(m.evalAfter) / 100) * 100}%`,
              background: CLASS_META[m.classification].color,
            }}
          />
        ) : null,
      )}
    </div>
  )
}
