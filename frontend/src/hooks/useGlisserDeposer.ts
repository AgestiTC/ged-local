/**
 * useGlisserDeposer — le glisser-déposer HTML5 interne à l'application, écrit une seule fois
 * (étape 9 du plan cohérence-structure). Trois écrans le recopiaient (AdminPage, WikiBooksPage,
 * DossierDetailPage) avec chacun ses états `pris` / `survol` / remises à zéro.
 *
 * Sémantique (identique partout) :
 *  - dragstart : effectAllowed « move », `ecrire` dépose la donnée (Firefox exige un setData) ;
 *    l'élément pris est gardé en état ET en ref (le dragover n'a pas accès aux données) ;
 *  - dragover : n'agit que si le glissé est reconnu (élément pris ici, ou `reconnait(types)` pour
 *    un glissé venu d'ailleurs) ET accepté → preventDefault, dropEffect « move », survol marqué ;
 *  - dragleave : ignoré quand on passe sur un descendant de la cible ;
 *  - drop : remise à zéro, puis `onDeposer(élément)` ; un dépôt refusé remonte au parent.
 * Hors périmètre : dépôt de FICHIERS (react-dropzone, PhotoIntervenant).
 */
import { useEffect, useRef, useState, type DragEvent } from 'react'

export const TYPE_GLISSE_DEFAUT = 'application/x-matotheque-glisse'

export interface OptionsGlisserDeposer<T> {
  /** Dépose la donnée dans le DataTransfer au dragstart (défaut : un marqueur interne). */
  ecrire?: (dt: DataTransfer, item: T) => void
  /** Relit l'élément depuis le DataTransfer quand rien n'a été pris dans CE hook (glissé venu d'ailleurs). */
  lire?: (dt: DataTransfer) => T | null
  /** Reconnaît un glissé étranger à partir des types du DataTransfer. */
  reconnait?: (types: readonly string[]) => boolean
  /** Faux = tout est inerte (mode lecture). */
  actif?: boolean
}

export interface OptionsSource {
  /** Ne pas laisser le dragstart remonter à un parent lui aussi déplaçable. */
  arreterPropagation?: boolean
  /** Cet élément-ci n'est pas déplaçable (draggable=false, gestionnaires inertes). */
  desactive?: boolean
}

export interface OptionsCible<T> {
  /** Cette cible accepte-t-elle l'élément en cours ? (`null` = glissé étranger, non lu avant le drop.) */
  accepte?: (pris: T | null) => boolean
  arreterPropagation?: boolean
  /** Faux = ne pas marquer la cible comme survolée (zone invisible). */
  marquer?: boolean
}

export interface PropsSource {
  draggable: boolean
  onDragStart: (e: DragEvent<HTMLElement>) => void
  onDragEnd: () => void
}

export interface PropsCible {
  onDragOver: (e: DragEvent<HTMLElement>) => void
  onDragLeave: (e: DragEvent<HTMLElement>) => void
  onDrop: (e: DragEvent<HTMLElement>) => void
}

export function useGlisserDeposer<T>({ ecrire, lire, reconnait, actif = true }: OptionsGlisserDeposer<T> = {}) {
  const [pris, setPris] = useState<T | null>(null)
  const [survol, setSurvol] = useState<string | null>(null)
  const prisRef = useRef<T | null>(null)

  const remettreAZero = () => { prisRef.current = null; setPris(null); setSurvol(null) }

  // Si la source est démontée en plein glissé (liste rechargée…), son dragend ne part jamais : on
  // écoute donc aussi la fin du glissé sur window, sinon `pris` resterait coincé.
  const enCoursGlisse = pris !== null
  useEffect(() => {
    if (!enCoursGlisse) return
    const fin = () => { prisRef.current = null; setPris(null); setSurvol(null) }
    window.addEventListener('dragend', fin)
    window.addEventListener('drop', fin)
    return () => { window.removeEventListener('dragend', fin); window.removeEventListener('drop', fin) }
  }, [enCoursGlisse])

  const source = (item: T, { arreterPropagation = false, desactive = false }: OptionsSource = {}): PropsSource => {
    if (!actif || desactive) return { draggable: false, onDragStart: () => {}, onDragEnd: () => {} }
    return {
      draggable: true,
      onDragStart: e => {
        if (arreterPropagation) e.stopPropagation()
        const dt = e.dataTransfer
        if (dt) {
          dt.effectAllowed = 'move'
          if (ecrire) ecrire(dt, item); else dt.setData(TYPE_GLISSE_DEFAUT, '1')
        }
        prisRef.current = item
        setPris(item)
      },
      onDragEnd: remettreAZero,
    }
  }

  const cible = (id: string, onDeposer: (item: T) => void, { accepte, arreterPropagation = false, marquer = true }: OptionsCible<T> = {}): PropsCible => {
    /** Le glissé est-il pour nous ? (reconnu ET accepté) */
    const pourNous = (dt: DataTransfer | null | undefined) => {
      if (!actif) return false
      const reconnu = prisRef.current !== null || (!!reconnait && !!dt && reconnait(Array.from(dt.types ?? [])))
      return reconnu && (!accepte || accepte(prisRef.current))
    }
    return {
      onDragOver: e => {
        if (!pourNous(e.dataTransfer)) return
        e.preventDefault()
        if (arreterPropagation) e.stopPropagation()
        if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
        if (marquer) setSurvol(id)
      },
      onDragLeave: e => {
        const vers = e.relatedTarget as Node | null
        if (vers && (e.currentTarget as Node).contains(vers)) return
        setSurvol(courant => (courant === id ? null : courant))
      },
      onDrop: e => {
        if (!pourNous(e.dataTransfer)) return
        e.preventDefault()
        if (arreterPropagation) e.stopPropagation()
        const item = prisRef.current ?? (e.dataTransfer && lire ? lire(e.dataTransfer) : null)
        remettreAZero()
        if (item !== null) onDeposer(item)
      },
    }
  }

  return { pris, survol, enCours: pris !== null, source, cible, annuler: remettreAZero }
}

/**
 * Retire l'élément `de` et le réinsère en `vers` ; `transformer` modifie l'élément déplacé
 * (ex. changer sa section). Renvoie la MÊME liste quand rien ne bouge (indices égaux ou hors liste).
 */
export function deplacerElement<T>(liste: T[], de: number, vers: number, transformer?: (item: T) => T): T[] {
  if (de === vers || de < 0 || de >= liste.length) return liste
  const suivant = [...liste]
  const [item] = suivant.splice(de, 1)
  suivant.splice(vers, 0, transformer ? transformer(item) : item)
  return suivant
}
