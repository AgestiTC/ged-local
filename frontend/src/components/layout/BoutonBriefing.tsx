/**
 * BoutonBriefing — ☕ dans l'en-tête : le briefing du jour (plan mails/agenda, D8, 27/11/2026)
 * ============================================================================================
 * Rendez-vous, tâches, mails prioritaires et échéances des dossiers, résumés par l'IA LOCALE vers 6 h
 * (ou à la demande : « Préparer »). Sous le texte, les ÉLÉMENTS cités, cliquables : on vérifie d'un coup
 * d'œil que rien n'est inventé. Sans IA (indisponible, rien à dire), la liste des faits, jamais un
 * panneau vide. Invisible sans session (le briefing est personnel).
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { clsx } from 'clsx'
import { boutonIntegre, useEntete } from './enteteIntegre'
import { ChevronDown, ChevronRight, Coffee, Loader2, RefreshCw } from 'lucide-react'
import { briefingApi, extractApiError, type Briefing } from '../../api'
import { useToast } from '../common/Toast'
import { grouperSources, originePreparation } from '../../utils/briefing'
import BriefingHomeAssistant from '../briefing/BriefingHomeAssistant'

const SUIVI_MS = 4_000
const SUIVI_MAX = 45          // ≈ 3 minutes : au-delà, l'IA est occupée ailleurs ; on relira à la réouverture

export default function BoutonBriefing() {
  const { integre } = useEntete()
  const toast = useToast()
  const [disponible, setDisponible] = useState(true)
  const [ouvert, setOuvert] = useState(false)
  const [b, setB] = useState<Briefing | null>(null)
  const [ha, setHa] = useState(false)
  const zone = useRef<HTMLDivElement>(null)
  const suivi = useRef(0)

  const relire = useCallback(() =>
    briefingApi.lire()
      .then(x => { setB(x); setDisponible(true) })
      .catch(() => setDisponible(false)), [])

  useEffect(() => { relire() }, [relire])
  useEffect(() => { if (ouvert) relire() }, [ouvert, relire])

  // Pendant la préparation, relire jusqu'à ce que le texte arrive (job durable, pas d'attente dans la requête).
  useEffect(() => {
    if (!b?.en_cours) { suivi.current = 0; return }
    if (suivi.current >= SUIVI_MAX) return
    const t = setTimeout(() => { suivi.current += 1; relire() }, SUIVI_MS)
    return () => clearTimeout(t)
  }, [b, relire])

  useEffect(() => {
    if (!ouvert) return
    // Un clic dans une fenêtre de confirmation (« Remplacer le jeton ? ») n'est pas un clic « dehors ».
    const fermer = (e: MouseEvent) => {
      const cible = e.target as HTMLElement
      if (!zone.current?.contains(cible) && !cible.closest?.('[aria-modal="true"]')) setOuvert(false)
    }
    document.addEventListener('mousedown', fermer)
    return () => document.removeEventListener('mousedown', fermer)
  }, [ouvert])

  const preparer = async () => {
    try {
      await briefingApi.preparer()
      suivi.current = 0
      setB(x => x && { ...x, en_cours: true })
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  if (!disponible) return null

  return (
    <div ref={zone} className="relative">
      <button type="button" onClick={() => setOuvert(o => !o)} title="Briefing du jour" aria-label="Briefing du jour"
        className={clsx('relative p-1.5 rounded-md text-gray-500 hover:text-amber-700 hover:bg-gray-100 dark:hover:bg-gray-800', boutonIntegre(integre))}>
        <Coffee size={16} />
        {b?.par === 'ia' && !ouvert && (
          <span className="absolute top-0.5 right-0.5 w-1.5 h-1.5 rounded-full bg-amber-500" aria-hidden />
        )}
      </button>

      {ouvert && (
        <div className="absolute right-0 top-full mt-1 w-96 max-w-[calc(100vw-2rem)] max-h-[80vh] overflow-y-auto bg-white border border-gray-200 rounded-lg shadow-lg z-50 text-xs">
          <div className="flex items-center justify-between px-3 py-2 border-b border-gray-100">
            <span className="flex items-center gap-1.5 font-semibold text-gray-700">
              <Coffee size={14} className="text-amber-700" /> Briefing du jour
            </span>
            <button type="button" onClick={preparer} disabled={!b || b.en_cours}
              title="Préparer avec l'IA locale (quelques dizaines de secondes)"
              className="flex items-center gap-1 px-2 py-0.5 rounded border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50">
              {b?.en_cours ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
              {b?.en_cours ? 'Préparation…' : b?.par === 'ia' ? 'Refaire' : 'Préparer'}
            </button>
          </div>
          {!b ? (
            <p className="px-3 py-4 text-gray-400 text-center"><Loader2 size={14} className="animate-spin inline" /> Chargement…</p>
          ) : (
            <div className="flex flex-col gap-3 px-3 py-3">
              <p className="text-sm text-gray-800 leading-relaxed whitespace-pre-line">{b.texte}</p>
              <p className="text-[11px] text-gray-400">{originePreparation(b)}</p>
              {b.sources.length > 0 && (
                <div className="flex flex-col gap-1.5 border-t border-gray-100 pt-2">
                  <span className="text-[11px] font-medium text-gray-500">D'après</span>
                  {grouperSources(b.sources).map(g => (
                    <div key={g.type}>
                      <Link to={g.items[0].lien} onClick={() => setOuvert(false)}
                        className="text-[11px] font-medium text-blue-600 hover:underline">{g.libelle}</Link>
                      <ul className="pl-3">
                        {g.items.map((s, i) => (
                          <li key={i} className="text-gray-600 truncate" title={`${s.titre} — ${s.detail}`}>
                            {s.titre} <span className="text-gray-400">· {s.detail}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
              <div className="border-t border-gray-100 pt-2">
                <button type="button" onClick={() => setHa(v => !v)} aria-expanded={ha}
                  className="flex items-center gap-1 text-[11px] font-medium text-gray-600 hover:text-blue-600">
                  {ha ? <ChevronDown size={12} /> : <ChevronRight size={12} />} Le faire lire par Home Assistant
                </button>
                {ha && <div className="mt-2"><BriefingHomeAssistant /></div>}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
