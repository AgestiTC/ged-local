/**
 * « Se connecter avec une clé d'accès » — bouton principal de l'écran de connexion, quand c'est possible.
 * Annuler dans la fenêtre du système ne dit rien ; un vrai refus affiche le message du serveur.
 */
import { useState } from 'react'
import { Fingerprint } from 'lucide-react'
import { clesAccesApi } from '../../api/clesAcces'
import { retourDepuis } from '../../utils/acces'
import { messageEchecCle, presenterCle } from '../../utils/clesAcces'

export default function BoutonCleAcces({ aller = (url: string) => window.location.assign(url) }: { aller?: (url: string) => void }) {
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)

  const connecter = async () => {
    setEnCours(true)
    setErreur(null)
    try {
      const { pathname, search } = window.location
      const options = await clesAccesApi.optionsConnexion(retourDepuis(pathname, search))
      // Navigation complète, comme au retour du SSO : l'application repart avec la session.
      aller(await clesAccesApi.connexion(await presenterCle(options)))
    } catch (e) {
      setErreur(messageEchecCle(e))
      setEnCours(false)
    }
  }

  return (
    <>
      {erreur && (
        <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{erreur}</p>
      )}
      <button type="button" onClick={() => void connecter()} disabled={enCours}
        className="inline-flex items-center justify-center gap-2 w-full px-4 py-2.5 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-60">
        <Fingerprint size={16} /> Se connecter avec une clé d'accès
      </button>
    </>
  )
}
