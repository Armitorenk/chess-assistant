import type { GameAnalysis, StoredGame } from './types'

/** Small IndexedDB wrapper: imported games + analysis cache. */
const DB = 'satranc-analiz' // kept from the first version so existing imports and cached analyses survive
const STORES = ['games', 'analyses'] as const
type Store = (typeof STORES)[number]

let dbp: Promise<IDBDatabase> | null = null
function db(): Promise<IDBDatabase> {
  dbp ??= new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => STORES.forEach((s) => req.result.createObjectStore(s))
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
  return dbp
}

async function tx<T>(store: Store, mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const d = await db()
  return new Promise((resolve, reject) => {
    const r = fn(d.transaction(store, mode).objectStore(store))
    r.onsuccess = () => resolve(r.result)
    r.onerror = () => reject(r.error)
  })
}

export const storage = {
  listGames: () => tx<StoredGame[]>('games', 'readonly', (s) => s.getAll() as IDBRequest<StoredGame[]>),
  saveGame: (g: StoredGame) => tx('games', 'readwrite', (s) => s.put(g, g.id)),
  deleteGame: (id: string) => tx('games', 'readwrite', (s) => s.delete(id)),
  getAnalysis: (id: string, depth: number) =>
    tx<GameAnalysis | undefined>('analyses', 'readonly', (s) => s.get(`${id}@${depth}`)),
  saveAnalysis: (a: GameAnalysis) => tx('analyses', 'readwrite', (s) => s.put(a, `${a.id}@${a.depth}`)),
  /** Deletes a game's cached analyses at every depth. */
  deleteAnalyses: async (id: string) => {
    const keys = await tx<IDBValidKey[]>('analyses', 'readonly', (s) => s.getAllKeys())
    for (const k of keys) if (String(k).startsWith(`${id}@`)) await tx('analyses', 'readwrite', (s) => s.delete(k))
  },
  analyzedKeys: () => tx<IDBValidKey[]>('analyses', 'readonly', (s) => s.getAllKeys()),
}
