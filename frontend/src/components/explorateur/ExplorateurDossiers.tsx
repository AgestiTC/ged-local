/**
 * ExplorateurDossiers — la maquette A (plan `docs/plan-explorateur-dossiers.md`), tirée de Rangement › Carte.
 *
 * À gauche, les emplacements en cartes ; à droite, la descente dossier par dossier : fil d'Ariane et actions,
 * bandeau de totaux, tableau trié par poids avec la part écrite en %. Chaque écran fournit ses données, ses
 * colonnes, son mode de sélection et ses actions ; les emplacements libres (`teteGauche`, `avantTableau`,
 * `apresTableau`…) portent ce qui lui est propre (déclarer un emplacement, encarts du Rangement…).
 */
import type { ReactNode } from 'react'
import CartesEmplacements from './CartesEmplacements'
import FilAriane from './FilAriane'
import TableauDossiers from './TableauDossiers'
import type { CarteEmplacement, Colonne, EtapeFil, LigneDossier, ModeSelection, Selection } from './types'

export interface ProprietesTableau<L extends LigneDossier> {
  lignes: readonly L[]
  colonnes: Colonne<L>[]
  onFichier?: (ligne: L) => void
  sousNom?: (ligne: L) => ReactNode
  mode?: ModeSelection
  selection?: Selection
  selectionnable?: (ligne: L) => boolean
  dossiersDabord?: boolean
  reste?: number
  texteVide?: string
  titrePart?: string
  afficherPart?: boolean
  compact?: boolean
  classeLigne?: (ligne: L) => string | undefined
  caseEnTete?: boolean
  /** Remplace la descente par défaut (`onAller(ligne.chemin)`) : l'explorateur à chargement paresseux passe `ouvrir`. */
  onOuvrir?: (ligne: L) => void
}

export default function ExplorateurDossiers<L extends LigneDossier>({
  cartes, choisi, onChoisir, teteGauche, piedGauche, fil, onAller, actions, avantTableau, totaux, tableau, apresTableau,
  classeDefilement,
}: {
  /** Emplacements en cartes ; sans eux, seule la partie droite est rendue (ni grille, ni colonne de gauche). */
  cartes?: CarteEmplacement[]
  choisi?: string | number | null
  onChoisir?: (id: string | number) => void
  /** Au-dessus des cartes : titre, bouton d'ajout, formulaire (ignoré sans cartes). */
  teteGauche?: ReactNode
  /** Sous les cartes : un total général (ignoré sans cartes). */
  piedGauche?: ReactNode
  /** Fil d'Ariane du dossier courant ; null = pas d'emplacement choisi (ni fil ni actions). */
  fil: EtapeFil[] | null
  onAller: (chemin: string) => void
  /** Barre d'outils, à droite du fil d'Ariane. */
  actions?: ReactNode
  /** Messages au-dessus du tableau (chargement, échec, « pas encore d'inventaire »). */
  avantTableau?: ReactNode
  /** Contenu du bandeau des totaux du dossier courant. */
  totaux?: ReactNode
  /** Le tableau du dossier courant ; null tant qu'il n'est pas chargé (rien n'est alors affiché dessous). */
  tableau: ProprietesTableau<L> | null
  /** Sous le tableau : encarts propres à l'écran. */
  apresTableau?: ReactNode
  /** Classes d'un conteneur autour du tableau (hauteur max + défilement des petits panneaux). */
  classeDefilement?: string
}) {
  const section = (
      <section className="min-w-0 space-y-4">
        {fil && (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <FilAriane fil={fil} onAller={onAller} />
            {actions && <div className="flex gap-2">{actions}</div>}
          </div>
        )}
        {avantTableau}
        {tableau && (
          <>
            {totaux && (
              <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm bg-gray-50 border border-gray-200 rounded-lg p-3">{totaux}</div>
            )}
            {(() => {
              const t = <TableauDossiers {...tableau} onOuvrir={tableau.onOuvrir ?? (l => onAller(l.chemin))} />
              return classeDefilement ? <div className={classeDefilement}>{t}</div> : t
            })()}
            {apresTableau}
          </>
        )}
      </section>
  )
  if (!cartes) return section
  return (
    <div className="grid gap-4 lg:grid-cols-[19rem_minmax(0,1fr)]">
      <aside className="space-y-3 min-w-0">
        {teteGauche}
        <CartesEmplacements cartes={cartes} choisi={choisi ?? null} onChoisir={onChoisir ?? (() => undefined)} />
        {piedGauche}
      </aside>
      {section}
    </div>
  )
}
