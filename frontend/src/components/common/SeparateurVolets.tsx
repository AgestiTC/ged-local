/**
 * Séparateur réglable entre deux volets côte à côte (ex. Mes mails : liste | lecture).
 * ====================================================================================
 * - à la souris ou au doigt : on le tire (capture du pointeur : le glissement ne se perd pas au-dessus
 *   d'une iframe, comme le corps d'un mail) ;
 * - au clavier : flèches gauche / droite (pas de 2 %), Début / Fin pour les bornes ;
 * - double-clic : retour à la largeur par défaut.
 * La largeur est mémorisée dans le navigateur (`useLargeurVolet`) : chaque poste garde la sienne.
 */
import { useCallback, useRef, useState, type RefObject } from 'react'
import { clsx } from 'clsx'
import { bornerPourcent, lirePourcent, pourcentDepuisPointeur, type BornesVolet } from '../../utils/volets'

const PAS_CLAVIER = 2

/** Largeur (en %) du volet de gauche, lue puis mémorisée dans le stockage local sous `cle`. */
export function useLargeurVolet(cle: string, bornes: BornesVolet): [number, (p: number) => void] {
  const [valeur, setValeur] = useState<number>(() => {
    try { return lirePourcent(window.localStorage.getItem(cle), bornes) } catch { return bornes.defaut }
  })
  const changer = useCallback((p: number) => {
    const v = bornerPourcent(p, bornes)
    setValeur(v)
    try { window.localStorage.setItem(cle, String(v)) } catch { /* stockage refusé : réglage pour la session */ }
  }, [cle, bornes])
  return [valeur, changer]
}

interface Props {
  /** La zone qui contient les deux volets : sa largeur sert de référence (100 %). */
  zone: RefObject<HTMLElement>
  valeur: number
  bornes: BornesVolet
  onChange: (p: number) => void
  libelle: string
  className?: string
}

export default function SeparateurVolets({ zone, valeur, bornes, onChange, libelle, className }: Props) {
  const [glisse, setGlisse] = useState(false)
  const actif = useRef(false)

  const suivre = (x: number) => {
    const r = zone.current?.getBoundingClientRect()
    if (r) onChange(pourcentDepuisPointeur(x, r.left, r.width, bornes))
  }

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={libelle}
      aria-valuemin={bornes.min}
      aria-valuemax={bornes.max}
      aria-valuenow={valeur}
      tabIndex={0}
      title={`${libelle} — glisser, flèches du clavier, double-clic pour revenir à la taille par défaut`}
      onPointerDown={e => {
        actif.current = true
        setGlisse(true)
        e.currentTarget.setPointerCapture?.(e.pointerId)
        e.preventDefault()
      }}
      onPointerMove={e => { if (actif.current) suivre(e.clientX) }}
      onPointerUp={e => {
        actif.current = false
        setGlisse(false)
        e.currentTarget.releasePointerCapture?.(e.pointerId)
      }}
      onPointerCancel={() => { actif.current = false; setGlisse(false) }}
      onDoubleClick={() => onChange(bornes.defaut)}
      onKeyDown={e => {
        const v = e.key === 'ArrowLeft' ? valeur - PAS_CLAVIER : e.key === 'ArrowRight' ? valeur + PAS_CLAVIER
          : e.key === 'Home' ? bornes.min : e.key === 'End' ? bornes.max : null
        if (v === null) return
        e.preventDefault()
        onChange(v)
      }}
      className={clsx('group flex items-stretch justify-center cursor-col-resize touch-none select-none outline-none',
        'focus-visible:ring-2 focus-visible:ring-blue-400 rounded', className)}
    >
      <span className={clsx('w-1 my-2 rounded-full transition-colors',
        glisse ? 'bg-blue-500' : 'bg-gray-200 group-hover:bg-blue-300 group-focus-visible:bg-blue-400')} />
    </div>
  )
}
