/**
 * BarreNavigation — menu principal en haut, comme Dolibarr (plan thèmes des saisons, étape 3, décision T1)
 * ========================================================================================================
 * Un menu déroulant par groupe de `MENU` (mêmes droits, mêmes conditions que le menu latéral : la
 * définition est la même, `entreesVisibles`), « Créer » en lien direct, l'en-tête (pastilles, cloche,
 * compte) à droite. Fond = couleur d'accent du thème (`bg-blue-700` → `--accent-700`) : c'est la barre qui
 * porte le thème des saisons.
 *
 * Sur téléphone (< md), la barre s'efface : seul l'en-tête reste, et le tiroir (Sidebar) sert de menu.
 *
 * Clavier : Entrée / Espace / ↓ ouvre un menu et place le focus sur sa 1re entrée ; ↑ ↓ Début Fin
 * parcourent ; Échap referme et rend le focus au bouton ; Tab sort et referme. Un clic dehors ou un
 * changement de page referme aussi.
 */
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ChevronDown, ExternalLink } from 'lucide-react'
import Logo from './Logo'
import { MentionSidebar } from '../ia/BadgesIa'
import { Particules } from '../../themes/Frise'
import ScenesBarre from '../../themes/ScenesBarre'
import { useContexteMenu } from '../../hooks/useContexteMenu'
import { MENU, cheminActif, entreeContient, entreesVisibles, type EntreeMenu } from './menuDefinition'

/** Entrées focalisables d'un panneau ouvert. */
function elementsDuMenu(panneau: HTMLElement | null): HTMLElement[] {
  return panneau ? Array.from(panneau.querySelectorAll<HTMLElement>('[role="menuitem"]')) : []
}

function deplacerFocus(panneau: HTMLElement | null, e: KeyboardEvent, fermer: () => void) {
  const items = elementsDuMenu(panneau)
  if (!items.length) return
  const i = items.indexOf(document.activeElement as HTMLElement)
  const aller = (n: number) => { e.preventDefault(); items[(n + items.length) % items.length].focus() }
  if (e.key === 'ArrowDown') aller(i + 1)
  else if (e.key === 'ArrowUp') aller(i - 1)
  else if (e.key === 'Home') aller(0)
  else if (e.key === 'End') aller(items.length - 1)
  else if (e.key === 'Tab') fermer()
}

interface GroupeVisible { id: string; libelle: string; Icon: EntreeMenu['Icon']; entrees: EntreeMenu[] }

function MenuDeroulant({ groupe, ouvert, onOuvrir, onFermer, bookstackUrl }: {
  groupe: GroupeVisible
  ouvert: boolean
  onOuvrir: () => void
  onFermer: () => void
  bookstackUrl: string
}) {
  const location = useLocation()
  const bouton = useRef<HTMLButtonElement>(null)
  const panneau = useRef<HTMLDivElement>(null)
  const actif = groupe.entrees.some(e => entreeContient(e, location.pathname))
  const idPanneau = `menu-${groupe.id}`

  // Ouvert au clavier : focus sur la 1re entrée.
  const [focusPremier, setFocusPremier] = useState(false)
  useEffect(() => {
    if (ouvert && focusPremier) { elementsDuMenu(panneau.current)[0]?.focus(); setFocusPremier(false) }
  }, [ouvert, focusPremier])

  const surToucheBouton = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
      e.preventDefault(); setFocusPremier(true); onOuvrir()
    } else if (e.key === 'Escape' && ouvert) { e.preventDefault(); onFermer() }
  }
  const surTouchePanneau = (e: KeyboardEvent) => {
    if (e.key === 'Escape') { e.preventDefault(); onFermer(); bouton.current?.focus(); return }
    deplacerFocus(panneau.current, e, onFermer)
  }

  const ligne = (active: boolean) =>
    `flex items-center gap-2.5 px-3 py-2 text-sm rounded-md outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
      active ? 'bg-blue-50 text-blue-700 font-medium' : 'text-gray-700 hover:bg-gray-100'}`

  const lien = (to: string, label: string, Icon: EntreeMenu['Icon'], active: boolean, titre?: string) => (
    <Link key={to} to={to} role="menuitem" title={titre} aria-current={active ? 'page' : undefined}
      className={ligne(active)} onClick={onFermer}>
      <Icon size={15} className="shrink-0" /> <span>{label}</span>
    </Link>
  )

  return (
    <div className="relative">
      <button ref={bouton} type="button" aria-haspopup="menu" aria-expanded={ouvert} aria-controls={ouvert ? idPanneau : undefined}
        onClick={() => (ouvert ? onFermer() : onOuvrir())} onKeyDown={surToucheBouton}
        title={groupe.libelle}
        className={`flex items-center gap-1.5 px-2.5 h-9 rounded-md text-sm font-medium text-white transition-colors outline-none focus-visible:ring-2 focus-visible:ring-white/80 ${
          actif || ouvert ? 'bg-white/20' : 'hover:bg-white/10'}`}>
        <groupe.Icon size={16} className="shrink-0" aria-hidden="true" />
        {/* Libellé visible en très grand écran (≥ 1536 px : en dessous, la capsule de l'en-tête manque de place) ; en dessous, l'icône seule (nom lu par les lecteurs d'écran). */}
        <span className="sr-only 2xl:not-sr-only">{groupe.libelle}</span>
        <ChevronDown size={14} className={`shrink-0 opacity-80 transition-transform ${ouvert ? 'rotate-180' : ''}`} aria-hidden="true" />
      </button>
      {ouvert && (
        <div ref={panneau} id={idPanneau} role="menu" aria-label={groupe.libelle} onKeyDown={surTouchePanneau}
          className="absolute left-0 top-full mt-1 min-w-[14rem] max-h-[70vh] overflow-y-auto p-1.5 bg-white border border-gray-200 rounded-lg shadow-lg z-50">
          {groupe.entrees.map(e => {
            if (!e.sousEntrees) return lien(e.to, e.label, e.Icon, entreeContient(e, location.pathname))
            // Wiki : un intertitre, ses pages, puis « Ouvrir WIKI » si BookStack est configuré.
            return (
              <div key={e.id} role="group" aria-label={e.label}>
                <p className="flex items-center gap-2 px-3 pt-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-gray-500">
                  <e.Icon size={13} aria-hidden="true" /> {e.label}
                </p>
                {e.sousEntrees.map(s => lien(s.to, s.label, s.Icon,
                  s.to === '/wiki' ? location.pathname === '/wiki' : cheminActif(location.pathname, s.to), s.titre))}
                {bookstackUrl && (
                  <a href={bookstackUrl} target="_blank" rel="noopener noreferrer" role="menuitem"
                    title="Ouvrir BookStack dans un nouvel onglet" className={ligne(false)} onClick={onFermer}>
                    <ExternalLink size={15} className="shrink-0" /> <span>Ouvrir WIKI</span>
                  </a>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

interface PropsBarre {
  children: ReactNode
  /** Thème du jour (pour les particules et les scènes de la barre) ; absent = aucun décor animé. */
  theme?: string
  /** Neige / confettis dans la barre (interrupteur « animations »). */
  particules?: boolean
  /** Scènes animées qui traversent la barre (interrupteur « Scènes animées dans la barre »). */
  scenes?: boolean
}

export default function BarreNavigation({ children, theme, particules = false, scenes = false }: PropsBarre) {
  const location = useLocation()
  const { ctx, bookstackUrl, version, destination } = useContexteMenu()
  const [ouvert, setOuvert] = useState<string | null>(null)
  const racine = useRef<HTMLElement>(null)

  // Changement de page : tout se referme.
  useEffect(() => { setOuvert(null) }, [location.pathname])
  // Clic (ou toucher) hors du menu : referme.
  useEffect(() => {
    if (!ouvert) return
    const dehors = (e: MouseEvent | TouchEvent) => {
      if (racine.current && !racine.current.contains(e.target as Node)) setOuvert(null)
    }
    document.addEventListener('mousedown', dehors)
    document.addEventListener('touchstart', dehors)
    return () => { document.removeEventListener('mousedown', dehors); document.removeEventListener('touchstart', dehors) }
  }, [ouvert])

  // Un groupe sans entrée visible (droits, configuration) disparaît, comme dans le menu latéral.
  const groupes = MENU.map(g => ({ g, entrees: entreesVisibles(g, ctx) })).filter(x => x.entrees.length > 0)

  return (
    <div className="relative shrink-0 flex flex-wrap items-center gap-x-1 gap-y-1 md:px-2 md:py-1 md:bg-blue-700 md:dark:bg-blue-900 md:border-b md:border-blue-800">
      {/* Calque décoratif : neige / confettis et scènes, clippés à la barre, DERRIÈRE le menu (qui est `relative`,
          donc peint après lui), sans clic. Seule la barre colorée (≥ md) en a un : plus bas, la place est comptée. */}
      {theme && (
        <div data-calque-barre aria-hidden="true" className="hidden md:block absolute inset-0 overflow-hidden pointer-events-none">
          {particules && <Particules theme={theme} zone="barre" />}
          <ScenesBarre theme={theme} actif={scenes} />
        </div>
      )}
      <nav ref={racine} aria-label="Menu principal" className="relative hidden md:flex items-center gap-1 shrink-0">
        <Link to="/" title={`Matothèque${version ? ` · v${version}` : ''}`}
          className="flex items-center gap-2 pr-2 mr-1 rounded-md text-white outline-none focus-visible:ring-2 focus-visible:ring-white/80">
          <Logo size={30} className="shrink-0 rounded-lg ring-1 ring-white/40 dark:brightness-90" />
          <span className="hidden xl:flex flex-col leading-tight">
            <span className="font-bold text-sm tracking-tight">Matothèque</span>
            <span className="text-[11px] text-blue-100"><MentionSidebar version={version ?? ''} destination={destination} /></span>
          </span>
        </Link>
        {groupes.map(({ g, entrees }) => {
          if (g.seul) {
            return entrees.map(e => {
              const actif = cheminActif(location.pathname, e.to)
              return (
                <Link key={e.id} to={e.to} title={e.label} aria-current={actif ? 'page' : undefined}
                  className={`flex items-center gap-1.5 px-2.5 h-9 rounded-md text-sm font-medium text-white outline-none focus-visible:ring-2 focus-visible:ring-white/80 ${
                    actif ? 'bg-white/20' : 'hover:bg-white/10'}`}>
                  <e.Icon size={16} className="shrink-0" aria-hidden="true" />
                  <span className="sr-only 2xl:not-sr-only">{e.label}</span>
                </Link>
              )
            })
          }
          return (
            <MenuDeroulant key={g.id} groupe={{ id: g.id, libelle: g.libelle, Icon: g.Icon, entrees }}
              ouvert={ouvert === g.id} onOuvrir={() => setOuvert(g.id)} onFermer={() => setOuvert(null)}
              bookstackUrl={bookstackUrl} />
          )
        })}
      </nav>
      {/* L'en-tête (pastilles, cloche, compte) : à droite sur ordinateur, seul et pleine largeur sur téléphone.
          Jamais par-dessus le menu : faute de place (tablette), il passe à la ligne (`md:min-w-max`). */}
      <div className="relative flex-1 min-w-0 md:min-w-max md:flex md:justify-end">{children}</div>
    </div>
  )
}
