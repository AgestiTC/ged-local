/**
 * Écran « Se connecter » — plein écran, affiché quand l'authentification est active et qu'aucune
 * session n'est ouverte (ou qu'un 401 est tombé). Un simple LIEN (navigation complète) vers
 * /api/auth/login, avec retour sur la page d'origine. Quand une clé d'accès est utilisable ici (route TLS,
 * navigateur récent), elle devient le bouton principal et le compte du NAS passe juste dessous.
 *
 * Route HTTP du LAN : le cookie de liaison et la redirection SSO ne marchent que par la route TLS ;
 * si l'adresse de connexion (issue de /api/auth/me) est en https, le lien y renvoie.
 */
import { BookOpen, LogIn } from 'lucide-react'
import { authApi } from '../../api'
import { useAuthStore } from '../../stores/authStore'
import { messageErreurAuth, urlConnexion } from '../../utils/acces'
import { lienAideWiki } from '../../utils/aideWiki'
import { clesPossibles } from '../../utils/clesAcces'
import Logo from '../layout/Logo'
import BoutonCleAcces from './BoutonCleAcces'
import DemandeLienMail from './DemandeLienMail'

// Page « Se connecter à Matothèque » du wiki, trouvée par son titre (aucun identifiant figé).
const PAGE_AIDE = 'Se connecter à Matothèque'

export default function EcranConnexion() {
  const adresseConnexion = useAuthStore(s => s.adresseConnexion)
  const wikiUrl = useAuthStore(s => s.wikiUrl)
  const connexionMail = useAuthStore(s => s.connexionMail)
  const sessionExpiree = useAuthStore(s => s.sessionExpiree)
  const { pathname, search, protocol } = window.location
  const { url, versRouteTls } = urlConnexion({
    baseApi: authApi.urlBase(), adresseConnexion, protocole: protocol, pathname, search,
  })
  const erreur = messageErreurAuth(new URLSearchParams(search).get('auth_erreur'))
  const aide = lienAideWiki(wikiUrl, PAGE_AIDE)
  const parCle = clesPossibles(adresseConnexion)

  return (
    <main className="min-h-screen flex items-center justify-center bg-gray-50 p-4">
      <div className="bg-white border border-gray-200 rounded-xl shadow-sm max-w-md w-full p-6 text-center space-y-4">
        <Logo size={48} className="mx-auto" />
        <h1 className="text-xl font-bold text-gray-800">Matothèque</h1>
        <p className="text-sm text-gray-600">
          {parCle ? 'Connectez-vous pour continuer.' : 'Connectez-vous avec votre compte du NAS pour continuer.'}
        </p>
        {sessionExpiree && !erreur && (
          <p role="status" className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
            Votre session a expiré, reconnectez-vous.
          </p>
        )}
        {erreur && (
          <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{erreur}</p>
        )}
        {versRouteTls && (
          <p className="text-xs text-gray-500">
            Vous êtes sur l'adresse non chiffrée (http). La connexion passe par l'adresse sécurisée
            {' '}<strong>{adresseConnexion}</strong> : vous y serez renvoyé, puis ramené sur cette page.
          </p>
        )}
        {parCle && <BoutonCleAcces />}
        <a href={url}
          className={`inline-flex items-center justify-center gap-2 w-full px-4 py-2.5 text-sm font-medium rounded-lg ${parCle
            ? 'border border-gray-300 text-gray-700 hover:bg-gray-50' : 'bg-blue-600 text-white hover:bg-blue-700'}`}>
          <LogIn size={16} /> {parCle ? 'Se connecter avec le compte du NAS' : 'Se connecter'}
        </a>
        {connexionMail && <DemandeLienMail />}
        <details className="text-left text-xs text-gray-600">
          <summary className="cursor-pointer text-gray-500 hover:text-gray-700 text-center">Besoin d'aide ?</summary>
          <ul className="mt-2 space-y-1.5 list-disc pl-4">
            {parCle && <li>Clé d'accès (empreinte, visage ou code de l'appareil) : connectez-vous d'abord avec le compte du
              {' '}NAS, puis ajoutez-la par l'icône d'empreinte, en haut à droite.</li>}
            {connexionMail && <li>Lien par mail : pour les personnes qui ont déjà ajouté leur adresse (icône d'empreinte, en
              {' '}haut à droite, une fois connecté).</li>}
            <li>Même identifiant et même mot de passe que sur le NAS (Matothèque n'en garde aucun).</li>
            <li>La session dure 12 h sans activité, 7 jours au plus : ensuite, reconnectez-vous.</li>
            <li>« Aucun groupe autorisé » : un administrateur doit vous ajouter à <code>matotheque-admin</code> ou
              {' '}<code>matotheque-utilisateurs</code> sur le NAS.</li>
            <li>« Ne répond pas » : le NAS est peut-être éteint ou en redémarrage, réessayez dans quelques minutes.</li>
          </ul>
          {aide && (
            <a href={aide} target="_blank" rel="noopener noreferrer"
              className="mt-2 inline-flex items-center gap-1 text-blue-600 hover:underline">
              <BookOpen size={12} /> Aide détaillée dans le wiki
            </a>
          )}
        </details>
      </div>
    </main>
  )
}
