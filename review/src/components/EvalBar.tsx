import type { EngineLine } from '../lib/types'
import { formatEval, whiteWin } from '../lib/winprob'

/** Vertical evaluation bar left of the board (smooth CSS transition). */
export function EvalBar({ evaluation, orientation }: { evaluation?: EngineLine; orientation: 'w' | 'b' }) {
  const white = evaluation ? whiteWin(evaluation) : 50
  const whiteAhead = white >= 50
  const text = evaluation ? formatEval(evaluation).replace('+', '') : '0.0'
  // Height of the white part; the bar flips when the board is shown from Black's side.
  const whiteOnBottom = orientation === 'w'
  return (
    <div className="relative w-7 h-full rounded-sm overflow-hidden bg-[#403D39] shadow-inner shrink-0">
      <div
        className="absolute left-0 right-0 bg-[#F0F0F0] transition-[height] duration-700 ease-out"
        style={{ height: `${white}%`, [whiteOnBottom ? 'bottom' : 'top']: 0 }}
      />
      <div className="absolute left-0 right-0 top-1/2 h-px bg-red-500/40" />
      <span
        className="absolute left-0 right-0 text-center text-[10px] font-bold"
        style={{
          [whiteAhead === whiteOnBottom ? 'bottom' : 'top']: 4,
          color: whiteAhead ? '#403D39' : '#F0F0F0',
        }}
      >
        {text}
      </span>
    </div>
  )
}
