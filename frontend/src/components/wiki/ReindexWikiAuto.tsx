/**
 * Réindexation automatique du wiki (03/12/2026) — Wiki › Liste des livres, sous la barre d'outils.
 * Tout le monde voit quand le wiki a été indexé pour la dernière fois et s'il l'est chaque nuit ; l'administrateur
 * coupe ou règle l'heure (réglages `wiki_reindex_actif` / `wiki_reindex_heure`, heure de Paris).
 */
import { useCallback, useEffect, useState } from 'react'
import { Clock } from 'lucide-react'
import { extractApiError, systemApi, wikiApi, type WikiIndexEtat } from '../../api'
import { useToast } from '../common/Toast'
import { useAuthStore } from '../../stores/authStore'
import { estAdmin } from '../../utils/acces'

const STATUTS: Record<string, string> = {
  completed: 'faite', failed: 'en échec', pending: 'en attente', running: 'en cours', cancelled: 'annulée',
}

/** « dernière indexation : 03/12 à 03:31 (automatique, 12 pages mises à jour) ». PURE. */
export function libelleDerniere(e: WikiIndexEtat | null): string {
  const d = e?.dernier
  if (!d) return 'jamais indexé pour l\'instant'
  const quand = d.date ? new Date(d.date).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '?'
  const qui = d.auto ? 'automatique' : 'à la main'
  const r = d.resultat
  const detail = d.statut === 'completed' && r && typeof r.indexes === 'number' ? `, ${r.indexes} page(s) mise(s) à jour` : ''
  const statut = d.statut === 'completed' ? '' : ` — ${STATUTS[d.statut] ?? d.statut}`
  return `dernière indexation : ${quand} (${qui}${detail})${statut}`
}

export default function ReindexWikiAuto() {
  const toast = useToast()
  const admin = useAuthStore(s => estAdmin(s))
  const [etat, setEtat] = useState<WikiIndexEtat | null>(null)
  const [heure, setHeure] = useState('')
  const [occupe, setOccupe] = useState(false)

  const lire = useCallback(() => {
    wikiApi.indexEtat().then(e => { setEtat(e); setHeure(e.heure) }).catch(() => { /* bandeau facultatif */ })
  }, [])
  useEffect(() => { lire() }, [lire])

  const enregistrer = async (champs: { wiki_reindex_actif?: string; wiki_reindex_heure?: string }, message: string) => {
    setOccupe(true)
    try {
      await systemApi.updateConfig(champs)
      toast.success(message)
      lire()
    } catch (e) {
      toast.error(extractApiError(e, 'Enregistrement impossible'))
    } finally {
      setOccupe(false)
    }
  }

  if (!etat) return null
  return (
    <div className="px-4 py-1.5 text-[11px] text-gray-500 bg-gray-50 border-b border-gray-100 flex flex-wrap items-center gap-x-3 gap-y-1">
      <span className="flex items-center gap-1">
        <Clock size={12} className="text-gray-400" />
        {etat.actif ? `Réindexé automatiquement chaque nuit à ${etat.heure}` : 'Réindexation automatique coupée'}
        {' · '}{libelleDerniere(etat)}
      </span>
      {admin && (
        <span className="flex items-center gap-2 ml-auto">
          <label className="flex items-center gap-1 cursor-pointer">
            <input type="checkbox" checked={etat.actif} disabled={occupe}
              onChange={e => void enregistrer({ wiki_reindex_actif: String(e.target.checked) },
                e.target.checked ? 'Réindexation automatique du wiki activée' : 'Réindexation automatique du wiki coupée')} />
            chaque nuit
          </label>
          {etat.actif && (
            <label className="flex items-center gap-1">à
              <input type="time" value={heure} disabled={occupe} aria-label="Heure de la réindexation du wiki"
                onChange={e => setHeure(e.target.value)}
                onBlur={() => { if (heure && heure !== etat.heure) void enregistrer({ wiki_reindex_heure: heure }, `Wiki réindexé chaque nuit à ${heure}`) }}
                className="border border-gray-200 rounded px-1 py-0.5 bg-white text-gray-700" />
            </label>
          )}
        </span>
      )}
    </div>
  )
}
