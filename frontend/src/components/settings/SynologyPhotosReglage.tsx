/**
 * Paramètres › Intégrations › Synology Photos : l'adresse à ouvrir depuis les photos. Un simple lien : ni compte, ni
 * mot de passe, et Matothèque n'appelle jamais Synology Photos.
 */
import { useEffect, useState } from 'react'
import { ExternalLink } from 'lucide-react'
import { extractApiError, systemApi } from '../../api'
import { useAuthStore } from '../../stores/authStore'
import { useToast } from '../common/Toast'

export default function SynologyPhotosReglage() {
  const toast = useToast()
  const [url, setUrl] = useState('')
  const [enregistree, setEnregistree] = useState<string | null>(null)   // null : pas encore lue
  const [occupe, setOccupe] = useState(false)

  useEffect(() => {
    systemApi.getConfig().then(c => { const v = c.synology_photos_url?.valeur ?? ''; setUrl(v); setEnregistree(v) })
      .catch(e => toast.error(extractApiError(e)))
  }, [toast])

  const enregistrer = async () => {
    setOccupe(true)
    try {
      await systemApi.updateConfig({ synology_photos_url: url.trim() })
      setUrl(url.trim()); setEnregistree(url.trim())
      await useAuthStore.getState().charger()   // le lien apparaît tout de suite près des photos
      toast.success(url.trim() ? 'Adresse enregistrée' : 'Adresse effacée')
    } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Un lien « Ouvrir Synology Photos » apparaît près des photos rangées dans le partage <code>photo</code> ou dans le dossier
        <code className="ml-1">Photos</code> d'une personne. Copie ici l'adresse de Synology Photos telle qu'elle est dans ton navigateur.
        Laisse vide pour ne pas afficher de lien.
      </p>
      <label className="flex flex-col gap-0.5"><span className="text-xs font-medium text-gray-600">Adresse de Synology Photos</span>
        <input type="url" value={url} onChange={e => setUrl(e.target.value)} placeholder="https://photos.…" autoComplete="off"
          className="border border-gray-200 rounded-md px-2 py-1.5 text-sm min-w-0" /></label>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={() => void enregistrer()} disabled={occupe || enregistree === null || url.trim() === enregistree}
          className="text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">Enregistrer</button>
        {enregistree && <a href={enregistree} target="_blank" rel="noopener noreferrer"
          className="flex items-center gap-1 text-xs text-blue-600 underline"><ExternalLink size={12} /> Essayer le lien</a>}
      </div>
    </div>
  )
}
