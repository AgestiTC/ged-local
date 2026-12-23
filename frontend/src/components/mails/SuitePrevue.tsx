/**
 * Suite prévue d'un mail (plan mails-traitement-automatique, étape 1) : ce que Matothèque ferait seule d'après
 * la catégorie et le statut proposé, pourquoi, et l'état de chaque action. À l'étape 1 tout est « à blanc » :
 * la ligne montre, rien n'est fait. Une action « à décider » (confiance sous le seuil, cas nouveau) attend
 * la personne ; les boutons « Faire quand même » / « Ne rien faire » arrivent à l'étape 5.
 */
import { Wand2 } from 'lucide-react'
import { clsx } from 'clsx'
import type { MailResume } from '../../api'
import { ACTIONS_MAIL, ETATS_SUITE } from '../../utils/mails'

export default function SuitePrevue({ m, mode }: { m: MailResume; mode?: 'eteint' | 'a_blanc' | 'actif' }) {
  const suite = m.suite ?? []
  if (!suite.length || m.indesirable) return null
  const aBlanc = mode !== 'actif' || suite.every(s => s.mode === 'a_blanc')
  return (
    <div role="status" aria-label="Suite prévue"
      className="mx-4 mt-2 text-xs rounded-md border border-violet-200 bg-violet-50 text-violet-950 px-3 py-1.5 flex flex-col gap-1">
      <div className="flex items-center gap-1.5 font-medium">
        <Wand2 size={13} className="shrink-0" />
        Suite prévue
        {aBlanc && <span className="font-normal text-violet-700">— à blanc : rien n'est fait, Matothèque montre ce qu'elle ferait</span>}
      </div>
      <ul className="flex flex-col gap-0.5">
        {suite.map(s => {
          const etat = ETATS_SUITE[s.etat] ?? { label: s.etat, cls: 'bg-gray-100 text-gray-600' }
          return (
            <li key={s.id} className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <span className={clsx('px-1.5 py-0.5 rounded text-[11px]', etat.cls)}>{etat.label}</span>
              <span className="font-medium">{s.libelle || ACTIONS_MAIL[s.action] || s.action}</span>
              {s.raison && <span className="text-violet-800/80">({s.raison})</span>}
              {s.confiance != null && s.etat === 'a_decider' && (
                <span className="text-[11px] text-violet-700" title="Confiance du tri ou de la proposition">confiance {Math.round(s.confiance * 100)} %</span>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
