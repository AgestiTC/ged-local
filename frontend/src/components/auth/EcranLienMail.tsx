/**
 * Page ouverte par le lien reçu par mail : `/connexion-mail#<jeton>`. Le jeton est dans le fragment (jamais envoyé au
 * serveur par la navigation) et ne sert que sur un CLIC : un antivirus de messagerie qui ouvre le lien ne l'use pas.
 * Il est retiré de la barre d'adresse dès l'ouverture, pour ne pas rester dans l'historique.
 */
import { useEffect, useState } from 'react'
import { LogIn } from 'lucide-react'
import { connexionMailApi } from '../../api/connexionMail'
import Logo from '../layout/Logo'
import { extractApiError } from '../settings/parametresUtils'

export const CHEMIN_LIEN_MAIL = '/connexion-mail'

export default function EcranLienMail({ aller = (url: string) => window.location.assign(url) }: { aller?: (url: string) => void }) {
  const [jeton] = useState(() => window.location.hash.slice(1))
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    if (window.location.hash) window.history.replaceState(null, '', window.location.pathname)
  }, [])

  const connecter = async () => {
    setEnCours(true)
    setErreur(null)
    try {
      aller(await connexionMailApi.connexion(jeton))
    } catch (e) {
      setErreur(extractApiError(e))
      setEnCours(false)
    }
  }

  const refus = erreur ?? (jeton ? null : 'Ce lien est incomplet. Ouvrez-le depuis le mail, ou demandez-en un nouveau.')
  return (
    <main className="min-h-screen flex items-center justify-center bg-gray-50 p-4">
      <div className="bg-white border border-gray-200 rounded-xl shadow-sm max-w-md w-full p-6 text-center space-y-4">
        <Logo size={48} className="mx-auto" />
        <h1 className="text-xl font-bold text-gray-800">Matothèque</h1>
        {refus ? (
          <>
            <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{refus}</p>
            <a href="/" className="inline-block text-sm text-blue-600 hover:underline">Retour à la connexion</a>
          </>
        ) : (
          <>
            <p className="text-sm text-gray-600">Vous avez demandé à vous connecter par mail. Ouvrir votre session sur cet appareil ?</p>
            <button type="button" onClick={() => void connecter()} disabled={enCours}
              className="inline-flex items-center justify-center gap-2 w-full px-4 py-2.5 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-60">
              <LogIn size={16} /> Ouvrir ma session
            </button>
            <p className="text-xs text-gray-500">Vous n'avez rien demandé ? Fermez cette page.</p>
          </>
        )}
      </div>
    </main>
  )
}
