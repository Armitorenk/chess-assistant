import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { gameId, parsePgn } from '../lib/analyze'
import { storage } from '../lib/storage'
import type { StoredGame } from '../lib/types'

export const DEPTHS = [
  { label: 'Hızlı', depth: 12 },
  { label: 'Normal', depth: 16 },
  { label: 'Derin', depth: 20 },
]

interface Row extends StoredGame {
  headers: Record<string, string>
  plies: number
  analyzed: boolean
}

/** Çok oyunlu PGN dosyalarını tek tek oyunlara böler. */
function splitPgn(text: string): string[] {
  return text
    .replace(/\r/g, '')
    .split(/\n\s*\n(?=\[Event )/)
    .map((s) => s.trim())
    .filter(Boolean)
}

export function Library({ onOpen }: { onOpen: (pgn: string, depth: number) => void }) {
  const [rows, setRows] = useState<Row[]>([])
  const [depth, setDepth] = useState(() => Number(localStorage.getItem('depth') ?? 16))
  const [paste, setPaste] = useState('')
  const [error, setError] = useState('')
  const [drag, setDrag] = useState(false)

  const load = async () => {
    const out: StoredGame[] = []
    try {
      const files: { file: string; mtime: number; pgn: string }[] = await fetch('/api/games').then((r) => r.json())
      for (const f of files) {
        for (const pgn of splitPgn(f.pgn)) out.push({ id: '', pgn, source: 'asistan', file: f.file, addedAt: f.mtime })
      }
    } catch {
      /* sunucu API'si yoksa (statik yayın) sadece içe aktarılanlar listelenir */
    }
    out.push(...(await storage.listGames()))
    const keys = new Set((await storage.analyzedKeys()).map(String))
    const seen = new Set<string>()
    const list: Row[] = []
    for (const g of out) {
      try {
        const p = parsePgn(g.pgn)
        const id = g.id || gameId(g.pgn)
        if (seen.has(id)) continue
        seen.add(id)
        list.push({ ...g, id, headers: p.headers, plies: p.moves.length, analyzed: keys.has(`${id}@${depth}`) })
      } catch {
        /* bozuk PGN'i atla */
      }
    }
    list.sort((a, b) => b.addedAt - a.addedAt)
    setRows(list)
  }

  useEffect(() => {
    load()
    localStorage.setItem('depth', String(depth))
  }, [depth]) // eslint-disable-line react-hooks/exhaustive-deps

  const importText = async (text: string) => {
    setError('')
    let ok = 0
    for (const pgn of splitPgn(text)) {
      try {
        if (parsePgn(pgn).moves.length === 0) throw new Error()
        await storage.saveGame({ id: gameId(pgn), pgn, source: 'import', addedAt: Date.now() })
        ok++
      } catch {
        /* geçersiz */
      }
    }
    if (!ok) setError('Geçerli bir PGN bulunamadı.')
    setPaste('')
    load()
  }

  /** Oyunu (dosyasını ya da içe aktarılan kaydı) ve analiz önbelleğini siler. */
  const remove = async (g: Row) => {
    const who = `${g.headers.White ?? '?'} vs ${g.headers.Black ?? '?'}`
    if (!window.confirm(`Bu oyun kalıcı olarak silinsin mi?\n\n${who} · ${g.headers.Date ?? ''}`)) return
    if (g.source === 'asistan' && g.file) {
      const r = await fetch(`/api/games/${encodeURIComponent(g.file)}`, { method: 'DELETE' })
      if (!r.ok) return setError('Dosya silinemedi.')
    } else {
      await storage.deleteGame(g.id)
    }
    await storage.deleteAnalyses(g.id)
    load()
  }

  const deleteAll = async () => {
    if (!rows.length || !window.confirm(`${rows.length} oyunun TAMAMI kalıcı olarak silinsin mi?`)) return
    for (const g of rows) {
      if (g.source === 'asistan' && g.file) await fetch(`/api/games/${encodeURIComponent(g.file)}`, { method: 'DELETE' })
      else await storage.deleteGame(g.id)
      await storage.deleteAnalyses(g.id)
    }
    load()
  }

  const importFiles = async (files: FileList | null) => {
    if (!files) return
    for (const f of Array.from(files)) await importText(await f.text())
  }

  return (
    <div
      className="max-w-3xl mx-auto p-6 flex flex-col gap-5"
      onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); importFiles(e.dataTransfer.files) }}
    >
      <header className="flex items-end justify-between">
        <div>
          <h1 className="text-3xl font-black text-white">Oyunlarım</h1>
          <p className="text-neutral-400 text-sm">Kaydedilen oyunları seç, Stockfish analiz etsin ve hamle hamle incele.</p>
        </div>
        <div className="flex rounded-lg overflow-hidden ring-1 ring-white/10" title="Analiz derinliği">
          {DEPTHS.map((d) => (
            <button
              key={d.depth}
              onClick={() => setDepth(d.depth)}
              className={`px-3 py-1.5 text-sm font-semibold ${depth === d.depth ? 'bg-[#81B64C] text-white' : 'bg-white/5 text-neutral-300 hover:bg-white/10'}`}
            >
              {d.label}
            </button>
          ))}
        </div>
      </header>

      <div className={`rounded-xl border-2 border-dashed p-4 transition ${drag ? 'border-[#81B64C] bg-[#81B64C]/10' : 'border-white/10'}`}>
        <textarea
          value={paste}
          onChange={(e) => setPaste(e.target.value)}
          placeholder="PGN yapıştır ya da .pgn dosyasını buraya sürükle…"
          className="w-full h-20 bg-transparent text-sm text-neutral-200 outline-none resize-none placeholder:text-neutral-500"
        />
        <div className="flex gap-2 items-center">
          <button
            disabled={!paste.trim()}
            onClick={() => importText(paste)}
            className="px-3 py-1.5 rounded-md bg-[#81B64C] disabled:opacity-30 text-white text-sm font-semibold"
          >
            Ekle
          </button>
          <label className="px-3 py-1.5 rounded-md bg-white/10 hover:bg-white/20 text-neutral-200 text-sm font-semibold cursor-pointer">
            Dosya seç
            <input type="file" accept=".pgn,.txt" multiple hidden onChange={(e) => importFiles(e.target.files)} />
          </label>
          {error && <span className="text-red-400 text-sm">{error}</span>}
        </div>
      </div>

      {rows.length === 0 && (
        <p className="text-neutral-500 text-center py-10">
          Henüz oyun yok. Asistanla bir oyun oynadığında otomatik olarak <code className="text-neutral-300">oyunlar/</code> klasörüne kaydedilir ve burada görünür.
        </p>
      )}

      {rows.length > 0 && (
        <div className="flex justify-between items-center text-xs text-neutral-500 -mb-2">
          <span>{rows.length} oyun</span>
          <button onClick={deleteAll} className="hover:text-red-400">Tümünü sil</button>
        </div>
      )}

      <div className="flex flex-col gap-2">
        {rows.map((g, i) => (
          <motion.div
            key={g.id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: Math.min(i * 0.03, 0.3) }}
            className="group flex items-center gap-4 rounded-xl bg-[#262421] hover:bg-[#2f2c28] p-3 transition"
          >
            <div className="flex flex-col items-center w-14 shrink-0">
              <span className="text-lg font-black text-white">{g.headers.Result ?? '*'}</span>
              <span className="text-[10px] text-neutral-500">{Math.ceil(g.plies / 2)} hamle</span>
            </div>
            <div className="flex-1 min-w-0">
              <div className="font-semibold text-neutral-100 truncate">
                ⚪ {g.headers.White ?? '?'} <span className="text-neutral-500">vs</span> ⚫ {g.headers.Black ?? '?'}
              </div>
              <div className="text-xs text-neutral-500 truncate">
                {g.headers.Date ?? ''} · {g.headers.Event ?? ''} · {g.source === 'asistan' ? `📁 ${g.file}` : '📋 içe aktarıldı'}
              </div>
            </div>
            {g.analyzed && <span className="text-xs text-[#81B64C] font-semibold">✓ analiz hazır</span>}
            <button
              onClick={() => remove(g)}
              className="opacity-40 group-hover:opacity-100 text-neutral-400 hover:text-red-400 text-lg px-1 transition"
              title="Oyunu sil"
            >
              🗑
            </button>
            <button
              onClick={() => onOpen(g.pgn, depth)}
              className="px-4 py-2 rounded-lg bg-[#81B64C] hover:bg-[#95c95f] text-white font-bold text-sm"
            >
              {g.analyzed ? 'İncele' : 'Analiz Et'}
            </button>
          </motion.div>
        ))}
      </div>
    </div>
  )
}
