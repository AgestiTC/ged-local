/**
 * useNiveaux — chargement paresseux d'un explorateur de dossiers, niveau par niveau.
 *
 * `ExplorateurDossiers` ne fait qu'AFFICHER ; ce hook tient la navigation : le fil d'Ariane est une pile,
 * on n'y entre qu'APRÈS une lecture réussie (en cas d'échec, le chemin et le fil restent ceux d'avant), et une
 * réponse arrivée en retard (clics rapides) est ignorée grâce à un compteur.
 *
 * Quand `source` change, on revient à la racine. L'appelant doit donc MÉMORISER la source
 * (`useMemo(() => maSource(x), [x.id, …])`), sinon chaque rendu relancerait un chargement.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { EtapeFil, LigneDossier, SourceExplorateur } from './types'

/** Ajoute la part de chaque ligne dans son niveau, en % entier (le poids total nul compte pour 1). PURE. */
export function avecPourcent<L extends LigneDossier>(brutes: readonly Omit<L, 'pourcent'>[]): L[] {
  const total = brutes.reduce((somme, l) => somme + l.poids, 0) || 1
  return brutes.map(l => ({ ...l, pourcent: Math.round((l.poids * 100) / total) }) as unknown as L)
}

export interface OptionsNiveaux {
  /** Appelé quand une lecture échoue ; `premier` = c'est le chargement de la racine. */
  onErreur?: (erreur: unknown, chemin: string, premier: boolean) => void
}

export interface EtatNiveaux<L extends LigneDossier> {
  /** Chemin du dossier courant ('' = racine). */
  courant: string
  /** Fil d'Ariane : la pile de navigation, la dernière étape est le dossier courant. */
  fil: EtapeFil[]
  lignes: L[]
  chargement: boolean
  /** Dernière erreur de lecture (remise à null après une lecture réussie). */
  erreur: unknown
  /** Descendre dans un dossier du niveau courant. */
  ouvrir: (ligne: L) => void
  /** Aller à une étape du fil (remonte et tronque la pile) ; un chemin inconnu est empilé. */
  aller: (chemin: string) => void
  /** Relire le niveau courant. */
  recharger: () => void
}

export function useNiveaux<L extends LigneDossier>(source: SourceExplorateur<L>, options: OptionsNiveaux = {}): EtatNiveaux<L> {
  const [pile, setPile] = useState<EtapeFil[]>([source.racine])
  const [lignes, setLignes] = useState<L[]>([])
  // Vrai dès le premier rendu : la racine est en cours de lecture (pas de faux « vide »).
  const [chargement, setChargement] = useState(true)
  const [erreur, setErreur] = useState<unknown>(null)
  const compteur = useRef(0)
  const pileRef = useRef(pile)
  useLayoutEffect(() => { pileRef.current = pile }, [pile])
  const onErreurRef = useRef(options.onErreur)
  onErreurRef.current = options.onErreur

  /** Lit le dossier visé par `cible` (dernière étape) ; la pile n'est remplacée que si la lecture réussit. */
  const charger = useCallback(async (cible: EtapeFil[], premier: boolean) => {
    const numero = ++compteur.current
    const etape = cible[cible.length - 1]
    setChargement(true)
    try {
      const brutes = await source.enfants(etape.chemin)
      if (numero !== compteur.current) return
      setLignes(avecPourcent<L>(brutes))
      setPile(cible)
      setErreur(null)
    } catch (e) {
      if (numero !== compteur.current) return
      setErreur(e)
      onErreurRef.current?.(e, etape.chemin, premier)
    } finally {
      if (numero === compteur.current) setChargement(false)
    }
  }, [source])

  // Nouvelle source (ou premier rendu) : retour à la racine.
  useEffect(() => {
    setPile([source.racine])
    setLignes([])
    setErreur(null)
    void charger([source.racine], true)
    return () => { compteur.current++ }
  }, [source, charger])

  const ouvrir = useCallback((ligne: L) => {
    void charger([...pileRef.current, { libelle: ligne.nom, chemin: ligne.chemin }], false)
  }, [charger])

  const aller = useCallback((chemin: string) => {
    const p = pileRef.current
    const i = p.findIndex(e => e.chemin === chemin)
    if (i < 0 && import.meta.env.DEV) console.warn(`useNiveaux.aller : chemin absent du fil, empilé tel quel : ${chemin}`)
    void charger(i >= 0 ? p.slice(0, i + 1) : [...p, { libelle: chemin, chemin }], false)
  }, [charger])

  const recharger = useCallback(() => { void charger(pileRef.current, false) }, [charger])

  return { courant: pile[pile.length - 1].chemin, fil: pile, lignes, chargement, erreur, ouvrir, aller, recharger }
}
