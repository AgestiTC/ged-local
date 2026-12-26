/**
 * Layout principal — menu + Header + contenu.
 * Deux dispositions (thèmes des saisons, étape 3, décision T1) :
 *  - « haut » (défaut) : barre de navigation en haut (BarreNavigation), l'en-tête logé à sa droite ;
 *  - « lateral » : la Sidebar en colonne, comme avant.
 * Sous `md` (tablette/smartphone), dans les deux cas, le menu est le tiroir off-canvas de la Sidebar,
 * ouvert par le bouton burger du Header (avec fond assombri).
 */
import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from './Sidebar'
import Header from './Header'
import BarreNavigation from './BarreNavigation'
import { useApparenceStore } from '../../stores/apparenceStore'
import { useThemeSaison } from '../../hooks/useThemeSaison'
import { Frise } from '../../themes/Frise'
import GenerationGuard from '../reports/GenerationGuard'
import BandeauMiseAJour from './BandeauMiseAJour'
import MessageErreurIa from '../ia/MessageErreurIa'
import { useSuiviIaDestination } from '../../hooks/useSuiviIaDestination'
import { useRetourFerme } from '../../hooks/useRetourFerme'
import { useAuthStore } from '../../stores/authStore'
import { cheminFermeEnfant, cheminReserveAdmin, estAdmin, estEnfant } from '../../utils/acces'
import { moduleDuChemin } from './menuDefinition'

export default function MainLayout() {
  const [drawerOpen, setDrawerOpen] = useState(false)
  useRetourFerme(drawerOpen, () => setDrawerOpen(false), 767)
  useSuiviIaDestination()   // destination de l'IA : lue au montage, relue toutes les 45 s et au retour de focus
  const location = useLocation()
  // Confort : une page réservée aux admins n'est pas ouverte pour rien au rôle utilisateur (le serveur refuse de toute façon).
  const reservee = useAuthStore(s => !estAdmin(s)) && cheminReserveAdmin(location.pathname)
  // Même confort pour le rôle « enfant » : modules du foyer (le serveur répond 403).
  const fermeeEnfant = useAuthStore(s => estEnfant(s)) && cheminFermeEnfant(location.pathname)
  // Menu fermé à cette personne (plan menus par personne) : la page ne s'ouvre pas, le serveur répond 403.
  const moduleFerme = useAuthStore(s => {
    if (estAdmin(s)) return false
    const m = moduleDuChemin(location.pathname)
    return m !== null && s.modulesFermes.includes(m)
  })

  // Referme le tiroir à chaque navigation (sur mobile, on clique un lien → on veut voir la page).
  useEffect(() => { setDrawerOpen(false) }, [location.pathname])
  const haut = useApparenceStore(s => s.disposition === 'haut')
  // Thème des saisons du jour (couleurs posées sur <html>) ; frise selon les préférences, neige/confettis
  // et scènes dans la barre du haut seulement (jamais sur tout l'écran : demande du 16/12/2026).
  const theme = useThemeSaison()
  const frise = useApparenceStore(s => s.frise)
  const animations = useApparenceStore(s => s.animations)
  const scenes = useApparenceStore(s => s.scenes)
  const burger = () => setDrawerOpen(o => !o)

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Fond assombri (mobile uniquement, quand le tiroir est ouvert) */}
      {drawerOpen && (
        <div className="fixed inset-0 z-30 bg-black/40 md:hidden" onClick={() => setDrawerOpen(false)} aria-hidden />
      )}
      {/* Barre en haut : la Sidebar n'est plus que le tiroir du téléphone (cachée dès `md`). */}
      <Sidebar drawerOpen={drawerOpen} onClose={() => setDrawerOpen(false)} tiroirSeulement={haut} />
      <div className="flex flex-col flex-1 overflow-hidden min-w-0">
        {haut
          ? <BarreNavigation theme={theme} particules={animations} scenes={scenes}><Header integre theme={theme} onBurger={burger} /></BarreNavigation>
          : <Header onBurger={burger} />}
        {frise && <Frise theme={theme} />}
        {/* Bascule refusée (403/422…) : message du serveur, persistant et effaçable. */}
        <MessageErreurIa />
        <main className="flex-1 overflow-auto bg-gray-50">
          {reservee ? (
            <p className="p-8 text-sm text-gray-600">Cette page est réservée aux administrateurs.</p>
          ) : fermeeEnfant ? (
            <p className="p-8 text-sm text-gray-600">Cette page est réservée aux adultes du foyer.</p>
          ) : moduleFerme ? (
            <p className="p-8 text-sm text-gray-600">Ce menu n'est pas ouvert pour vous. Demandez à un administrateur.</p>
          ) : <Outlet />}
        </main>
      </div>
      {/* Avertit tant qu'un rapport se génère (SSE lié à l'onglet) */}
      <GenerationGuard />
      {/* Prévient qu'une version plus récente est servie — sans recharger de force. */}
      <BandeauMiseAJour />
    </div>
  )
}
