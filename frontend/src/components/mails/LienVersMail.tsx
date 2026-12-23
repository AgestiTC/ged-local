/**
 * LienVersMail — « Depuis le mail … » sous un RDV ou une tâche créé depuis un mail (D5c / D6c).
 * Cliquable tant que le mail est dans le cache de Mes mails ; sinon le texte seul (objet, expéditeur).
 * `propose` (traitement automatique, étape 3) : créé par Matothèque seule — on le dit, et où le refuser.
 */
import { Link } from 'react-router-dom'
import { Mail } from 'lucide-react'
import type { LienMail } from '../../api'

export default function LienVersMail({ lien, compact = false }: { lien: LienMail; compact?: boolean }) {
  const qui = lien.expediteur_nom || lien.expediteur
  const texte = `${lien.objet || '(sans objet)'}${qui ? ` — ${qui}` : ''}`
  return (
    <span className={compact ? 'flex items-center gap-1 text-[11px] text-gray-500 min-w-0'
      : 'flex items-center gap-1.5 text-xs text-gray-600 min-w-0'}>
      <Mail size={compact ? 11 : 13} className="shrink-0 text-gray-400" />
      {lien.propose && (
        <span className="shrink-0 rounded bg-violet-100 text-violet-800 px-1 py-px text-[10px] uppercase tracking-wide"
          title="Créé par Matothèque depuis ce mail (traitement automatique). À refuser depuis Mes mails › suite prévue.">
          proposé par Matothèque
        </span>
      )}
      <span className="shrink-0">Depuis le mail</span>
      {lien.mail_id
        ? <Link to={`/mails?mail=${lien.mail_id}`} className="truncate text-blue-700 hover:underline" title={texte}>{texte}</Link>
        : <span className="truncate" title={`${texte} (ce mail n’est plus dans Mes mails)`}>{texte}</span>}
    </span>
  )
}
