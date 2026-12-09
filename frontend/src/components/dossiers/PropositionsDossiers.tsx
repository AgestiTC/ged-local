/**
 * Plan GED-dossiers, lot 3 — « des ressources de vos dossiers parlent de ça ».
 *
 * Reste une PROPOSITION : rien n'est cherché à l'ouverture de la fiche (ce serait un appel à
 * l'IA locale, partagée, à chaque document ouvert), rien n'est lu sur Internet, rien n'est
 * diffusé. Un clic cherche ; l'utilisateur choisit ensuite ce qu'il ouvre ou diffuse.
 */
import { useState } from 'react'
import { Lightbulb, Loader2 } from 'lucide-react'
import type { Propositions } from '../../api'
import RessourcesTrouvees from '../ged/RessourcesTrouvees'
import EpisodesTrouves from '../ged/EpisodesTrouves'
import { libellePropositions } from '../../utils/ressourcesGed'

export default function PropositionsDossiers({ charger, libelle }: {
  charger: () => Promise<Propositions>
  libelle: string
}) {
  const [etat, setEtat] = useState<'repos' | 'charge' | 'erreur'>('repos')
  const [res, setRes] = useState<Propositions | null>(null)

  const proposer = async () => {
    setEtat('charge')
    try {
      setRes(await charger())
      setEtat('repos')
    } catch {
      setEtat('erreur')
    }
  }

  return (
    <div className="space-y-2">
      {!res && (
        <button type="button" onClick={proposer} disabled={etat === 'charge'}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs text-violet-700 border border-violet-200 bg-violet-50/60 rounded-md hover:bg-violet-100 disabled:opacity-50">
          {etat === 'charge' ? <Loader2 size={12} className="animate-spin" /> : <Lightbulb size={12} />}
          {etat === 'charge' ? 'Recherche…' : libelle}
        </button>
      )}
      {etat === 'erreur' && <p className="text-xs text-red-600">Proposition impossible pour l'instant.</p>}
      {res && (
        <>
          <p className="text-xs text-gray-500">{libellePropositions(res)}</p>
          <RessourcesTrouvees ressources={res.ressources} compact />
          <EpisodesTrouves episodes={res.episodes} compact />
        </>
      )}
    </div>
  )
}
