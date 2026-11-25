/**
 * RechercheDocumentsGroupe — ajouter un document à un candidat du comparatif en le cherchant
 * par son nom, côté serveur.
 *
 * Avant (jusqu'à v1.220) la liste était filtrée en mémoire sur « les 500 premiers documents »…
 * qui n'arrivaient jamais : l'API plafonne `page_size` à 100, la requête répondait 422 et
 * l'erreur était avalée — le sélecteur affichait toujours « Tous les documents sont déjà dans
 * ce groupe ». On interroge maintenant le serveur à la frappe, sur toute la GED.
 */
import { useEffect, useState } from 'react'
import { FileText, Search } from 'lucide-react'
import { documentsApi } from '../../api'
import type { Document } from '../../types'

/** Lettres minimales avant d'interroger le serveur (une lettre ramènerait toute la GED). */
export const LETTRES_MIN = 2
/** Résultats affichés : au-delà, on demande de préciser plutôt que de faire défiler. */
export const RESULTATS_MAX = 30
const DELAI_FRAPPE_MS = 300

interface Props {
  /** Documents déjà dans le candidat : ils ne sont pas proposés. */
  exclus: string[]
  onAjouter: (doc: Document) => void
}

type Etat = 'attente' | 'chargement' | 'pret' | 'erreur'

export default function RechercheDocumentsGroupe({ exclus, onAjouter }: Props) {
  const [saisie, setSaisie] = useState('')
  const [resultats, setResultats] = useState<Document[]>([])
  const [total, setTotal] = useState(0)
  const [etat, setEtat] = useState<Etat>('attente')
  const q = saisie.trim()

  useEffect(() => {
    if (q.length < LETTRES_MIN) {
      setResultats([]); setTotal(0); setEtat('attente')
      return
    }
    let abandon = false
    setEtat('chargement')
    const minuterie = setTimeout(() => {
      documentsApi.list({ q, page_size: RESULTATS_MAX })
        .then(r => {
          if (abandon) return
          setResultats(r.documents); setTotal(r.total ?? r.documents.length); setEtat('pret')
        })
        .catch(() => { if (!abandon) setEtat('erreur') })
    }, DELAI_FRAPPE_MS)
    // Une frappe plus récente annule la précédente : pas de résultats « en retard ».
    return () => { abandon = true; clearTimeout(minuterie) }
  }, [q])

  const proposes = resultats.filter(d => !exclus.includes(d.id))

  let message: string | null = null
  if (etat === 'attente') message = `Tapez au moins ${LETTRES_MIN} lettres du nom du fichier`
  else if (etat === 'chargement') message = 'Recherche…'
  else if (etat === 'erreur') message = 'Recherche impossible (serveur ?)'
  else if (resultats.length === 0) message = `Aucun document dont le nom contient « ${q} »`
  else if (proposes.length === 0) message = 'Les documents trouvés sont déjà dans ce groupe'

  return (
    <>
      <div className="relative">
        <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-gray-400" />
        <input
          type="text"
          value={saisie}
          onChange={e => setSaisie(e.target.value)}
          placeholder="Rechercher un document par son nom…"
          aria-label="Rechercher un document à ajouter"
          className="w-full pl-6 pr-2 py-1 text-xs border border-gray-200 rounded bg-white outline-none focus:border-blue-300"
        />
      </div>
      <div className="max-h-36 overflow-y-auto space-y-0.5">
        {etat === 'pret' && proposes.map(doc => (
          <label
            key={doc.id}
            className="flex items-center gap-2 px-2 py-1 rounded cursor-pointer text-xs hover:bg-gray-50 text-gray-600"
            title={doc.chemin}
          >
            <input
              type="checkbox"
              checked={false}
              onChange={() => onAjouter(doc)}
              className="accent-blue-600 shrink-0"
            />
            <FileText size={11} className="shrink-0 text-gray-400" />
            <span className="truncate">{doc.nom}</span>
          </label>
        ))}
        {message && <p className="text-xs text-gray-400 text-center py-2">{message}</p>}
        {etat === 'pret' && total > resultats.length && (
          <p className="text-xs text-gray-400 text-center py-1">
            {total - resultats.length} autre(s) : précisez le nom
          </p>
        )}
      </div>
    </>
  )
}
