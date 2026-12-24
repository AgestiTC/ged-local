/**
 * Paramètres › Services & modèles IA — actions sur un modèle (option « Administration des modèles IA »).
 * - BoutonModeleLibre : saisir un nom de modèle qui n'est pas (encore) installé, ou `usage:<intention>`.
 * - BoutonSupprimerModele : retirer un modèle d'Ollama après avoir RECOPIÉ son nom. Le serveur refuse un
 *   modèle encore désigné par un réglage ; le bouton est grisé d'avance dans ce cas. Ollama est partagé
 *   (JARVIS, Foulée) : la question le rappelle, et chaque suppression est journalisée côté serveur.
 */
import { Pencil, Trash2 } from 'lucide-react'
import { systemApi } from '../../api'
import { saisirTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'
import { extractApiError } from './parametresUtils'

export const AIDE_MODELE_LIBRE = 'Nom d\'un modèle Ollama (ex. llama3.2:3b, hf.co/org/modele:Q4_K_M), ou usage:<intention> '
  + 'pour le confier à l\'AIGUILLEUR. Un modèle absent reste à télécharger depuis « Demandes Mise à jour internet ».'

export function BoutonModeleLibre({ pour, onChoix }: { pour: string; onChoix: (nom: string) => void }) {
  const choisir = async () => {
    const saisi = (await saisirTexte(AIDE_MODELE_LIBRE))?.trim()
    if (saisi) onChoix(saisi)
  }
  return (
    <button type="button" onClick={choisir} title={`Saisir un autre modèle pour ${pour}`}
      aria-label={`Saisir un autre modèle pour ${pour}`}
      className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 shrink-0">
      <Pencil size={12} /> Autre…
    </button>
  )
}

export function BoutonSupprimerModele({ nom, references, onSupprime }: {
  nom: string; references: string[]; onSupprime: () => void
}) {
  const toast = useToast()
  const bloque = references.length > 0
  const supprimer = async () => {
    const saisi = await saisirTexte(`Supprimer « ${nom} » d'Ollama ? Ollama est partagé (JARVIS, Foulée) : vérifie `
      + 'qu\'aucune autre application ne s\'en sert. Recopie le nom du modèle pour confirmer.')
    if (saisi === null) return
    if (saisi.trim() !== nom) {
      toast.error('Le nom recopié ne correspond pas : rien n\'a été supprimé.')
      return
    }
    try {
      await systemApi.supprimerModeleIa(nom, saisi.trim())
      toast.success(`« ${nom} » supprimé d'Ollama`)
      onSupprime()
    } catch (e) {
      toast.error(`Suppression refusée : ${extractApiError(e)}`)
    }
  }
  return (
    <button type="button" onClick={supprimer} disabled={bloque} aria-label={`Supprimer le modèle ${nom}`}
      title={bloque
        ? `Encore désigné par : ${references.join(', ')}. Change ces réglages (puis Enregistrer) avant de le supprimer.`
        : `Supprimer « ${nom} » d'Ollama`}
      className="shrink-0 text-gray-400 hover:text-red-600 disabled:opacity-30 disabled:hover:text-gray-400">
      <Trash2 size={14} />
    </button>
  )
}
