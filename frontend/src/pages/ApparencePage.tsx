/**
 * Apparence — `/apparence`, ouvert à toute personne (Paramètres est réservé aux administrateurs).
 * On y vient par le menu du compte ; l'administrateur a la même chose dans Paramètres › Système › Apparence.
 */
import { Palette } from 'lucide-react'
import ReglagesApparence from '../components/settings/ReglagesApparence'

export default function ApparencePage() {
  return (
    <div className="max-w-4xl mx-auto p-4 md:p-6">
      <h1 className="text-xl font-semibold text-gray-800 flex items-center gap-2">
        <Palette size={20} className="text-blue-600" /> Apparence
      </h1>
      <div className="mt-4"><ReglagesApparence /></div>
    </div>
  )
}
