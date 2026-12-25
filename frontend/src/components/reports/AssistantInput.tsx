/**
 * AssistantInput — saisie du besoin pour l'Assistant « Trouver des documents »
 * ============================================================================
 * Compact : il vit dans l'étape ② (onglet « Assistant IA »). Les PROPOSITIONS
 * résultantes s'affichent dans le panneau « Résultat » à droite (AssistantProposals).
 *
 * Deux entrées : « Depuis une idée » (l'IA déduit les pièces) et « Depuis une liste »
 * (les pièces sont collées une par ligne ; aucune IA, recherche directe).
 */
import { Sparkles, Loader2, ListChecks } from 'lucide-react'
import { useReportAssistantStore, type ModeAssistant } from '../../stores/reportAssistantStore'
import { useToast } from '../common/Toast'
import { RefusEnvoiIa } from '../../utils/gardeEnvoiIa'
import { lignesPieces, MAX_PIECES_LISTE } from '../../utils/pieces'

export default function AssistantInput() {
  const toast = useToast()
  const { mode, setMode, besoin, setBesoin, liste, setListe, loading, proposer, proposerListe } = useReportAssistantStore()
  const enListe = mode === 'liste'
  const nbPieces = lignesPieces(liste).length

  const lancer = async () => {
    try {
      const total = enListe ? await proposerListe() : await proposer()
      if (total === 0) toast.info(enListe ? 'Aucun fichier connu ne correspond à ces pièces.' : 'Aucun fichier connu ne correspond — affine le besoin.')
      else if (total !== null) toast.success(`${total} fichier(s) proposé(s) → voir « Documents proposés » à droite.`)
    } catch (e) {
      toast.error(e instanceof RefusEnvoiIa ? e.message : (enListe ? 'Recherche indisponible' : 'Assistant indisponible (Ollama ?)'))
    }
  }

  const onglet = (m: ModeAssistant, libelle: string) => (
    <button type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
      className={`px-2.5 py-1 text-xs rounded-md ${mode === m ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-100'}`}>
      {libelle}
    </button>
  )

  return (
    <div className="space-y-2.5">
      <div role="tablist" aria-label="Entrée de l'assistant" className="flex gap-1">
        {onglet('besoin', 'Depuis une idée (IA)')}
        {onglet('liste', 'Depuis une liste')}
      </div>
      {enListe ? (
        <>
          <p className="text-xs text-gray-500">
            Colle la liste des <strong>pièces</strong>, une par ligne : chacune est cherchée dans la GED,
            <strong> sans IA</strong>. {MAX_PIECES_LISTE} pièces au plus.
          </p>
          <textarea
            value={liste}
            onChange={e => setListe(e.target.value)}
            aria-label="Liste des pièces"
            placeholder={"Ex :\n- Pièce d'identité\n- Justificatif de domicile\n- Avis d'imposition"}
            rows={5}
            className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 resize-none focus:outline-none focus:ring-1 focus:ring-blue-400"
          />
        </>
      ) : (
        <>
          <p className="text-xs text-gray-500">
            Décris ton besoin : l'IA déduit les <strong>pièces attendues</strong> et propose les fichiers connus.
            Les propositions s'affichent dans <strong>« Résultat »</strong> → coche-les pour les ajouter.
          </p>
          <textarea
            value={besoin}
            onChange={e => setBesoin(e.target.value)}
            aria-label="Besoin"
            placeholder="Ex : « j'ai besoin de documents pour un dossier de location », « monter un dossier d'appel d'offres »…"
            rows={3}
            className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 resize-none focus:outline-none focus:ring-1 focus:ring-blue-400"
          />
        </>
      )}
      <button
        type="button"
        onClick={lancer}
        disabled={loading || (enListe ? nbPieces === 0 : besoin.trim().length < 3)}
        className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 disabled:opacity-40"
      >
        {loading ? <Loader2 size={15} className="animate-spin" /> : (enListe ? <ListChecks size={15} /> : <Sparkles size={15} />)}
        {loading ? 'Recherche…' : (enListe ? `Chercher ${nbPieces > 0 ? `${nbPieces} pièce${nbPieces > 1 ? 's' : ''}` : 'les pièces'}` : 'Proposer des documents')}
      </button>
    </div>
  )
}
