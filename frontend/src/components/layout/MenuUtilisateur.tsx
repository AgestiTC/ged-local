/**
 * Menu du compte de l'en-tête : UN bouton (initiale, nom, ▾), qui ouvre nom et rôle, thème clair / sombre,
 * Apparence, menu en haut ou à gauche, « Mes clés d'accès », « Se déconnecter ».
 * Avant (16/12/2026) : six éléments alignés dans la barre, qui la faisaient passer sur deux lignes.
 * N'apparaît QUE si une personne est connectée (authentification éteinte : rien, comme avant).
 */
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, Fingerprint, LogOut, Moon, Palette, PanelLeft, PanelTop, Sun } from 'lucide-react'
import { useRetourFerme } from '../../hooks/useRetourFerme'
import { useAuthStore } from '../../stores/authStore'
import { useThemeStore } from '../../stores/themeStore'
import { useApparenceStore } from '../../stores/apparenceStore'
import { libelleRole } from '../../utils/acces'
import { clsx } from 'clsx'
import { boutonIntegre, useEntete } from './enteteIntegre'
import BoutonIaDestination from '../ia/BoutonIaDestination'

/** Petit bonnet de Père Noël posé sur l'avatar (SVG inline : la CSP interdit les images externes). */
function BonnetNoel() {
  return (
    <svg data-testid="bonnet-noel" aria-hidden viewBox="0 0 24 16" width="18" height="12"
      className="hidden md:block absolute -top-2 -left-1 -rotate-12 pointer-events-none">
      <path d="M3 14 C4 5 11 1 19 4 C16 5 14 8 14 14 Z" fill="#dc2626" />
      <rect x="2" y="12" width="14" height="4" rx="2" fill="#fff" />
      <circle cx="19.5" cy="4" r="2.5" fill="#fff" />
    </svg>
  )
}

export default function MenuUtilisateur() {
  const { integre, theme: themeSaison } = useEntete()
  const utilisateur = useAuthStore(s => s.utilisateur)
  const authActive = useAuthStore(s => s.authActive)
  const deconnecter = useAuthStore(s => s.deconnecter)
  const [enCours, setEnCours] = useState(false)
  const [ouvert, setOuvert] = useState(false)
  useRetourFerme(ouvert, () => setOuvert(false), 639)
  const { theme, toggle } = useThemeStore()
  const disposition = useApparenceStore(s => s.disposition)
  const setDisposition = useApparenceStore(s => s.setDisposition)
  const bouton = useRef<HTMLButtonElement>(null)

  // Échap ferme et rend le focus au bouton.
  useEffect(() => {
    if (!ouvert) return
    const touche = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOuvert(false); bouton.current?.focus() } }
    document.addEventListener('keydown', touche)
    return () => document.removeEventListener('keydown', touche)
  }, [ouvert])

  if (!authActive || !utilisateur) return null

  const nom = utilisateur.nom || utilisateur.identifiant || 'Utilisateur'
  const initiale = nom.trim().charAt(0).toUpperCase() || '?'
  const fermer = () => setOuvert(false)
  const quitter = () => { setEnCours(true); void deconnecter() }
  const haut = disposition === 'haut'
  const ligne = 'w-full flex items-center gap-2.5 px-3 py-2.5 text-sm text-gray-700 text-left hover:bg-gray-50 disabled:opacity-50'
  return (
    <span className="relative" data-testid="menu-utilisateur">
      <button ref={bouton} type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert} aria-haspopup="menu"
        aria-label={`Mon compte : ${nom}`} title={`${nom} · ${libelleRole(utilisateur.role)}`}
        className={clsx('flex items-center gap-1.5 p-1 pr-1.5 rounded-full hover:bg-gray-100', boutonIntegre(integre), integre && 'md:rounded-md md:pl-1')}>
        <span aria-hidden className={clsx('relative w-6 h-6 rounded-full bg-blue-600 text-white text-xs font-semibold flex items-center justify-center', integre && 'md:w-5 md:h-5 md:text-[11px] md:bg-black/25')}>
          {initiale}
          {integre && themeSaison === 'noel' && <BonnetNoel />}
        </span>
        <span className={clsx('hidden xl:inline text-gray-700 font-medium max-w-[9rem] truncate', integre && 'md:text-white md:text-[11px]')}>{nom}</span>
        <ChevronDown size={13} className={clsx('hidden sm:inline text-gray-400', integre && 'md:text-white/80')} aria-hidden />
      </button>
      {ouvert && (
        <>
          <div className="fixed inset-0 z-40" onClick={fermer} aria-hidden />
          <div role="menu" aria-label="Mon compte"
            className="absolute right-0 top-full mt-1 w-64 bg-white border border-gray-200 rounded-lg shadow-lg z-50 overflow-hidden">
            <p className="px-3 py-2 border-b border-gray-100 text-sm font-medium text-gray-800 truncate">
              {nom} <span className="font-normal text-xs text-gray-500">· {libelleRole(utilisateur.role)}</span>
            </p>
            {/* Téléphone : la bascule IA LOCAL / IA GECO (admin) vit ici, l'en-tête n'a pas la place (24/12/2026).
                Le composant ne rend rien pour un utilisateur. */}
            <div className="sm:hidden px-3 py-2 border-b border-gray-100 flex items-center gap-2 text-xs text-gray-600">
              <span>Destination de l'IA</span><BoutonIaDestination />
            </div>
            <button type="button" role="menuitem" onClick={toggle} className={ligne}>
              {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />} {theme === 'dark' ? 'Thème clair' : 'Thème sombre'}
            </button>
            <Link to="/apparence" role="menuitem" onClick={fermer} className={ligne}><Palette size={16} /> Apparence</Link>
            {/* Menu en haut ou à gauche : ordinateur seulement (sur téléphone, c'est toujours le tiroir). */}
            <button type="button" role="menuitem" onClick={() => { setDisposition(haut ? 'lateral' : 'haut'); fermer() }}
              className={`${ligne} hidden md:flex`}>
              {haut ? <PanelLeft size={16} /> : <PanelTop size={16} />} {haut ? 'Menu à gauche' : 'Menu en haut'}
            </button>
            <Link to="/cles-acces" role="menuitem" onClick={fermer} className={ligne}><Fingerprint size={16} /> Mes clés d'accès</Link>
            <button type="button" role="menuitem" disabled={enCours} onClick={quitter} className={`${ligne} border-t border-gray-100`}>
              <LogOut size={16} /> Se déconnecter
            </button>
          </div>
        </>
      )}
    </span>
  )
}
