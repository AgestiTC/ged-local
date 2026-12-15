/**
 * Menu utilisateur de l'en-tête : nom, rôle, « Mes clés d'accès » (ouvert à tous), « Se déconnecter ».
 * Sur téléphone, ces entrées (et le thème clair / sombre) sont repliées derrière l'icône du compte.
 * N'apparaît QUE si une personne est connectée (authentification éteinte : rien, comme avant).
 */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Fingerprint, LogOut, Moon, Palette, Sun, UserRound } from 'lucide-react'
import { useRetourFerme } from '../../hooks/useRetourFerme'
import { useAuthStore } from '../../stores/authStore'
import { useThemeStore } from '../../stores/themeStore'
import { libelleRole } from '../../utils/acces'

export default function MenuUtilisateur() {
  const utilisateur = useAuthStore(s => s.utilisateur)
  const authActive = useAuthStore(s => s.authActive)
  const deconnecter = useAuthStore(s => s.deconnecter)
  const [enCours, setEnCours] = useState(false)
  const [ouvert, setOuvert] = useState(false)
  useRetourFerme(ouvert, () => setOuvert(false), 639)
  const { theme, toggle } = useThemeStore()
  if (!authActive || !utilisateur) return null

  const nom = utilisateur.nom || utilisateur.identifiant || 'Utilisateur'
  const quitter = () => { setEnCours(true); void deconnecter() }
  const ligne = 'w-full flex items-center gap-2.5 px-3 py-3 text-sm text-gray-700 text-left hover:bg-gray-50 disabled:opacity-50'
  return (
    <>
    {/* Téléphone : une seule icône, tout le reste dans le menu. */}
    <span className="relative sm:hidden">
      <button type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert} aria-label={`Mon compte : ${nom}`}
        className="p-1.5 text-gray-500 hover:text-gray-700 hover:bg-gray-100 rounded-md">
        <UserRound size={17} />
      </button>
      {ouvert && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setOuvert(false)} aria-hidden />
          <div className="absolute right-0 top-full mt-1 w-60 bg-white border border-gray-200 rounded-lg shadow-lg z-50 overflow-hidden">
            <p className="px-3 py-2 border-b border-gray-100 text-sm font-medium text-gray-800 truncate">
              {nom} <span className="font-normal text-xs text-gray-500">· {libelleRole(utilisateur.role)}</span>
            </p>
            <button type="button" onClick={toggle} className={ligne}>
              {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />} {theme === 'dark' ? 'Thème clair' : 'Thème sombre'}
            </button>
            <Link to="/apparence" onClick={() => setOuvert(false)} className={ligne}><Palette size={16} /> Apparence</Link>
            <Link to="/cles-acces" onClick={() => setOuvert(false)} className={ligne}><Fingerprint size={16} /> Mes clés d'accès</Link>
            <button type="button" disabled={enCours} onClick={quitter} className={ligne}><LogOut size={16} /> Se déconnecter</button>
          </div>
        </>
      )}
    </span>
    <span className="hidden sm:flex items-center gap-1.5" data-testid="menu-utilisateur">
      <UserRound size={15} className="text-gray-400" />
      <span className="text-gray-700 font-medium max-w-[10rem] truncate" title={utilisateur.email ?? nom}>{nom}</span>
      <span className="text-[11px] px-1.5 py-0.5 rounded-full bg-gray-100 text-gray-500">
        {libelleRole(utilisateur.role)}
      </span>
      <Link to="/apparence" title="Apparence : menu, thème des saisons" aria-label="Apparence"
        className="p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md">
        <Palette size={15} />
      </Link>
      <Link to="/cles-acces" title="Mes clés d'accès" aria-label="Mes clés d'accès"
        className="p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md">
        <Fingerprint size={15} />
      </Link>
      <button type="button" disabled={enCours} title="Se déconnecter" aria-label="Se déconnecter"
        onClick={quitter}
        className="p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md disabled:opacity-50">
        <LogOut size={15} />
      </button>
    </span>
    </>
  )
}
