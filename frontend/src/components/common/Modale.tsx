/**
 * Modale — la fenêtre modale unique de l'application (étape 9 du plan cohérence-structure).
 *
 * Remplace les « fixed inset-0 » recopiés d'un écran à l'autre : fond, titre, ✕, Échap, clic dehors,
 * focus, rôle ARIA et pied d'actions sont réglés ICI, une fois.
 *  - pas de portail : la modale se rend là où elle est appelée (les tests la cherchent dans leur hôte) ;
 *  - Échap est traité par la modale du DESSUS seulement (pile au niveau du module) ;
 *  - `occupe` rend Échap, clic sur le fond et ✕ inopérants (une action est en cours) ;
 *  - focus : si un élément du panneau l'a déjà pris (autoFocus), on n'y touche pas ; sinon premier
 *    élément focalisable, à défaut le panneau lui-même ; il est rendu à l'appelant à la fermeture.
 */
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { X } from 'lucide-react'
import clsx from 'clsx'

export type DispositionModale = 'centre' | 'tiroir-droite' | 'tiroir-gauche'
export type LargeurModale = 'sm' | 'md' | 'lg' | '2xl'

export interface ModaleProps {
  titre: string
  /** aria-label ; à défaut la modale est nommée par son titre (aria-labelledby). */
  etiquette?: string
  onFermer: () => void
  /** Une action est en cours : Échap, clic sur le fond et ✕ ne ferment pas. */
  occupe?: boolean
  role?: 'dialog' | 'alertdialog'
  disposition?: DispositionModale
  largeur?: LargeurModale
  classePanneau?: string
  classeFond?: string
  z?: 40 | 50 | 60
  icone?: ReactNode
  /** En-tête standard (icône, titre, ✕). Défaut true. */
  enTete?: boolean
  /** Pied aligné à droite (boutons). */
  actions?: ReactNode
  children?: ReactNode
}

const LARGEURS: Record<LargeurModale, string> = { sm: 'max-w-sm', md: 'max-w-md', lg: 'max-w-lg', '2xl': 'max-w-2xl' }
const Z: Record<number, string> = { 40: 'z-40', 50: 'z-50', 60: 'z-[60]' }
const FOCALISABLES = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** Modales ouvertes, la dernière est celle du dessus. */
const pile: object[] = []

export default function Modale({
  titre, etiquette, onFermer, occupe = false, role = 'dialog', disposition = 'centre', largeur = 'md',
  classePanneau, classeFond, z = 50, icone, enTete = true, actions, children,
}: ModaleProps) {
  const idTitre = useId()
  const panneau = useRef<HTMLDivElement>(null)
  // Valeurs courantes lues par les écouteurs, sans les réabonner à chaque rendu.
  const courant = useRef({ onFermer, occupe })
  courant.current = { onFermer, occupe }

  useEffect(() => {
    const jeton = {}
    pile.push(jeton)
    const avant = document.activeElement as HTMLElement | null
    const el = panneau.current
    if (el && !el.contains(document.activeElement)) {
      const premier = el.querySelector<HTMLElement>(FOCALISABLES)
      ;(premier ?? el).focus()
    }
    const touche = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || pile[pile.length - 1] !== jeton || courant.current.occupe) return
      courant.current.onFermer()
    }
    window.addEventListener('keydown', touche)
    return () => {
      window.removeEventListener('keydown', touche)
      const i = pile.indexOf(jeton)
      if (i >= 0) pile.splice(i, 1)
      if (avant && document.contains(avant)) avant.focus()
    }
  }, [])

  // Piège Tab simple : on boucle entre le premier et le dernier élément focalisable du panneau.
  const surTab = (e: React.KeyboardEvent) => {
    if (e.key !== 'Tab' || !panneau.current) return
    const liste = Array.from(panneau.current.querySelectorAll<HTMLElement>(FOCALISABLES))
    if (liste.length === 0) { e.preventDefault(); panneau.current.focus(); return }
    const premier = liste[0], dernier = liste[liste.length - 1]
    if (e.shiftKey && (document.activeElement === premier || document.activeElement === panneau.current)) { e.preventDefault(); dernier.focus() }
    else if (!e.shiftKey && document.activeElement === dernier) { e.preventDefault(); premier.focus() }
  }

  const tiroir = disposition !== 'centre'
  const fermer = () => { if (!courant.current.occupe) courant.current.onFermer() }

  return (
    <div
      className={clsx(
        'fixed inset-0', Z[z], !/bg-/.test(classeFond ?? '') && 'bg-black/40',
        disposition === 'centre' && 'flex items-center justify-center p-4',
        disposition === 'tiroir-droite' && 'flex justify-end',
        disposition === 'tiroir-gauche' && 'flex justify-start',
        classeFond,
      )}
      onClick={e => { if (e.target === e.currentTarget) fermer() }}
    >
      <div
        ref={panneau}
        role={role}
        aria-modal="true"
        aria-label={etiquette}
        aria-labelledby={etiquette ? undefined : idTitre}
        tabIndex={-1}
        onKeyDown={surTab}
        className={clsx(
          'bg-white shadow-xl focus:outline-none', tiroir ? 'overflow-hidden' : 'overflow-y-auto',
          tiroir ? clsx('h-full flex flex-col', !/w-/.test(classePanneau ?? '') && 'w-80') : clsx('rounded-lg w-full max-h-[90vh]', LARGEURS[largeur]),
          classePanneau,
        )}
      >
        {enTete ? (
          <div className="flex items-center gap-2 px-4 py-3 border-b border-gray-100">
            {icone}
            <h2 id={idTitre} className="text-base font-semibold text-gray-900 break-words flex-1">{titre}</h2>
            {!occupe && (
              <button type="button" onClick={fermer} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={16} /></button>
            )}
          </div>
        ) : (
          <h2 id={idTitre} className="sr-only">{titre}</h2>
        )}
        <div className={clsx(enTete && 'p-4', tiroir && 'flex-1 min-h-0 overflow-y-auto')}>{children}</div>
        {actions && <div className="flex justify-end gap-2 px-4 py-3 border-t border-gray-100">{actions}</div>}
      </div>
    </div>
  )
}
