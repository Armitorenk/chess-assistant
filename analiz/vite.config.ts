import { defineConfig, type Plugin, type Connect } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import fs from 'node:fs'
import path from 'node:path'

// Python asistanının oyunları kaydettiği klasör: ../oyunlar/*.pgn
const GAMES_DIR = path.resolve(import.meta.dirname, '..', 'oyunlar')

const gamesApi: Connect.NextHandleFunction = (req, res, next) => {
  if (!req.url?.startsWith('/api/games')) return next()
  res.setHeader('Content-Type', 'application/json; charset=utf-8')

  // DELETE /api/games/<dosya.pgn> — kaydedilmiş bir oyunu siler
  if (req.method === 'DELETE') {
    const name = decodeURIComponent(req.url.slice('/api/games/'.length).split('?')[0])
    // sadece oyunlar/ klasöründeki düz .pgn dosyaları (../ gibi yol oyunlarına izin yok)
    if (!name || name !== path.basename(name) || !name.toLowerCase().endsWith('.pgn')) {
      res.statusCode = 400
      return res.end('{"ok":false}')
    }
    const full = path.join(GAMES_DIR, name)
    if (fs.existsSync(full)) fs.unlinkSync(full)
    return res.end('{"ok":true}')
  }

  if (!fs.existsSync(GAMES_DIR)) return res.end('[]')
  const files = fs
    .readdirSync(GAMES_DIR)
    .filter((f) => f.toLowerCase().endsWith('.pgn'))
    .map((f) => {
      const full = path.join(GAMES_DIR, f)
      return { file: f, mtime: fs.statSync(full).mtimeMs, pgn: fs.readFileSync(full, 'utf-8') }
    })
    .sort((a, b) => b.mtime - a.mtime)
  res.end(JSON.stringify(files))
}

function savedGames(): Plugin {
  return {
    name: 'saved-games',
    configureServer: (s) => void s.middlewares.use(gamesApi),
    configurePreviewServer: (s) => void s.middlewares.use(gamesApi),
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), savedGames()],
})
