/**
 * Rangement › Carte — colonne « Ranger dans » (28/11/2026). Un menu par élément de la carte qui a une
 * proposition du plan : choisir un dossier du plan VALIDE la destination (« Zootopie » → Dessins Animes),
 * « Laisser ici » la refuse, « Supprimer » l'envoie à la corbeille du NAS. Rien n'est déplacé ici : le
 * déplacement passe par un lot (Plan de classement › Lots), avec aperçu et annulation.
 */
import { useState } from 'react'
import { extractApiError } from '../../api'
import { planApi, type PlanProposition } from '../../api/inventaire'
import { useToast } from '../common/Toast'
import { choixRangerDans, CORBEILLE, decisionRangerDans, dossierActuel, estSuppression, LAISSER_ICI, valeurRangerDans } from './choixRangement'

interface Props {
  proposition: PlanProposition
  /** Chemins des dossiers du plan de classement du partage. */
  noeuds: string[]
  apresDecision: (p: PlanProposition) => void
  /** Pourquoi la corbeille est interdite ici (emplacement sur un sous-dossier…) ; null = permise. */
  corbeilleRefus?: string | null
}

export default function RangerDans({ proposition: p, noeuds, apresDecision, corbeilleRefus = null }: Props) {
  const toast = useToast()
  const [occupe, setOccupe] = useState(false)
  const ici = dossierActuel(p.chemin)
  const valeur = valeurRangerDans(p)

  const choisir = async (v: string) => {
    const d = decisionRangerDans(p, v)
    if (!d) return
    setOccupe(true)
    try {
      const maj = await planApi.decider(p.id, d.statut, d.destination)
      apresDecision(maj)
      toast.success(d.statut === 'refusee'
        ? 'Laissé où il est.'
        : estSuppression(maj.destination)
          ? 'À supprimer : partira dans la corbeille du NAS au prochain lot (Plan de classement › Lots).'
          : `Validé : ira dans « ${maj.destination} » au prochain lot (Plan de classement › Lots).`)
    } catch (err) {
      toast.error(extractApiError(err, 'Décision impossible'))
    } finally {
      setOccupe(false)
    }
  }

  return (
    <select value={valeur} disabled={occupe} onChange={e => void choisir(e.target.value)}
      aria-label={`Ranger ${p.chemin} dans`}
      className={`w-full max-w-[13rem] px-1.5 py-1 text-xs border rounded bg-white disabled:opacity-50 ${
        estSuppression(valeur) ? 'border-red-300 text-red-700' : 'border-gray-300'}`}>
      {!valeur && <option value="">choisir…</option>}
      <option value={LAISSER_ICI}>Laisser ici{ici ? ` (${ici})` : ''}</option>
      {choixRangerDans(p.destination, noeuds).map(c => <option key={c} value={c}>
        {c}{c === p.destination && p.statut === 'proposee' ? ' (proposé)' : ''}</option>)}
      <option value={CORBEILLE} disabled={!!corbeilleRefus} title={corbeilleRefus ?? undefined}>
        🗑 Supprimer (corbeille du NAS){corbeilleRefus ? ' — impossible ici' : ''}</option>
    </select>
  )
}
