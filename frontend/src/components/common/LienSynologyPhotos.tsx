/**
 * « Ouvrir Synology Photos » : ouvre son accueil dans un autre onglet. Matothèque ne connaît pas le numéro interne d'une
 * photo, elle ne peut donc pas l'ouvrir directement ; la fiche donne le dossier à côté.
 * Rien ne s'affiche sans adresse réglée (Paramètres › Intégrations › Synology Photos).
 */
import { ExternalLink } from 'lucide-react'
import { useAuthStore } from '../../stores/authStore'

export default function LienSynologyPhotos() {
  const url = useAuthStore(s => s.photosUrl)
  if (!url) return null
  return (
    <a href={url} target="_blank" rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-xs text-blue-600 underline whitespace-nowrap">
      <ExternalLink size={11} className="shrink-0" /> Ouvrir Synology Photos
    </a>
  )
}
