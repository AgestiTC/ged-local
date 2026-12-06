/** Agenda › vue « Jour » : une journée en colonne unique, heure par heure ; un clic sur un créneau libre crée un RDV. */
import { useEffect, useMemo, useRef, useState } from 'react'
import type { AgendaEvenement } from '../../api'
import { cleJour, plage } from '../../utils/agenda'
import { MINUTES_JOUR, minuteDeDepart, minutesDuJour, placerJour } from '../../utils/agendaJour'

const PX_HEURE = 48
const HEURES = Array.from({ length: 24 }, (_, h) => h)
const px = (minutes: number) => (minutes * PX_HEURE) / 60
const hhmm = (h: number) => `${String(h).padStart(2, '0')}:00`

export default function VueJour({ jour, evenements, onOuvrir, onNouveau }: {
  jour: Date
  evenements: AgendaEvenement[]
  onOuvrir: (e: AgendaEvenement) => void
  /** Absent = aucun agenda en écriture : les créneaux ne sont pas cliquables. */
  onNouveau?: (heure: string) => void
}) {
  const cle = cleJour(jour)
  const { bandeau, places } = useMemo(() => placerJour(evenements, jour), [evenements, jour])
  const [maintenant, setMaintenant] = useState(() => new Date())
  const defile = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const t = window.setInterval(() => setMaintenant(new Date()), 60_000)
    return () => window.clearInterval(t)
  }, [])

  const aujourdhui = cleJour(maintenant) === cle
  const premier = places.length ? places[0].haut : null
  useEffect(() => {
    const n = new Date()
    const depart = minuteDeDepart(premier, cleJour(n) === cle ? minutesDuJour(n) : null)
    if (defile.current) defile.current.scrollTop = px(depart)
  }, [cle, premier])

  return (
    <>
      {bandeau.length > 0 && (
        <div className="flex flex-col gap-0.5 p-1 border-b border-gray-100 max-h-32 overflow-y-auto shrink-0">
          {bandeau.map(e => (
            <button key={e.id} type="button" onClick={() => onOuvrir(e)} title={`${plage(e)} · ${e.titre}`}
              className="text-left text-xs rounded px-2 py-1 truncate shrink-0 text-white" style={{ backgroundColor: e.couleur }}>
              {e.titre}
            </button>
          ))}
        </div>
      )}
      <div ref={defile} className="flex-1 min-h-0 overflow-y-auto">
        <div className="relative" style={{ height: px(MINUTES_JOUR) }}>
          {HEURES.map(h => (
            <div key={h} className="absolute inset-x-0 flex border-b border-gray-100" style={{ top: px(h * 60), height: PX_HEURE }}>
              <span className="w-14 shrink-0 px-2 pt-0.5 text-[11px] text-gray-500 border-r border-gray-100">{hhmm(h)}</span>
              {onNouveau && (
                // Hors tabulation : au clavier, « Nouveau rendez-vous » fait la même chose sans 24 arrêts.
                <button type="button" tabIndex={-1} onClick={() => onNouveau(hhmm(h))}
                  aria-label={`Nouveau rendez-vous à ${hhmm(h)}`} className="flex-1 hover:bg-blue-50/60" />
              )}
            </div>
          ))}
          <div className="absolute inset-y-0 left-14 right-2 pointer-events-none">
            {places.map(p => (
              <button key={p.ev.id} type="button" onClick={() => onOuvrir(p.ev)} title={`${plage(p.ev)} · ${p.ev.titre}`}
                className="absolute flex flex-col justify-start pointer-events-auto text-left text-xs leading-tight rounded border border-gray-200 border-l-4 bg-white hover:bg-gray-50 shadow-sm px-1.5 py-1 overflow-hidden"
                style={{
                  top: px(p.haut), height: px(p.bas - p.haut) - 1, borderLeftColor: p.ev.couleur,
                  left: `calc(${(100 * p.colonne) / p.colonnes}% + 2px)`, width: `calc(${100 / p.colonnes}% - 2px)`,
                }}>
                <span className="block truncate text-gray-800">
                  <span className="text-gray-500 mr-1">{plage(p.ev)}</span>{p.ev.titre}
                </span>
                {p.ev.lieu && <span className="block truncate text-[11px] text-gray-500">{p.ev.lieu}</span>}
              </button>
            ))}
            {aujourdhui && (
              <div data-testid="maintenant" className="absolute inset-x-0 border-t-2 border-red-500" style={{ top: px(minutesDuJour(maintenant)) }} />
            )}
          </div>
        </div>
      </div>
    </>
  )
}
