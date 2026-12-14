/**
 * « Envoyer sur la reMarkable » — bouton de la fiche d'un document (PDF ou EPUB, administrateur).
 * C'est la seule écriture sur la tablette : toujours confirmée, jamais automatique.
 */
import { useState } from 'react'
import { Loader2, Tablet } from 'lucide-react'
import { extractApiError, suivreJob } from '../../api'
import { remarkableApi } from '../../api/remarkable'
import { useAuthStore } from '../../stores/authStore'
import { estAdmin } from '../../utils/acces'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'

const CONFIRMATION = `Envoyer ce document sur la reMarkable ?
Réveille la tablette et ferme la note en cours : son écran se recharge à la fin, et un code peut être demandé.

Le document est ajouté, rien n'est remplacé. Il part par le Wi-Fi de la maison. Mais si ta tablette est reliée à un compte reMarkable, elle l'enverra ensuite d'elle-même dans le cloud de reMarkable.`

export default function EnvoyerTablette({ documentId, nom, extension }: { documentId: string; nom: string; extension?: string | null }) {
  const admin = useAuthStore(s => estAdmin(s))
  const toast = useToast()
  const [envoi, setEnvoi] = useState(false)
  if (!admin || !['pdf', 'epub'].includes((extension ?? '').toLowerCase().replace(/^\./, ''))) return null

  const envoyer = async () => {
    if (!await confirmerTexte(CONFIRMATION, 'Envoyer')) return
    setEnvoi(true)
    try {
      const job = await suivreJob(await remarkableApi.envoyer(documentId))
      const bilan = job.resultat as { message?: string; recharge?: boolean } | null
      if (job.statut !== 'completed') toast.error(`« ${nom} » : ${job.erreur ?? 'envoi interrompu'}`)
      else if (bilan?.recharge === false) toast.info(bilan.message ?? 'Document copié')
      else toast.success(bilan?.message ?? 'Document envoyé')
    } catch (e) {
      toast.error(extractApiError(e, 'Envoi impossible'))
    } finally { setEnvoi(false) }
  }

  return (
    <button type="button" onClick={() => void envoyer()} disabled={envoi} title="Ajouter ce document sur la tablette reMarkable"
      className="flex items-center gap-1.5 text-xs py-2 px-3 border border-gray-300 text-gray-700 hover:bg-gray-50 rounded-lg disabled:opacity-50">
      {envoi ? <Loader2 size={12} className="animate-spin" /> : <Tablet size={12} />}
      {envoi ? 'Envoi…' : 'Envoyer sur la reMarkable'}
    </button>
  )
}
