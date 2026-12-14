/**
 * Layout principal — Sidebar + Header + contenu.
 * Responsive : au-delà de `md` la sidebar est fixe ; en dessous (tablette/smartphone) elle
 * devient un tiroir off-canvas ouvert par le bouton burger du Header (avec fond assombri).
 */
import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from './Sidebar'
import Header from './Header'
import GenerationGuard from '../reports/GenerationGuard'
import BandeauMiseAJour from './BandeauMiseAJour'
import MessageErreurIa from '../ia/MessageErreurIa'
import { useSuiviIaDestination } from '../../hooks/useSuiviIaDestination'
import { useRetourFerme } from '../../hooks/useRetourFerme'
import { useAuthStore } from '../../stores/authStore'
import { cheminFermeEnfant, cheminReserveAdmin, estAdmin, estEnfant } from '../../utils/acces'

export default function MainLayout() {
  const [drawerOpen, setDrawerOpen] = useState(false)
  useRetourFerme(drawerOpen, () => setDrawerOpen(false), 767)
  useSuiviIaDestination()   // destination de l'IA : lue au montage, relue toutes les 45 s et au retour de focus
  const location = useLocation()
  // Confort : une page réservée aux admins n'est pas ouverte pour rien au rôle utilisateur (le serveur refuse de toute façon).
  const reservee = useAuthStore(s => !estAdmin(s)) && cheminReserveAdmin(location.pathname)
  // Même confort pour le rôle « enfant » : modules du foyer (le serveur répond 403).
  const fermeeEnfant = useAuthStore(s => estEnfant(s)) && cheminFermeEnfant(location.pathname)

  // Referme le tiroir à chaque navigation (sur mobile, on clique un lien → on veut voir la page).
  useEffect(() => { setDrawerOpen(false) }, [location.pathname])

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Fond assombri (mobile uniquement, quand le tiroir est ouvert) */}
      {drawerOpen && (
        <div className="fixed inset-0 z-30 bg-black/40 md:hidden" onClick={() => setDrawerOpen(false)} aria-hidden />
      )}
      <Sidebar drawerOpen={drawerOpen} onClose={() => setDrawerOpen(false)} />
      <div className="flex flex-col flex-1 overflow-hidden min-w-0">
        <Header onBurger={() => setDrawerOpen(o => !o)} />
        {/* Bascule refusée (403/422…) : message du serveur, persistant et effaçable. */}
        <MessageErreurIa />
        <main className="flex-1 overflow-auto bg-gray-50">
          {reservee ? (
            <p className="p-8 text-sm text-gray-600">Cette page est réservée aux administrateurs.</p>
          ) : fermeeEnfant ? (
            <p className="p-8 text-sm text-gray-600">Cette page est réservée aux adultes du foyer.</p>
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
