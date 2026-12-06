/**
 * Mes clés d'accès — `/cles-acces`, ouvert à toute personne connectée (Paramètres est réservé aux administrateurs).
 * On y vient par le menu utilisateur de l'en-tête.
 */
import { Fingerprint } from 'lucide-react'
import MesClesAcces from '../components/settings/MesClesAcces'

export default function ClesAccesPage() {
  return (
    <div className="max-w-3xl mx-auto p-4 md:p-6">
      <h1 className="text-xl font-semibold text-gray-800 flex items-center gap-2">
        <Fingerprint size={20} className="text-indigo-600" /> Mes clés d'accès
      </h1>
      <div className="mt-4 bg-white border border-gray-200 rounded-lg p-4">
        <MesClesAcces />
      </div>
    </div>
  )
}
