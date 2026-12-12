/**
 * « Partager avec… » — ouvrir UN document à une personne (plan accès par dossier, étape 6, administrateur).
 *
 * Une case par personne non administratrice. Celle qui voit déjà le document par son dossier ou sa catégorie
 * n'a rien à recevoir : c'est dit, et cela se règle dans Paramètres › Utilisateurs. La personne est prévenue
 * par sa cloche.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Share2 } from 'lucide-react'
import { authApi, extractApiError, type PartagePersonne } from '../../api'
import { libelleRole } from '../../utils/acces'
import LoadingSpinner from '../common/LoadingSpinner'
import Modale from '../common/Modale'
import { useToast } from '../common/Toast'

export default function PartagerAvec({ documentId, nom, onFermer }: { documentId: string; nom: string; onFermer: () => void }) {
  const toast = useToast()
  const [personnes, setPersonnes] = useState<PartagePersonne[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupe, setOccupe] = useState<string | null>(null)

  useEffect(() => {
    let annule = false
    authApi.partages(documentId)
      .then(p => { if (!annule) setPersonnes(p) })
      .catch(e => { if (!annule) setErreur(extractApiError(e, 'Lecture des personnes impossible')) })
    return () => { annule = true }
  }, [documentId])

  const basculer = async (p: PartagePersonne) => {
    setOccupe(p.id)
    try {
      if (p.ouverture_id) {
        await authApi.fermerAcces(p.id, p.ouverture_id)
        toast.success(`Ce document n'est plus partagé avec ${p.nom}.`)
      } else {
        await authApi.ouvrirAcces(p.id, 'document', documentId)
        toast.success(`Document partagé avec ${p.nom}.`)
      }
      setPersonnes(await authApi.partages(documentId))
    } catch (e) {
      toast.error(extractApiError(e, 'Le partage a échoué'))
    } finally {
      setOccupe(null)
    }
  }

  return (
    <Modale titre="Partager avec…" icone={<Share2 size={16} className="text-blue-600" />} onFermer={onFermer} occupe={occupe !== null}>
      <p className="text-xs text-gray-500 mb-3 break-words">« {nom} » : la personne voit ce document seulement, et sa cloche la prévient.</p>
      {erreur && <p role="alert" className="text-sm text-red-700">{erreur}</p>}
      {!personnes && !erreur && <LoadingSpinner label="Chargement…" />}
      {personnes?.length === 0 && (
        <p className="text-sm text-gray-500">Personne à qui partager : les autres comptes apparaissent à leur première connexion.</p>
      )}
      <ul className="space-y-1">
        {personnes?.map(p => (
          <li key={p.id}>
            <label className="flex items-center gap-2 text-sm py-1.5 px-2 rounded hover:bg-gray-50">
              <input type="checkbox" checked={p.ouverture_id !== null || p.par_regle} disabled={occupe !== null || (p.par_regle && !p.ouverture_id)}
                onChange={() => void basculer(p)} />
              <span className="font-medium text-gray-800">{p.nom}</span>
              <span className="text-xs text-gray-500">{libelleRole(p.role)}{p.bloque ? ' · bloqué·e' : ''}</span>
              {p.par_regle && <span className="text-xs text-gray-500 ml-auto">voit déjà ce document (dossier ou catégorie)</span>}
            </label>
          </li>
        ))}
      </ul>
      <p className="text-xs text-gray-500 mt-3">
        Pour ouvrir un dossier entier ou une catégorie : <Link to="/settings?section=set-utilisateurs" className="text-blue-600 hover:underline">Paramètres › Utilisateurs</Link>.
      </p>
    </Modale>
  )
}
