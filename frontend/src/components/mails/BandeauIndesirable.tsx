/**
 * Bandeau « Indésirable — pourquoi » du volet de lecture (plan mails-tri-pj, M2).
 *
 * Dit le verdict et sa raison (règle, IA locale, liste de l'utilisateur), et offre les deux gestes :
 * « Ce n'est pas indésirable » (liste blanche de l'expéditeur) et « Toujours indésirable » (liste
 * noire). Les autres mails de l'expéditeur sont rejugés côté serveur ; RIEN n'est déplacé dans la boîte.
 */
import { useState } from 'react'
import { ShieldAlert, ShieldCheck, ShieldQuestion } from 'lucide-react'
import { extractApiError, mailApi, type MailResume } from '../../api'
import { useToast } from '../common/Toast'

export default function BandeauIndesirable({ m, onChange }: { m: MailResume; onChange: () => void }) {
  const toast = useToast()
  const [envoi, setEnvoi] = useState(false)

  const juger = async (indesirable: boolean) => {
    setEnvoi(true)
    try {
      const r = await mailApi.jugerIndesirable(m.id, indesirable)
      const autres = r.rejuges ? ` — ${r.rejuges} autre${r.rejuges > 1 ? 's' : ''} mail${r.rejuges > 1 ? 's' : ''} rejugé${r.rejuges > 1 ? 's' : ''}` : ''
      toast.success(indesirable
        ? `${r.motif} sera toujours indésirable${autres}`
        : `${r.motif} ne sera plus jamais indésirable${autres}`)
      onChange()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnvoi(false)
    }
  }

  const bouton = (indesirable: boolean, texte: string) => (
    <button type="button" disabled={envoi} onClick={() => juger(indesirable)}
      className="text-xs px-2 py-1 rounded-md border border-gray-200 bg-white text-gray-700 hover:bg-gray-50 disabled:opacity-60">
      {texte}
    </button>
  )

  if (m.indesirable) {
    return (
      <div role="status" className="mx-4 mt-2 text-xs rounded-md border border-red-200 bg-red-50 text-red-800 px-3 py-2 flex flex-wrap items-center gap-2">
        <ShieldAlert size={14} className="shrink-0" />
        <span className="flex-1 min-w-[180px]">
          <strong>Indésirable</strong>{m.indesirable_raison ? ` — ${m.indesirable_raison}` : ''}
        </span>
        {m.indesirable_par !== 'utilisateur' && bouton(false, "Ce n'est pas indésirable")}
        {m.indesirable_par !== 'utilisateur' && bouton(true, 'Toujours indésirable')}
        {m.indesirable_par === 'utilisateur' && bouton(false, "Finalement, ce n'est pas indésirable")}
      </div>
    )
  }
  if (m.indesirable_par === 'douteux') {
    return (
      <div role="status" className="mx-4 mt-2 text-xs rounded-md border border-amber-200 bg-amber-50 text-amber-800 px-3 py-2 flex flex-wrap items-center gap-2">
        <ShieldQuestion size={14} className="shrink-0" />
        <span className="flex-1 min-w-[180px]">
          <strong>À vérifier</strong> — {m.indesirable_raison ?? 'indice faible'} ; l'IA locale va trancher.
        </span>
        {bouton(false, "Ce n'est pas indésirable")}
        {bouton(true, 'Toujours indésirable')}
      </div>
    )
  }
  // Mail sain : le geste « Toujours indésirable » reste à portée, discret ; et un mail sorti du Spam du
  // fournisseur le dit (il y est toujours, Matothèque ne déplace rien).
  return (
    <div className="mx-4 mt-2 text-[11px] text-gray-500 flex flex-wrap items-center gap-2">
      {m.dossier === 'Spam' && (
        <span className="flex items-center gap-1">
          <ShieldCheck size={12} className="text-emerald-600" />
          Rangé en Spam par votre fournisseur, gardé ici{m.indesirable_raison ? ` (${m.indesirable_raison})` : ''}.
        </span>
      )}
      <span className="ml-auto" />
      {m.indesirable_par !== 'utilisateur' && bouton(true, 'Toujours indésirable')}
    </div>
  )
}
