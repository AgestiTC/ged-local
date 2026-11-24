/**
 * CollapsibleSection — section dépliable/repliable réutilisable
 * ============================================================
 * Titre + icône + chevron ; état ouvert/fermé mémorisé en localStorage si `id` fourni.
 * Utilisé sur la page Rapports (assistant + config) et, à terme, la page Paramètres.
 */
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { clsx } from 'clsx'

/**
 * La valeur de `hidden` d'une section repliée : `until-found` là où le navigateur le comprend
 * (Chrome, Edge, Firefox récents), un `hidden` ordinaire sinon — un navigateur qui ignorerait la valeur
 * tout en excluant `until-found` de sa règle `display: none` AFFICHERAIT le contenu replié.
 */
export function valeurHiddenReplie(el: object | null = typeof document !== 'undefined' ? document.body : null): string {
  return el !== null && 'onbeforematch' in el ? 'until-found' : ''
}

interface Props {
  title: ReactNode
  icon?: ReactNode
  defaultOpen?: boolean
  id?: string                 // clé de persistance (localStorage) + ancre DOM (#section-<id>)
  right?: ReactNode           // contenu aligné à droite de l'en-tête (badge, action…)
  children: ReactNode
  className?: string
  open?: boolean              // mode contrôlé : si fourni, le parent pilote l'ouverture
  onToggle?: (next: boolean) => void
  hidden?: boolean            // masque totalement la section (ex. filtre de recherche)
  /**
   * Démonter le contenu quand la section est repliée, au lieu de le cacher.
   * À RÉSERVER aux contenus qui déclenchent un chargement au montage : sinon une section
   * fermée par défaut ferait travailler le serveur pour rien. Le prix à payer est celui
   * qu'on vient de corriger — Ctrl+F aveugle et saisie perdue au repli.
   */
  demonterSiReplie?: boolean
}

export default function CollapsibleSection({ title, icon, defaultOpen = true, id, right, children, className, open, onToggle, hidden, demonterSiReplie = false }: Props) {
  const cle = id ? `collapse:${id}` : null
  const controlled = open !== undefined
  const [internal, setInternal] = useState(() => {
    if (cle) { const v = localStorage.getItem(cle); if (v !== null) return v === '1' }
    return defaultOpen
  })
  const isOpen = controlled ? open : internal
  const definir = (n: boolean) => {
    if (cle) localStorage.setItem(cle, n ? '1' : '0')   // persiste dans les deux modes
    if (controlled) onToggle?.(n); else setInternal(n)
  }
  const toggle = () => definir(!isOpen)

  // Replié : `hidden="until-found"` — le contenu reste trouvable par Ctrl+F, et le navigateur
  // DÉPLIE la section quand il y trouve le mot. React 18 ne connaît `hidden` que booléen (il
  // écrirait `hidden=""`) : l'attribut est donc posé à la main, avant l'affichage.
  const contenu = useRef<HTMLDivElement>(null)
  const monte = isOpen || !demonterSiReplie
  useLayoutEffect(() => {
    const el = contenu.current
    if (!el) return
    if (isOpen) el.removeAttribute('hidden')
    else el.setAttribute('hidden', valeurHiddenReplie())
  }, [isOpen, monte, hidden])
  // Le navigateur retire l'attribut lui-même avant `beforematch` : l'état React doit suivre, sinon
  // la section s'afficherait dépliée avec un chevron « replié ». `onBeforeMatch` n'existe pas en
  // React 18 → écouteur natif ; `definir` passe par une ref pour toujours voir l'état courant.
  const definirRef = useRef(definir)
  definirRef.current = definir
  useEffect(() => {
    const el = contenu.current
    if (!el) return
    const deplier = () => definirRef.current(true)
    el.addEventListener('beforematch', deplier)
    return () => el.removeEventListener('beforematch', deplier)
  }, [monte, hidden])

  if (hidden) return null

  return (
    <section id={id ? `section-${id}` : undefined}
      className={clsx('bg-white border border-gray-200 rounded-lg scroll-mt-4', className)}>
      <button type="button" onClick={toggle} aria-expanded={isOpen}
        className="w-full flex items-center gap-2 px-4 py-3 text-left">
        {isOpen ? <ChevronDown size={16} className="text-gray-400 shrink-0" /> : <ChevronRight size={16} className="text-gray-400 shrink-0" />}
        {icon}
        <h2 className="text-sm font-semibold text-gray-800 flex-1">{title}</h2>
        {right}
      </button>
      {/* Replié, le contenu est CACHÉ, pas démonté. Il était retiré du DOM, avec deux
          conséquences silencieuses : la recherche du navigateur (Ctrl+F) ne le trouvait plus,
          et un formulaire à moitié rempli était perdu au repli — l'état local partait avec le
          démontage. `hidden` le retire de l'affichage ET de l'arbre d'accessibilité, mais le
          laisse dans le DOM. (Signalé par la session _modele.) Depuis le 24/11/2026, c'est
          `hidden="until-found"` (voir plus haut) : un `hidden` nu cachait aussi le contenu au Ctrl+F.

          `demonterSiReplie` reste la porte de sortie pour un contenu qui COÛTE : garder monté,
          c'est aussi monter ses effets. `AuditActivity` charge 300 lignes à l'affichage — dans
          une section fermée par défaut, ce serait deux requêtes à chaque visite pour un contenu
          que personne n'a demandé. */}
      {(isOpen || !demonterSiReplie) && (
        <div ref={contenu} className="px-4 pb-4">{children}</div>
      )}
    </section>
  )
}
