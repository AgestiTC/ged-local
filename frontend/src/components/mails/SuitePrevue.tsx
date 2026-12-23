/**
 * Suite prévue d'un mail (plan mails-traitement-automatique, étapes 1 et 2) : ce que Matothèque ferait — ou a fait —
 * d'après la catégorie et le statut proposé, pourquoi, et l'état de chaque action. À blanc, la ligne montre, rien
 * n'est fait. En mode actif, les actions sans risque (« marquer traité », pièce jointe d'un expéditeur déjà validé)
 * sont FAITES et chacune porte un bouton « Annuler » qui remet tout en place. Une action « à décider » attend la
 * personne ; les boutons « Faire quand même » / « Ne rien faire » arrivent à l'étape 5.
 */
import { Undo2, Wand2 } from 'lucide-react'
import { clsx } from 'clsx'
import type { MailResume, MailSuiteAction } from '../../api'
import { ACTIONS_MAIL, ETATS_SUITE, dateCourte } from '../../utils/mails'

/** Ce que défait « Annuler », dit avant le clic. */
export function explicationAnnuler(s: MailSuiteAction): string {
  if (s.action === 'ranger_piece') return 'Remet la pièce « à ranger » : le fichier écrit part en quarantaine (DOUBLON-MATOTEQUE), sa fiche est retirée.'
  if (s.action === 'marquer_traite') return 'Le statut proposé redevient ce qu\'il était avant.'
  return 'Annule cette suite.'
}

export default function SuitePrevue({ m, mode, onAnnuler }: {
  m: MailResume; mode?: 'eteint' | 'a_blanc' | 'actif'
  /** Étape 2 : défaire une suite faite. Sans lui, pas de bouton. */
  onAnnuler?: (s: MailSuiteAction) => void
}) {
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
              {s.etat === 'faite' && s.faite_le && <span className="text-[11px] text-violet-700">le {dateCourte(s.faite_le)}</span>}
              {s.etat === 'faite' && onAnnuler && (
                <button type="button" onClick={() => onAnnuler(s)} title={explicationAnnuler(s)}
                  className="inline-flex items-center gap-1 text-[11px] text-violet-800 underline underline-offset-2 hover:text-violet-950">
                  <Undo2 size={11} /> Annuler
                </button>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
