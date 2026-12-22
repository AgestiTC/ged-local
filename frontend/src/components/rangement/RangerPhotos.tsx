/**
 * Rangement › Photos (docs/plan-photos-synology.md, étape 3) : ranger les photos décidées d'un compte, dans son propre
 * dossier `Photos`. « Préparer » transforme les décisions en propositions validées ; le lot (aperçu à cocher, rangement,
 * annulation) est celui de tout le Rangement, limité aux photos. Commencer par un petit dossier.
 */
import { useState } from 'react'
import { Loader2, Wand2 } from 'lucide-react'
import { extractApiError } from '../../api'
import { photosApi, type EmplacementPhotos, type Preparation } from '../../api/photosARanger'
import { nombre } from '../../utils/formatInventaire'
import { useToast } from '../common/Toast'
import LotsRangement from './LotsRangement'

/** Le bilan d'une préparation, en une phrase. */
export function bilanPreparation(r: Preparation): string {
  const morceaux = [`${nombre(r.preparees)} photos préparées`]
  if (r.doublons) morceaux.push(`${nombre(r.doublons)} probablement déjà dans Synology Photos, laissées où elles sont`)
  if (r.sans_arrivee) morceaux.push(`${nombre(r.sans_arrivee)} attendent que leur destination soit déclarée dans le Rangement`)
  if (r.introuvables) morceaux.push(`${nombre(r.introuvables)} pas vues au dernier scan (relancer un scan de l'emplacement)`)
  if (r.deja_decidees) morceaux.push(`${nombre(r.deja_decidees)} déjà décidées dans le Plan de classement`)
  return `${morceaux.join(' ; ')}.`
}

export default function RangerPhotos({ emplacement, sous = '', apresChangement }: {
  emplacement: EmplacementPhotos
  /** Le dossier affiché, dans l'emplacement : l'aperçu du lot s'y limite (« commencer petit »). */
  sous?: string
  apresChangement: () => void
}) {
  const toast = useToast()
  const [occupe, setOccupe] = useState(false)
  const [bilan, setBilan] = useState<string | null>(null)

  const preparer = async () => {
    setOccupe(true)
    try {
      const r = await photosApi.preparer(emplacement.id)
      setBilan(bilanPreparation(r))
      apresChangement()
    } catch (err) { toast.error(extractApiError(err, 'Préparation impossible')) }
    finally { setOccupe(false) }
  }

  return (
    <div className="space-y-2">
      <section className="border border-gray-200 rounded p-3 space-y-2" aria-label="Préparer le rangement">
        <h2 className="text-sm font-semibold text-gray-700">Ranger dans « {emplacement.libelle} »</h2>
        <p className="text-xs text-gray-500">« Préparer » reprend toutes les décisions de ce compte. Les photos probablement déjà
          dans Synology Photos restent où elles sont. Ensuite, l'aperçu dit exactement ce qui bougera ; commence par un petit
          dossier, et vérifie dans Synology Photos qu'il apparaît bien chez la bonne personne.</p>
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={() => void preparer()} disabled={occupe}
            className="flex items-center gap-1 text-sm px-3 py-1.5 bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50">
            {occupe ? <Loader2 size={15} className="animate-spin" /> : <Wand2 size={15} />} Préparer
          </button>
          <span className="text-sm text-gray-600">{nombre(emplacement.preparees)} photos préparées, en attente d'un lot</span>
        </div>
        {bilan && <p className="text-sm text-gray-700" role="status">{bilan}</p>}
      </section>
      <LotsRangement emplacementId={emplacement.id} sous={sous} origine="photos"
        titre={sous ? `Ranger les photos préparées de « ${sous.split('/').pop()} »` : 'Ranger les photos préparées'}
        apresChangement={apresChangement} />
    </div>
  )
}
