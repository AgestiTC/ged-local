/**
 * IndexedSourcesSummary — Récap des dossiers RÉELLEMENT indexés, par source
 * =========================================================================
 * Remplace l'ancienne section « Indexations actives » (qui ne montrait que les
 * dossiers surveillés auto-scan). Ici on liste, pour chaque source, sa racine +
 * le nombre de documents indexés, avec un bouton « Gérer » qui ouvre l'arbre
 * (cases à cocher + retirer de l'index) — sans avoir à passer par « Indexés ».
 */
import { useCallback, useEffect, useState } from 'react'
import { Database, FolderOpen, Settings2, Loader2, RefreshCw, Cloud, HardDrive } from 'lucide-react'
import { sourcesApi, type ProgressionSource, type Source } from '../../api'
import IndexedFolders from './IndexedFolders'
import { usePolling } from '../../hooks/usePolling'

interface Summary { racine: string; nb: number }

/** Libellé de la barre d'indexation. Un parcours SMB indexe AU FIL de l'énumération : tant que
 *  le total n'est pas connu, on dit ce qui est trouvé et déjà traité plutôt qu'un « … » muet. */
export function libelleProgression(p: ProgressionSource): string {
  if (p.phase === 'attente') return 'En file d’attente…'
  if (p.phase === 'enumeration') {
    const trouves = p.trouves ?? 0
    return trouves > 0
      ? `Parcours en cours — ${p.traites_en_parcours ?? 0} traité(s) sur ${trouves} trouvé(s)`
      : 'Énumération des fichiers…'
  }
  const fait = p.total > 0 ? Math.min(p.fait, p.total) : p.fait
  return `Indexation : ${fait} / ${p.total}`
}

export default function IndexedSourcesSummary() {
  const [sources, setSources] = useState<Source[]>([])
  const [summ, setSumm] = useState<Record<string, Summary | null>>({})
  const [loading, setLoading] = useState(true)
  const [manage, setManage] = useState<Source | null>(null)
  type Prog = ProgressionSource & { pct?: number }
  const [prog, setProg] = useState<Record<string, Prog>>({})

  const chargerSource = useCallback(async (s: Source): Promise<Summary | null> => {
    try {
      const t = await sourcesApi.indexed(s.id)
      return { racine: t.racine, nb: t.nb_documents }
    } catch { return null }
  }, [])

  const chargerTout = useCallback(async () => {
    setLoading(true)
    try {
      const srcs = await sourcesApi.list()
      setSources(srcs)
      const entries = await Promise.all(srcs.map(async s => [s.id, await chargerSource(s)] as const))
      setSumm(Object.fromEntries(entries))
    } catch { /* silencieux */ } finally { setLoading(false) }
  }, [chargerSource])

  useEffect(() => { chargerTout() }, [chargerTout])

  // Relevé de la progression d'indexation (barre + compteur X/Y)
  const poll = async () => {
    if (sources.length === 0) return
    const entries = await Promise.all(sources.map(async s => {
      try { return [s.id, await sourcesApi.progression(s.id)] as const } catch { return [s.id, null] as const }
    }))
    setProg(prev => {
      const next = { ...prev }
      for (const [id, p] of entries) {
        if (!p) continue
        // Indexation qui vient de se terminer → rafraîchir le compteur de docs
        if (prev[id]?.en_cours && !p.en_cours) {
          const s = sources.find(x => x.id === id)
          if (s) chargerSource(s).then(r => setSumm(pp => ({ ...pp, [id]: r })))
        }
        next[id] = p
      }
      return next
    })
  }
  // Relevé immédiat quand la liste des sources change ; ensuite le rythme normal (2,5 s) tant qu'une
  // indexation tourne, ×4 au repos, et rien onglet caché.
  useEffect(() => { void poll() }, [sources]) // eslint-disable-line react-hooks/exhaustive-deps
  usePolling(poll, {
    intervalle: 2500, immediat: false,
    actif: Object.values(prog).some(p => p?.en_cours),
    desactive: sources.length === 0,
  })

  const fermerGestion = async () => {
    const s = manage
    setManage(null)
    if (s) setSumm(prev => ({ ...prev, [s.id]: prev[s.id] ?? null }))  // placeholder
    if (s) { const r = await chargerSource(s); setSumm(prev => ({ ...prev, [s.id]: r })) }
  }

  // Sources ayant au moins un document indexé OU une indexation en cours
  const indexees = sources.filter(s => (summ[s.id]?.nb ?? 0) > 0 || prog[s.id]?.en_cours)

  return (
    <div>
      <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
        {loading ? (
          <p className="text-xs text-gray-400 px-4 py-6 flex items-center gap-2">
            <Loader2 size={14} className="animate-spin" /> Chargement…
          </p>
        ) : indexees.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-8 text-gray-300">
            <FolderOpen size={32} strokeWidth={1} />
            <p className="text-sm">Aucun dossier indexé pour l'instant</p>
            <p className="text-xs">Indexe un dossier depuis « Sources de fichiers » ci-dessus</p>
          </div>
        ) : (
          indexees.map((s, i) => {
            const info = summ[s.id]
            const p = prog[s.id]
            // `pct` et `fait` sont déjà bornés côté backend ; on re-clampe par prudence (0-100, fait ≤ total).
            const pct = p?.pct ?? (p && p.total > 0 ? Math.min(100, Math.round((p.fait / p.total) * 100)) : 0)
            return (
              <div key={s.id} className={`px-4 py-3 ${i > 0 ? 'border-t border-gray-100' : ''}`}>
                <div className="flex items-center gap-3">
                  {/* Icône selon le type : cloud (Google Drive…), NAS (SMB), disque (local). */}
                  {s.type === 'gdrive' ? <Cloud size={16} className="text-sky-500 shrink-0" />
                    : s.type === 'smb' ? <Database size={16} className="text-blue-500 shrink-0" />
                    : <HardDrive size={16} className="text-gray-500 shrink-0" />}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-800 truncate">{s.libelle}</p>
                    <p className="text-xs text-gray-400 truncate font-mono">
                      {s.type === 'gdrive' ? 'Google Drive' : (info?.racine ?? (s.type === 'smb' ? `smb://${s.hote}` : s.chemin_base))}
                    </p>
                  </div>
                  <span className="text-xs text-gray-500 shrink-0">{info?.nb ?? 0} doc.</span>
                  <button
                    onClick={() => setManage(manage?.id === s.id ? null : s)}
                    title="Gérer les dossiers indexés (retirer de l'index)"
                    className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 shrink-0"
                  >
                    <Settings2 size={13} /> Gérer
                  </button>
                </div>

                {/* Barre de progression d'indexation */}
                {p?.en_cours && (
                  <div className="mt-2">
                    <div className="flex items-center justify-between text-xs text-blue-600 mb-1">
                      <span className="flex items-center gap-1">
                        <Loader2 size={11} className="animate-spin" />
                        {libelleProgression(p)}
                      </span>
                      {p.phase === 'indexation' && <span>{pct}%</span>}
                    </div>
                    <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
                      <div className={`h-full bg-blue-500 transition-all ${p.phase !== 'indexation' ? 'animate-pulse w-1/3' : ''}`}
                        style={p.phase !== 'indexation' ? undefined : { width: `${pct}%` }} />
                    </div>
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>

      {/* Ce bouton relit les COMPTEURS depuis l'index — il ne relance AUCUN scan du NAS.
          Le libelle « Rafraîchir » laissait croire qu'il détectait les nouveaux fichiers :
          sans changement en base, rien ne bougeait à l'écran (retour user). */}
      {!loading && (
        <button onClick={chargerTout}
          title="Relit les compteurs depuis l'index. Ne relance pas de scan du NAS : pour détecter de nouveaux fichiers, réindexe la source via « Sources de fichiers »."
          className="text-xs text-gray-400 hover:text-gray-600 mt-2 flex items-center gap-1">
          <RefreshCw size={11} /> Rafraîchir les compteurs
        </button>
      )}

      {/* Arbre de gestion (réutilise IndexedFolders : cases à cocher + désindexer) */}
      {manage && (
        <div className="mt-3">
          <IndexedFolders source={manage} onClose={fermerGestion} />
        </div>
      )}
    </div>
  )
}
