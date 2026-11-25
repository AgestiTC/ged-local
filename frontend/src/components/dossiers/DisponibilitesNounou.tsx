/**
 * DisponibilitesNounou — places, vacances scolaires et grille d'horaires d'une fiche (25/11/2026).
 *
 * Demandé le 13/09 sur le modèle d'une fiche d'assistante maternelle en ligne. Trois règles :
 * - « non renseigné » est un état à part, jamais confondu avec « non » (une fiche à moitié remplie
 *   ne doit pas écarter quelqu'un qu'on n'a pas encore interrogé) ;
 * - PLUSIEURS plages par jour (9 h-12 h puis 14 h-18 h : une seule forcerait à mentir sur la pause) ;
 * - un jour sans plage est HACHURÉ : le trou doit se voir.
 * La grille s'enregistre d'un bloc (bouton), le serveur la valide et dit pourquoi s'il la refuse.
 */
import { useEffect, useState } from 'react'
import { Plus, X, Save } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError, visitesApi, type GrilleHoraires, type Intervenant } from '../../api'
import { useToast } from '../common/Toast'
import { JOURS, erreurPlage, formatHeures, heuresSemaine, plageSuivante } from '../../utils/horaires'

const HACHURE = { backgroundImage: 'repeating-linear-gradient(45deg, #f3f4f6 0, #f3f4f6 6px, transparent 6px, transparent 12px)' }

export default function DisponibilitesNounou({ data, onChange, onRecharger }: {
  data: Intervenant
  /** Champ simple modifié (place, date, vacances) : même chemin que le reste de la fiche. */
  onChange: (champ: string, valeur: unknown) => void | Promise<void>
  /** Après l'enregistrement de la grille : relire la fiche. */
  onRecharger: () => void | Promise<void>
}) {
  const toast = useToast()
  const [grille, setGrille] = useState<GrilleHoraires>(data.horaires ?? {})
  const [enCours, setEnCours] = useState(false)
  useEffect(() => { setGrille(data.horaires ?? {}) }, [data.id, data.horaires])

  // Comparaison sans les jours vides : ajouter puis retirer une plage ne laisse rien « à enregistrer ».
  const propre = (g: GrilleHoraires) =>
    Object.fromEntries(JOURS.filter(j => (g[j] ?? []).length).map(j => [j, g[j]]))
  const modifiee = JSON.stringify(propre(grille)) !== JSON.stringify(propre(data.horaires ?? {}))
  const invalides = JOURS.some(j => (grille[j] ?? []).some(p => erreurPlage(p)))

  const majJour = (jour: string, plages: NonNullable<GrilleHoraires[string]>) =>
    setGrille(g => ({ ...g, [jour]: plages }))

  const enregistrer = async () => {
    setEnCours(true)
    try {
      await visitesApi.modifier(data.id, { horaires: propre(grille) })
      await onRecharger()
      toast.success('Grille enregistrée')
    } catch (e) {
      toast.error(`Grille refusée : ${extractApiError(e)}`)
    } finally { setEnCours(false) }
  }

  const total = heuresSemaine(grille)

  return (
    <div className="flex flex-col gap-2.5 border-t border-gray-100 pt-2.5">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">Disponibilités</p>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <label className="flex flex-col gap-0.5">
          <span className="text-xs text-gray-500">Place</span>
          <select value={data.place_dispo ?? ''} aria-label="Place"
            onChange={e => onChange('place_dispo', e.target.value || null)}
            className={clsx('text-sm border rounded-md px-2 py-1.5 bg-white',
              data.place_dispo ? 'border-gray-200' : 'border-dashed border-gray-300 text-gray-400')}>
            <option value="">Non renseigné</option>
            <option value="oui">Place disponible</option>
            <option value="a_partir_du">Disponible à partir du…</option>
            <option value="non">Pas de place sur les prochains mois</option>
          </select>
        </label>
        {data.place_dispo === 'a_partir_du' ? (
          <label className="flex flex-col gap-0.5">
            <span className="text-xs text-gray-500">À partir du</span>
            <input type="date" defaultValue={data.disponible_le ?? ''} key={data.disponible_le ?? ''}
              onBlur={e => { const v = e.target.value || null; if (v !== data.disponible_le) onChange('disponible_le', v) }}
              className="text-sm border border-gray-200 rounded-md px-2 py-1.5" />
          </label>
        ) : <span className="hidden sm:block" />}
        <label className="flex flex-col gap-0.5">
          <span className="text-xs text-gray-500">Vacances scolaires</span>
          <select value={data.vacances_scolaires ?? ''} aria-label="Vacances scolaires"
            onChange={e => onChange('vacances_scolaires', e.target.value || null)}
            className={clsx('text-sm border rounded-md px-2 py-1.5 bg-white',
              data.vacances_scolaires ? 'border-gray-200' : 'border-dashed border-gray-300 text-gray-400')}>
            <option value="">Non renseigné</option>
            <option value="oui">Travaille pendant les vacances</option>
            <option value="non">Ne travaille pas pendant les vacances</option>
          </select>
        </label>
      </div>

      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-gray-500">Horaires proposés</span>
        <span className="text-xs text-gray-600" aria-live="polite">
          {total > 0 ? <>Total : <strong>{formatHeures(total)}</strong> par semaine</> : 'Aucune plage saisie'}
        </span>
      </div>
      <div className="flex flex-col divide-y divide-gray-100 border border-gray-200 rounded-md">
        {JOURS.map(jour => {
          const plages = grille[jour] ?? []
          return (
            <div key={jour} className="flex items-center gap-2 px-2 py-1.5 flex-wrap">
              <span className="w-20 text-xs font-medium text-gray-600 capitalize">{jour}</span>
              {plages.length === 0 ? (
                <span className="flex-1 min-w-[8rem] text-[11px] text-gray-400 italic rounded px-2 py-1" style={HACHURE}>
                  ne travaille pas
                </span>
              ) : (
                <div className="flex-1 flex flex-wrap gap-1.5">
                  {plages.map((p, k) => {
                    const err = erreurPlage(p)
                    const maj = (champ: 'debut' | 'fin', v: string) =>
                      majJour(jour, plages.map((q, n) => n === k ? { ...q, [champ]: v } : q))
                    return (
                      <span key={k} title={err ?? undefined}
                        className={clsx('flex items-center gap-1 rounded-md border px-1.5 py-0.5',
                          err ? 'border-rose-300 bg-rose-50' : 'border-gray-200 bg-gray-50')}>
                        <input type="time" value={p.debut} aria-label={`${jour} début ${k + 1}`}
                          onChange={e => maj('debut', e.target.value)} className="text-xs bg-transparent" />
                        –
                        <input type="time" value={p.fin} aria-label={`${jour} fin ${k + 1}`}
                          onChange={e => maj('fin', e.target.value)} className="text-xs bg-transparent" />
                        <button type="button" aria-label={`Retirer la plage ${k + 1} du ${jour}`}
                          onClick={() => majJour(jour, plages.filter((_, n) => n !== k))}
                          className="text-gray-400 hover:text-rose-600"><X size={12} /></button>
                      </span>
                    )
                  })}
                </div>
              )}
              {plages.length < 4 && (
                <button type="button" aria-label={`Ajouter une plage le ${jour}`}
                  onClick={() => majJour(jour, [...plages, plageSuivante(plages)])}
                  className="text-gray-400 hover:text-blue-600"><Plus size={14} /></button>
              )}
            </div>
          )
        })}
      </div>
      {/* Sous la grille : ce qu'aucune case ne dit. La grille dit la règle, le texte les exceptions. */}
      <label className="flex flex-col gap-0.5">
        <span className="text-xs text-gray-500">Exceptions et précisions</span>
        <input type="text" defaultValue={data.disponibilite ?? ''} key={data.disponibilite ?? ''}
          placeholder="Ex. : sauf le mercredi pendant les vacances, souplesse le vendredi"
          onBlur={e => { const v = e.target.value.trim() || null; if (v !== (data.disponibilite ?? null)) onChange('disponibilite', v) }}
          className="text-sm border border-gray-200 rounded-md px-2 py-1.5" />
      </label>

      {modifiee && (
        <button type="button" onClick={enregistrer} disabled={enCours || invalides}
          title={invalides ? 'Une plage est impossible (en rouge)' : undefined}
          className="self-start flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:bg-gray-200 disabled:text-gray-400">
          <Save size={13} /> {invalides ? 'Plage impossible — à corriger' : 'Enregistrer la grille'}
        </button>
      )}
    </div>
  )
}
