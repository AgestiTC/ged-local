/**
 * Tri d'un mail dans le volet de lecture (plan mails-tri-pj, M4).
 *
 * - La catégorie (liste fermée D-10), qui l'a posée (règle, IA locale, vous), et un choix pour la corriger.
 * - Le statut PROPOSÉ par une règle ou l'IA, tant que la personne n'a rien posé : « Confirmer » le pose,
 *   « Rien à faire » le retire. Corriger la catégorie ou le statut fige le tri du mail et sert d'exemple à
 *   l'IA locale pour les suivants. Rien n'est écrit dans la boîte.
 */
import { useState } from 'react'
import { Sparkles } from 'lucide-react'
import { extractApiError, mailApi, type MailResume, type MailStatut } from '../../api'
import { useToast } from '../common/Toast'
import { CHOIX_CATEGORIES, STATUTS_MAIL, origineTri } from '../../utils/mails'

export default function TriMail({ m, onStatut, onChange }: {
  m: MailResume
  onStatut: (id: string, s: MailStatut | null) => void
  onChange: (r: MailResume) => void
}) {
  const toast = useToast()
  const [envoi, setEnvoi] = useState(false)
  if (m.indesirable) return null      // un indésirable n'est pas trié (M2 s'en charge)

  const choisir = async (categorie: string) => {
    if (!categorie || categorie === m.categorie) return
    setEnvoi(true)
    try {
      onChange(await mailApi.poserCategorie(m.id, categorie))
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnvoi(false)
    }
  }

  const enAttente = !m.categorie && !m.categorie_par && m.indesirable_par !== 'douteux'
  const origine = origineTri(m.categorie_par)
  // « IA locale : … » : l'origine est déjà dite, on ne garde que l'indice lu.
  const raison = m.categorie_par === 'utilisateur' ? '' : (m.tri_raison ?? '').replace(/^IA locale\s*:\s*/, '')
  const propose = !m.statut && m.statut_propose ? m.statut_propose : null

  return (
    <div className="mx-4 mt-2 flex flex-col gap-1.5">
      <div className="flex flex-wrap items-center gap-2 text-[11px] text-gray-500">
        <label className="flex items-center gap-1">
          Catégorie
          <select value={m.categorie ?? ''} disabled={envoi} onChange={e => choisir(e.target.value)}
            aria-label="Catégorie du mail" title={m.tri_raison ?? undefined}
            className="text-xs border border-gray-200 rounded-md px-1.5 py-0.5 bg-white text-gray-700">
            {!m.categorie && <option value="">{enAttente ? "En attente de l'IA locale…" : '— à choisir —'}</option>}
            {m.categorie && !CHOIX_CATEGORIES.some(c => c.code === m.categorie) && <option value={m.categorie}>{m.categorie}</option>}
            {CHOIX_CATEGORIES.map(c => <option key={c.code} value={c.code}>{c.label}</option>)}
          </select>
        </label>
        {origine && <span title={m.tri_raison ?? undefined}>par {origine}{raison ? ` — ${raison}` : ''}</span>}
      </div>
      {propose && (
        <div role="status" className="text-xs rounded-md border border-dashed border-sky-300 bg-sky-50 text-sky-900 px-3 py-1.5 flex flex-wrap items-center gap-2">
          <Sparkles size={13} className="shrink-0" />
          <span className="flex-1 min-w-[160px]">
            Proposé : <strong>{STATUTS_MAIL[propose].label}</strong>
            {m.categorie_par === 'regle' ? ' (règle)' : m.categorie_par === 'ia' ? ' (IA locale)' : ''}
          </span>
          <button type="button" onClick={() => onStatut(m.id, propose)}
            className="text-xs px-2 py-0.5 rounded-md border border-sky-300 bg-white hover:bg-sky-100">Confirmer</button>
          <button type="button" onClick={() => onStatut(m.id, null)}
            className="text-xs px-2 py-0.5 rounded-md border border-gray-200 bg-white text-gray-700 hover:bg-gray-50">Rien à faire</button>
        </div>
      )}
    </div>
  )
}
