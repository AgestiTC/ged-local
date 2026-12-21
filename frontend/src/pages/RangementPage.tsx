/**
 * Page Rangement (administrateur) — l'inventaire des disques de la maison.
 *  - « Carte » : où est la place, par emplacement puis dossier par dossier ;
 *  - « Plan de classement » : où devrait aller chaque grand dossier (étape 9) ;
 *  - « Photos » : les photos hors de Synology Photos (lecture seule, docs/plan-photos-synology.md) ;
 *  - « Partages & droits » : l'actuel du NAS (relevé NetSight) face à la cible — partages, groupes, matrice des droits,
 *    lecteurs réseau — à valider ligne par ligne (docs/plan-rangement-partages-droits.md) ;
 *  - « Postes » : les PC qui envoient leur inventaire (agent) ou un export WizTree.
 * Les copies sur disque sont dans « Doublons » (une seule logique, étape 6) : lien ci-dessous.
 * Rien ne bouge sans validation : le plan propose, on valide, on range par lots, et chaque lot s'annule.
 * Aide : docs/aide/rangement.md, retrouvée dans le wiki par son titre.
 */
import { Link, useSearchParams } from 'react-router-dom'
import { HardDrive } from 'lucide-react'
import { clsx } from 'clsx'
import { useAuthStore } from '../stores/authStore'
import { lienAideWiki } from '../utils/aideWiki'
import CarteInventaire from '../components/rangement/CarteInventaire'
import PostesInventaire from '../components/rangement/PostesInventaire'
import PhotosARanger from '../components/rangement/PhotosARanger'
import PlanClassement from '../components/rangement/PlanClassement'
import PartagesDroits from '../components/rangement/partages/PartagesDroits'

type Onglet = 'carte' | 'plan' | 'photos' | 'partages' | 'postes'

// Titre EXACT de la page d'aide du wiki (texte source : docs/aide/rangement.md).
export const PAGE_AIDE_RANGEMENT = 'Comment Matothèque range vos disques'

export default function RangementPage() {
  // L'onglet est dans l'adresse : un lien de la cloche (« /rangement?onglet=plan ») ouvre le bon.
  const [params, setParams] = useSearchParams()
  const demande = params.get('onglet')
  const onglet: Onglet = demande === 'plan' || demande === 'photos' || demande === 'partages' || demande === 'postes' ? demande : 'carte'
  const setOnglet = (k: Onglet) => setParams(k === 'carte' ? {} : { onglet: k }, { replace: true })
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_RANGEMENT)
  return (
    <div className="max-w-7xl mx-auto px-3 sm:px-6 py-6">
      <div className="flex items-center gap-3 flex-wrap">
        <h1 className="text-2xl font-bold flex items-center gap-2"><HardDrive size={22} className="text-blue-600" /> Rangement</h1>
        {aide && (
          <a href={aide} target="_blank" rel="noopener noreferrer" className="text-xs text-blue-600 underline">
            Comment ça marche ?
          </a>
        )}
      </div>
      <p className="text-sm text-gray-500 mb-4">
        Inventaire des disques : ce qu'il y a, où, et ce qui grossit. Rien ne bouge sans votre validation,
        on range par lots, et chaque lot s'annule.
        Les fichiers en plusieurs exemplaires sont dans <Link to="/doublons" className="text-blue-600 hover:underline">Doublons › Copies sur disque</Link>.
      </p>
      <div className="flex flex-wrap gap-1 mb-4 border-b border-gray-200" role="tablist">
        {([['carte', 'Carte'], ['plan', 'Plan de classement'], ['photos', 'Photos'], ['partages', 'Partages & droits'], ['postes', 'Postes']] as const).map(([k, libelle]) => (
          <button key={k} type="button" role="tab" aria-selected={onglet === k} onClick={() => setOnglet(k)}
            className={clsx('px-4 py-2 text-sm border-b-2 -mb-px',
              onglet === k ? 'border-blue-600 text-blue-700 font-medium' : 'border-transparent text-gray-500 hover:text-gray-700')}>
            {libelle}
          </button>
        ))}
      </div>
      {onglet === 'carte' ? <CarteInventaire /> : onglet === 'plan' ? <PlanClassement /> : onglet === 'photos' ? <PhotosARanger />
        : onglet === 'partages' ? <PartagesDroits /> : <PostesInventaire />}
    </div>
  )
}
