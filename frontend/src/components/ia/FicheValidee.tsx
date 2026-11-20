/**
 * FicheValidee — « Déjà répondu le …, d'après … » (plan RAG, B5).
 *
 * Une réponse marquée 👍 ou corrigée devient une fiche réponse ; quand une question proche revient,
 * elle est proposée en tête — dans le chat (l'IA s'en est servie) et en mode Question (avec son texte).
 * Elle n'apparaît que si ses sources n'ont pas changé depuis la validation.
 */
import { Pin } from 'lucide-react'

export interface FicheAffichee {
  date: string | null
  corrigee: boolean
  /** Noms des sources (chat) ou sources complètes (mode Question). */
  sources: (string | { nom?: string | null })[]
  /** Texte de la réponse validée — affiché en mode Question ; le chat l'a déjà donné à l'IA. */
  reponse?: string
}

const dateFr = (iso: string | null) => {
  if (!iso || iso.length < 10) return ''
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`
}

export default function FicheValidee({ fiche }: { fiche: FicheAffichee }) {
  const noms = fiche.sources.map(s => (typeof s === 'string' ? s : s.nom || '?')).filter(Boolean)
  return (
    <div data-testid="fiche-validee"
      className="mb-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs text-emerald-800"
      title="Réponse marquée utile (ou corrigée) pour une question proche ; ses sources n'ont pas changé depuis.">
      <p className="flex flex-wrap items-center gap-1">
        <Pin size={11} className="shrink-0" />
        <span className="font-medium">Déjà répondu{fiche.date ? ` le ${dateFr(fiche.date)}` : ''}</span>
        {fiche.corrigee && <span>(réponse corrigée)</span>}
        {noms.length > 0 && <span className="text-emerald-700">— d'après {noms.join(', ')}</span>}
      </p>
      {fiche.reponse && <p className="mt-1 whitespace-pre-wrap text-sm text-gray-800">{fiche.reponse}</p>}
    </div>
  )
}
