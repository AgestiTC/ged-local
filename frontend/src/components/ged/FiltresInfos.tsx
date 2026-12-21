/**
 * Filtres « Année » et « Lieu » de la GED (plan métadonnées en masse, étape 6). Seules les valeurs connues sont
 * proposées ; chaque liste est comptée avec le choix fait dans l'autre. Rien de connu : rien d'affiché.
 */
import { useEffect, useState } from 'react'
import { CalendarDays, MapPin, X } from 'lucide-react'
import { documentsApi, type FiltresInfos as Choix } from '../../api'
import { cleLieu, lieuxParPays, type ChoixInfos } from '../../utils/filtresInfos'

const nombre = (n: number) => n.toLocaleString('fr-FR')
const LISTE = 'w-full px-2 py-1.5 text-xs bg-white border border-gray-200 rounded-md text-gray-700 focus:outline-none focus:ring-1 focus:ring-blue-400'
const TITRE = 'text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2'

interface Props {
  choisis: ChoixInfos
  onChange: (c: ChoixInfos) => void
}

export default function FiltresInfos({ choisis, onChange }: Props) {
  const { annee, lieu } = choisis
  const [choix, setChoix] = useState<Choix | null>(null)
  useEffect(() => {
    let actuel = true
    documentsApi.filtres({ annee, lieu }).then(c => { if (actuel) setChoix(c) }).catch(() => { /* comme les catégories : absent */ })
    return () => { actuel = false }
  }, [annee, lieu])

  // Le choix en cours reste dans sa liste, même s'il n'a plus aucun document.
  const annees = choix?.annees ?? []
  const lieux = choix?.lieux ?? []
  const toutesAnnees = annee == null || annees.some(a => a.annee === annee) ? annees : [{ annee, nb: 0 }, ...annees]
  const cle = lieu ? cleLieu(lieu.nom, lieu.pays) : ''
  const tousLieux = !lieu || lieux.some(l => cleLieu(l.lieu, l.pays) === cle) ? lieux : [...lieux, { lieu: lieu.nom, pays: lieu.pays, nb: 0 }]

  const choisirLieu = (v: string) => {
    const l = tousLieux.find(x => cleLieu(x.lieu, x.pays) === v)
    onChange({ annee, lieu: l && { nom: l.lieu, pays: l.pays } })
  }

  return (
    <>
      {toutesAnnees.length > 0 && (
        <div>
          <h3 className={TITRE}>Année</h3>
          <select aria-label="Filtrer par année" className={LISTE} value={annee ?? ''}
            onChange={e => onChange({ annee: e.target.value ? Number(e.target.value) : undefined, lieu })}>
            <option value="">Toutes</option>
            {toutesAnnees.map(a => <option key={a.annee} value={a.annee}>{a.annee} ({nombre(a.nb)})</option>)}
          </select>
        </div>
      )}
      {tousLieux.length > 0 && (
        <div>
          <h3 className={TITRE}>Lieu</h3>
          <select aria-label="Filtrer par lieu" className={LISTE} value={cle} onChange={e => choisirLieu(e.target.value)}>
            <option value="">Tous</option>
            {lieuxParPays(tousLieux).map(g => (
              <optgroup key={g.pays} label={g.pays}>
                {g.lieux.map(l => <option key={l.lieu} value={cleLieu(l.lieu, l.pays)}>{l.lieu} ({nombre(l.nb)})</option>)}
              </optgroup>
            ))}
          </select>
        </div>
      )}
    </>
  )
}

/** Les filtres en cours, au-dessus de la liste ou des résultats. */
export function PucesInfos({ choisis, onChange }: Props) {
  const { annee, lieu } = choisis
  const puce = (icone: React.ReactNode, texte: string, retirer: () => void) => (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
      {icone}<strong>{texte}</strong>
      <button type="button" onClick={retirer} className="ml-0.5 hover:text-blue-900" title="Retirer le filtre"
        aria-label={`Retirer le filtre ${texte}`}><X size={12} /></button>
    </span>
  )
  if (annee == null && !lieu) return null
  return (
    <div className="flex items-center gap-2 mb-3 text-xs flex-wrap">
      {annee != null && puce(<CalendarDays size={12} />, String(annee), () => onChange({ lieu }))}
      {lieu && puce(<MapPin size={12} />, lieu.nom, () => onChange({ annee }))}
    </div>
  )
}
