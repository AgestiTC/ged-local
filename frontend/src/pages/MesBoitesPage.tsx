/**
 * Mes boîtes mail — `/mails/boites` (29/11/2026).
 *
 * Les boîtes sont PERSONNELLES (décision du 25/11) : chacun ajoute la sienne et règle sa signature. Paramètres
 * étant réservé aux administrateurs, l'écran « Boîtes mail » est servi ici, ouvert à tous. Les administrateurs
 * le retrouvent aussi dans Paramètres › Boîtes mail, avec l'encart « Application Microsoft » en plus.
 */
import { Link } from 'react-router-dom'
import { ArrowLeft, Inbox } from 'lucide-react'
import BoitesMail from '../components/settings/BoitesMail'

export default function MesBoitesPage() {
  return (
    <div className="max-w-4xl mx-auto p-4 md:p-6">
      <Link to="/mails" className="inline-flex items-center gap-1 max-lg:py-3 max-lg:pr-4 text-xs text-gray-500 hover:text-teal-700">
        <ArrowLeft size={13} /> Mes mails
      </Link>
      <h1 className="mt-2 text-xl font-semibold text-gray-800 flex items-center gap-2">
        <Inbox size={20} className="text-teal-600" /> Mes boîtes mail
      </h1>
      <p className="mt-1 text-sm text-gray-500">
        Une boîte n'est visible que par vous, sauf si vous la partagez : ajoutez-en une, testez-la, réglez la
        signature de vos mails, ouvrez-la à une autre personne du foyer.
      </p>
      <div className="mt-4 bg-white border border-gray-200 rounded-lg p-4">
        <BoitesMail />
      </div>
    </div>
  )
}
