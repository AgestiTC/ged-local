/** Fiche d'une photo rangée dans Synology Photos : son dossier là-bas (à copier) et le lien. */
import { Copy, Images } from 'lucide-react'
import { copierTexte } from '../../utils/clipboard'
import { placeDeLaPhoto, placeLisible } from '../../utils/synologyPhotos'
import LienSynologyPhotos from '../common/LienSynologyPhotos'
import { useToast } from '../common/Toast'
import { useAuthStore } from '../../stores/authStore'

export default function PlaceSynologyPhotos({ chemin }: { chemin?: string | null }) {
  const toast = useToast()
  const regle = useAuthStore(s => !!s.photosUrl)
  const place = placeDeLaPhoto(chemin)
  if (!regle || !place) return null
  const copier = async () => {
    if (await copierTexte(place.dossier)) toast.success('Dossier copié')
    else toast.error('Copie impossible')
  }
  return (
    <div className="flex items-start gap-2">
      <Images size={11} className="text-gray-400 shrink-0 mt-0.5" />
      <div className="min-w-0">
        <span className="break-words">{placeLisible(place)}</span>
        {place.dossier && (
          <button type="button" onClick={() => void copier()} title="Copier le dossier" aria-label="Copier le dossier"
            className="ml-1.5 align-middle text-gray-400 hover:text-gray-700"><Copy size={11} /></button>
        )}
        <div><LienSynologyPhotos /></div>
      </div>
    </div>
  )
}
