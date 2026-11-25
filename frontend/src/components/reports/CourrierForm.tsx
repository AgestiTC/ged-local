/**
 * CourrierForm — les champs de la tuile « Courrier / mail » de Créer (25/11/2026).
 *
 * Ce qui fait un courrier, en plus de la demande (champ « Ce que le courrier doit dire ») :
 * courrier ou mail, destinataire, objet, ton. L'expéditeur n'est pas demandé ici : il vient de
 * « Vos coordonnées » (Paramètres), saisies une fois. Un champ laissé vide n'est pas inventé par
 * l'IA : elle écrit un repère entre crochets ([date], [destinataire]…) à compléter.
 */
import { clsx } from 'clsx'
import { Mail, FileText } from 'lucide-react'
import { useReportStore } from '../../stores/reportStore'
import type { CourrierChamps } from '../../types'

const TONS: { value: CourrierChamps['ton']; label: string }[] = [
  { value: 'formel', label: 'Formel (vouvoiement)' },
  { value: 'cordial', label: 'Cordial' },
  { value: 'neutre', label: 'Neutre, factuel' },
]

export default function CourrierForm() {
  const { courrier, setCourrier } = useReportStore()

  return (
    <div className="flex flex-col gap-3 text-sm">
      <div className="flex rounded-lg border border-gray-200 p-0.5 bg-gray-50 text-xs self-start" role="radiogroup"
           aria-label="Courrier ou mail">
        {([
          { value: 'courrier', label: 'Courrier', Icon: FileText },
          { value: 'mail', label: 'Mail', Icon: Mail },
        ] as const).map(({ value, label, Icon }) => (
          <button key={value} type="button" role="radio" aria-checked={courrier.genre === value}
            onClick={() => setCourrier({ genre: value })}
            className={clsx('flex items-center gap-1.5 px-3 py-1.5 rounded-md font-medium transition-colors',
              courrier.genre === value ? 'bg-white text-blue-700 shadow-sm' : 'text-gray-500 hover:text-gray-700')}>
            <Icon size={13} /> {label}
          </button>
        ))}
      </div>

      <label className="flex flex-col gap-1">
        <span className="text-xs font-medium text-gray-600">Destinataire</span>
        <input type="text" value={courrier.destinataire} maxLength={500}
          onChange={e => setCourrier({ destinataire: e.target.value })}
          placeholder={courrier.genre === 'mail' ? 'Ex. : le service RH de mon employeur'
            : 'Ex. : Service des ressources humaines, Société X, adresse…'}
          className="border border-gray-200 rounded-md px-2.5 py-1.5 text-sm" />
      </label>

      <label className="flex flex-col gap-1">
        <span className="text-xs font-medium text-gray-600">Objet</span>
        <input type="text" value={courrier.objet} maxLength={300}
          onChange={e => setCourrier({ objet: e.target.value })}
          placeholder="Ex. : Demande d'aménagement d'horaires"
          className="border border-gray-200 rounded-md px-2.5 py-1.5 text-sm" />
      </label>

      <label className="flex flex-col gap-1">
        <span className="text-xs font-medium text-gray-600">Ton</span>
        <select value={courrier.ton} onChange={e => setCourrier({ ton: e.target.value as CourrierChamps['ton'] })}
          className="border border-gray-200 rounded-md px-2.5 py-1.5 text-sm bg-white">
          {TONS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
      </label>

      <p className="text-xs text-gray-400 leading-relaxed">
        L'expéditeur vient de <strong>Paramètres › Vos coordonnées</strong>. Ce qui n'est pas renseigné
        n'est pas inventé : l'IA laisse un repère entre crochets, à compléter avant l'envoi.
      </p>
    </div>
  )
}
