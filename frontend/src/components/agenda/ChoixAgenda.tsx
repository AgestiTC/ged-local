/**
 * ChoixAgenda — dans quel agenda poser le rendez-vous
 * ====================================================
 * N'apparaît que s'il y a un vrai choix (au moins deux agendas ouverts à l'écriture) : avec le seul
 * agenda Matothèque, le formulaire reste celui d'avant.
 */
import type { AgendaOuvrable } from '../../utils/agenda'

export default function ChoixAgenda({ agendas, valeur, onChange, className }: {
  agendas: AgendaOuvrable[]; valeur: string | null; onChange: (id: string) => void; className?: string
}) {
  if (agendas.length < 2) return null
  return (
    <label className="text-xs text-gray-500 flex flex-col gap-0.5">Agenda
      <select value={valeur ?? agendas[0].id} onChange={e => onChange(e.target.value)}
        className={className ?? 'w-full border border-gray-200 rounded-md px-2 py-1.5 text-sm bg-white'}>
        {agendas.map(a => (
          <option key={a.id} value={a.id}>{a.libelle}{a.ecriture ? ' (agenda Matothèque)' : ''}</option>
        ))}
      </select>
    </label>
  )
}
