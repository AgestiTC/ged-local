/**
 * IndexedFolders — les dossiers RÉELLEMENT indexés d'une source, à parcourir et à RETIRER de l'index
 * (désindexer) — ne touche pas aux fichiers du NAS.
 *
 * Rendu de l'explorateur de dossiers commun (maquette A, plan explorateur, étape 4, 29/11/2026) : fil d'Ariane,
 * tableau trié par nombre de documents avec la part écrite en %, sélection multiple. Cocher un dossier retire
 * TOUT son contenu (le serveur retire `chemin` et tout ce qui est dessous) : ses sous-dossiers s'affichent alors
 * « compris dans la sélection », sans case. Mêmes appels qu'avant : l'arbre de `sourcesApi.indexed`, la
 * désindexation `sourcesApi.deindex`, la surveillance par dossier.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { FolderOpen, Loader2, RefreshCw, Trash2, X } from 'lucide-react'
import { sourcesApi, type Source, type IndexedNode, type IndexedTree, type SyncDossier } from '../../api'
import { useToast } from '../common/Toast'
import {
  RepereSurveille, libelleFrequence, phraseFrequence, rafraichirDossiersSurveilles, useDossiersSurveilles,
} from '../../hooks/useDossiersSurveilles'
import FilAriane from '../explorateur/FilAriane'
import TableauDossiers from '../explorateur/TableauDossiers'
import type { Colonne, LigneDossier } from '../explorateur/types'

// Fréquences proposées pour un dossier (la source peut en avoir une autre : elle reste affichée).
const FREQUENCES = [60, 360, 1440]

type LigneIndexee = LigneDossier & { nb: number }

/** Index de l'arbre : nœud et parent de chaque chemin. PURE. */
export function indexerArbre(arbre: IndexedNode[]) {
  const noeuds = new Map<string, IndexedNode>()
  const parents = new Map<string, string>()
  const parcourir = (liste: IndexedNode[], parent: string) => {
    for (const n of liste) {
      noeuds.set(n.chemin, n)
      parents.set(n.chemin, parent)
      parcourir(n.enfants, n.chemin)
    }
  }
  parcourir(arbre, '')
  return { noeuds, parents }
}

/** Un ancêtre (strict) de `chemin` est-il coché ? Alors `chemin` part avec lui. PURE. */
export function ancetreCoche(chemin: string, parents: Map<string, string>, choisis: ReadonlySet<string>): string | null {
  let p = parents.get(chemin) ?? ''
  while (p) {
    if (choisis.has(p)) return p
    p = parents.get(p) ?? ''
  }
  return null
}

/** Ne garder que les dossiers « de tête » : cocher un dossier ET un de ses sous-dossiers ne retire rien de plus. PURE. */
export function dossiersDeTete(choisis: ReadonlySet<string>, parents: Map<string, string>): string[] {
  return [...choisis].filter(c => !ancetreCoche(c, parents, choisis))
}

export default function IndexedFolders({ source, onClose }: { source: Source; onClose: () => void }) {
  const toast = useToast()
  const [tree, setTree] = useState<IndexedTree | null>(null)
  const [loading, setLoading] = useState(false)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [courant, setCourant] = useState('')            // '' = racine de la source
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [deindexing, setDeindexing] = useState(false)
  // Surveillance automatique : réglage par dossier (clé = chemin du nœud), et défaut de la source.
  const [sync, setSync] = useState<{ defaut: number; parChemin: Record<string, SyncDossier> }>({ defaut: 0, parChemin: {} })
  const { surveillance } = useDossiersSurveilles()

  const chargerSync = useCallback(async () => {
    try {
      const r = await sourcesApi.syncDossiers(source.id)
      setSync({ defaut: r.defaut_minutes, parChemin: Object.fromEntries(r.dossiers.map(d => [d.chemin_arbre, d])) })
    } catch { /* le réglage est un plus : l'arbre reste utilisable sans lui */ }
  }, [source.id])

  useEffect(() => { void chargerSync() }, [chargerSync])

  // `minutes` : 0 = ne plus surveiller ; null = suivre la fréquence de la source.
  const reglerSurveillance = async (d: SyncDossier, minutes: number | null) => {
    try {
      await sourcesApi.reglerSyncDossier(source.id, d.cle, minutes)
      await Promise.all([chargerSync(), rafraichirDossiersSurveilles()])
    } catch { toast.error('Réglage de la surveillance impossible') }
  }

  // `preserver` = rafraîchissement manuel : on GARDE la sélection et le dossier courant. Au 1er chargement /
  // après désindexation, on repart propre (les dossiers retirés n'existent plus).
  const charger = useCallback(async (preserver = false) => {
    setLoading(true)
    if (!preserver) { setSelected(new Set()); setCourant('') }
    try {
      setTree(await sourcesApi.indexed(source.id))
    } catch {
      toast.error("Impossible de charger les dossiers indexés")
    } finally { setLoading(false) }
  }, [source.id, toast])

  useEffect(() => { void charger() }, [charger])

  const { noeuds, parents } = useMemo(() => indexerArbre(tree?.arbre ?? []), [tree])
  // Le dossier courant a disparu (rafraîchissement) : retour à la racine.
  const noeud = courant ? noeuds.get(courant) ?? null : null
  useEffect(() => { if (courant && tree && !noeuds.has(courant)) setCourant('') }, [courant, tree, noeuds])

  const lignes: LigneIndexee[] = useMemo(() => {
    const enfants = noeud ? noeud.enfants : tree?.arbre ?? []
    const total = enfants.reduce((s, n) => s + n.nb, 0) || 1
    return enfants.map(n => ({
      // Tous les nœuds sont des DOSSIERS (même sans sous-dossier indexé) : jamais d'icône de fichier ici.
      chemin: n.chemin, nom: n.nom, est_dossier: true, poids: n.nb, nb: n.nb,
      pourcent: Math.round((n.nb * 100) / total),
    }))
  }, [noeud, tree])

  const fil = useMemo(() => {
    const etapes: { libelle: string; chemin: string }[] = []
    let c = courant
    while (c) { etapes.unshift({ libelle: noeuds.get(c)?.nom ?? c, chemin: c }); c = parents.get(c) ?? '' }
    return [{ libelle: source.libelle, chemin: '' }, ...etapes]
  }, [courant, noeuds, parents, source.libelle])

  const aRetirer = useMemo(() => dossiersDeTete(selected, parents), [selected, parents])
  const nbDocsARetirer = aRetirer.reduce((s, c) => s + (noeuds.get(c)?.nb ?? 0), 0)

  const colonnes: Colonne<LigneIndexee>[] = [
    { cle: 'nb', titre: 'Documents', rendu: l => l.nb.toLocaleString('fr-FR') },
    { cle: 'surveillance', titre: 'Surveillance', alignement: 'gauche', masquer: 'sm',
      info: 'Matothèque compare seule ce dossier au NAS, à la fréquence choisie. Décoché : il n\'est synchronisé qu\'à la demande.',
      rendu: l => {
        const reglage = sync.parChemin[l.chemin]
        if (!reglage) return null
        return (
          <span className="flex items-center gap-1.5 text-xs text-gray-600">
            <label className="flex items-center gap-1 cursor-pointer">
              <input type="checkbox" checked={reglage.effectif_minutes > 0}
                onChange={e => reglerSurveillance(reglage, e.target.checked ? (sync.defaut > 0 ? null : 60) : 0)}
                className="w-3.5 h-3.5 accent-emerald-600" />
              Surveiller
            </label>
            {reglage.effectif_minutes > 0 && (
              <select aria-label={`Fréquence de surveillance de ${l.nom}`}
                value={reglage.minutes === null ? 'source' : String(reglage.minutes)}
                onChange={e => reglerSurveillance(reglage, e.target.value === 'source' ? null : Number(e.target.value))}
                className="text-xs border border-gray-200 rounded px-1 py-0.5 bg-white text-gray-700">
                {sync.defaut > 0 && <option value="source">comme la source ({libelleFrequence(sync.defaut)})</option>}
                {[...new Set([...FREQUENCES, ...(reglage.minutes ? [reglage.minutes] : [])])].sort((a, b) => a - b)
                  .map(m => <option key={m} value={m}>{phraseFrequence(m)}</option>)}
              </select>
            )}
          </span>
        )
      } },
  ]

  const sousNom = (l: LigneIndexee) => {
    const surv = surveillance(l.chemin)
    const inclus = ancetreCoche(l.chemin, parents, selected)
    if (!surv && !inclus) return null
    return (
      <span className="flex items-center gap-1.5 mt-0.5">
        {surv && <RepereSurveille minutes={surv.minutes} direct={surv.direct} />}
        {inclus && <span className="text-[11px] text-red-700">compris dans la sélection</span>}
      </span>
    )
  }

  const confirmer = async () => {
    setDeindexing(true)
    try {
      const r = await sourcesApi.deindex(source.id, aRetirer)
      toast.success(`${r.retires} document(s) retiré(s) de l'index`)
      setConfirmOpen(false)
      await charger()
    } catch {
      toast.error("Échec du retrait de l'index")
    } finally { setDeindexing(false) }
  }

  return (
    <div className="border border-amber-200 rounded-lg p-3 bg-amber-50/30 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium flex items-center gap-1.5">
          <FolderOpen size={15} className="text-amber-600" /> Dossiers indexés — {source.libelle}
          {tree && <span className="text-xs text-gray-400">({tree.nb_documents} doc.)</span>}
        </span>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => charger(true)} disabled={loading} aria-label="Rafraîchir"
            title="Rafraîchir les compteurs depuis l'index (conserve la sélection et le dossier ouvert). Ne rescanne PAS le NAS."
            className="p-1 text-gray-400 hover:text-gray-700">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>
          <button type="button" onClick={onClose} aria-label="Fermer" className="p-1 text-gray-400 hover:text-gray-700"><X size={15} /></button>
        </div>
      </div>

      <p className="text-xs text-gray-500 flex items-center gap-1.5 flex-wrap">
        {Object.keys(sync.parChemin).length > 0 && <RepereSurveille minutes={sync.defaut || 60} />}
        <span>
          Cliquez un dossier pour y descendre. La case de gauche sert à <strong>retirer de l'index</strong> (le dossier
          et tout son contenu) ; <strong>Surveiller</strong> fait comparer le dossier au NAS à la fréquence choisie.
        </span>
      </p>

      {loading && !tree && <p className="text-xs text-gray-400 px-2 py-3 flex items-center gap-1"><Loader2 size={12} className="animate-spin" /> Chargement…</p>}
      {tree && tree.arbre.length === 0 && <p className="text-xs text-gray-400 px-2 py-3">Aucun document indexé pour cette source.</p>}
      {tree && tree.arbre.length > 0 && (
        <>
          <FilAriane fil={fil} onAller={setCourant} />
          <div className="max-h-96 overflow-auto bg-white rounded-lg">
            <TableauDossiers<LigneIndexee>
              lignes={lignes} colonnes={colonnes} onOuvrir={l => setCourant(l.chemin)} sousNom={sousNom}
              mode="multiple" selection={{ choisis: selected, onChanger: setSelected }}
              selectionnable={l => !ancetreCoche(l.chemin, parents, selected)}
              titrePart="Part des documents" texteVide="Pas de sous-dossier indexé." />
          </div>
        </>
      )}

      {aRetirer.length > 0 && (
        <div className="flex items-center justify-end gap-3">
          <button type="button" onClick={() => setSelected(new Set())} className="text-xs text-gray-500 hover:underline">Tout décocher</button>
          <button type="button" onClick={() => setConfirmOpen(true)}
            className="flex items-center gap-2 text-sm px-3 py-2 rounded-lg bg-red-600 text-white hover:bg-red-700">
            <Trash2 size={15} /> Retirer de l'index ({aRetirer.length})
          </button>
        </div>
      )}

      {confirmOpen && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div role="dialog" aria-modal="true" aria-label="Retirer de l'index" className="bg-white rounded-lg shadow-xl max-w-md w-full p-5">
            <h2 className="text-lg font-bold mb-2 flex items-center gap-2"><Trash2 size={18} className="text-red-600" /> Retirer de l'index</h2>
            <p className="text-sm text-gray-600 mb-4">
              Les documents de <strong>{aRetirer.length}</strong> dossier(s) (environ {nbDocsARetirer.toLocaleString('fr-FR')} document(s))
              vont être <strong>retirés de la GED</strong>. Les <strong>fichiers sur le NAS ne sont PAS supprimés</strong> — tu
              pourras les ré-indexer plus tard.
            </p>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setConfirmOpen(false)} disabled={deindexing}
                className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-50">Annuler</button>
              <button type="button" onClick={confirmer} disabled={deindexing}
                className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white text-sm rounded-lg hover:bg-red-700 disabled:opacity-50">
                {deindexing ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />} Retirer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
