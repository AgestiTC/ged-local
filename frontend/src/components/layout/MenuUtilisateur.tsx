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

export default function MenuUtilisateur() {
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
        className="flex items-center gap-1.5 p-1 pr-1.5 rounded-full hover:bg-gray-100">
        <span aria-hidden className="w-6 h-6 rounded-full bg-blue-600 text-white text-xs font-semibold flex items-center justify-center">
          {initiale}
        </span>
        <span className="hidden xl:inline text-gray-700 font-medium max-w-[9rem] truncate">{nom}</span>
        <ChevronDown size={13} className="hidden sm:inline text-gray-400" aria-hidden />
      </button>
      {ouvert && (
        <>
          <div className="fixed inset-0 z-40" onClick={fermer} aria-hidden />
          <div role="menu" aria-label="Mon compte"
            className="absolute right-0 top-full mt-1 w-64 bg-white border border-gray-200 rounded-lg shadow-lg z-50 overflow-hidden">
            <p className="px-3 py-2 border-b border-gray-100 text-sm font-medium text-gray-800 truncate">
              {nom} <span className="font-normal text-xs text-gray-500">· {libelleRole(utilisateur.role)}</span>
            </p>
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
