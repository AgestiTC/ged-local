/**
 * Un seul voyant « Services » dans l'en-tête (16/12/2026), à la place de quatre pastilles nommées (Tika,
 * Ollama, Antivirus, Transcription) qui faisaient passer la barre sur deux lignes.
 * Tout va bien : pastille verte et « Services ». Un souci : la pastille prend sa couleur et le texte le
 * nomme (« Ollama en panne », « 2 services en panne »). Un clic ouvre le détail de chaque service.
 */
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { clsx } from 'clsx'
import { boutonIntegre, useEntete } from './enteteIntegre'

/**
 * ok · busy (joignable mais lent) · down (injoignable) · inconnu (la passerelle ne sait pas) · geco (le local
 * est absent mais IA GECO sert les demandes : PAS une panne, 19/12/2026) · null (pas encore lu).
 */
export type EtatService = 'ok' | 'busy' | 'down' | 'inconnu' | 'geco' | null
export interface Service { nom: string; titre?: string; etat: EtatService; libelle?: string | null }

const COULEUR: Record<string, string> = { ok: 'bg-green-500', busy: 'bg-amber-400', down: 'bg-red-500', inconnu: 'bg-gray-300', geco: 'bg-green-500' }
const MOT: Record<string, string> = { ok: 'disponible', busy: 'occupé', down: 'en panne', inconnu: 'état inconnu', geco: 'sur IA GECO' }
const GRAVITE: Record<string, number> = { down: 3, busy: 2, inconnu: 1, geco: 0, ok: 0 }

/** Pastille « IA GECO » devant un service servi par GECO (mêmes couleurs que le bouton IA GECO de l'en-tête). */
function PastilleGeco() {
  return <span className="inline-block mr-1 px-1 rounded-full bg-amber-200 text-amber-950 text-[9px] font-bold tracking-wide align-middle">IA GECO</span>
}

/** Le résumé affiché sur le bouton. Fonction PURE (testée). */
export function resumeServices(services: Service[]): { etat: EtatService; texte: string } {
  const lus = services.filter(s => s.etat !== null)
  if (lus.length === 0) return { etat: null, texte: 'Services' }
  const pire = lus.reduce((a, s) => (GRAVITE[s.etat!] > GRAVITE[a.etat!] ? s : a))
  // Servi par IA GECO : vert, comme un service disponible (la pastille « IA GECO » le dit dans le détail).
  if (pire.etat === 'ok' || pire.etat === 'geco') return { etat: 'ok', texte: 'Services' }
  if (pire.etat === 'inconnu') return { etat: pire.etat, texte: 'Services' }
  const touches = lus.filter(s => s.etat === pire.etat)
  return { etat: pire.etat, texte: touches.length === 1 ? `${touches[0].nom} ${MOT[pire.etat!]}` : `${touches.length} services ${pire.etat === 'down' ? 'en panne' : 'occupés'}` }
}

export default function VoyantServices({ services }: { services: Service[] }) {
  const { integre } = useEntete()
  const [ouvert, setOuvert] = useState(false)
  const zone = useRef<HTMLSpanElement>(null)
  const { etat, texte } = resumeServices(services)
  const souci = etat === 'down' || etat === 'busy'

  useEffect(() => {
    if (!ouvert) return
    const dehors = (e: MouseEvent) => { if (!zone.current?.contains(e.target as Node)) setOuvert(false) }
    const touche = (e: KeyboardEvent) => { if (e.key === 'Escape') setOuvert(false) }
    document.addEventListener('mousedown', dehors)
    document.addEventListener('keydown', touche)
    return () => { document.removeEventListener('mousedown', dehors); document.removeEventListener('keydown', touche) }
  }, [ouvert])

  return (
    <span ref={zone} className="relative">
      <button type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert} aria-haspopup="dialog"
        title="État des services" aria-label={`État des services : ${texte}`}
        className={clsx('flex items-center gap-1.5 px-2 py-1 rounded-md hover:bg-gray-100',
          souci ? 'font-medium ' + (etat === 'down' ? 'text-red-700' : 'text-amber-800') : 'text-gray-500',
          boutonIntegre(integre))}>
        <span aria-hidden className={clsx('w-2 h-2 rounded-full inline-block', etat ? COULEUR[etat] : 'bg-gray-300')} />
        {/* Sans souci, le mot ne s'affiche que sur grand écran : une pastille verte suffit ailleurs. Avec un souci,
            pas sur téléphone non plus (« 3 services en panne » faisait passer l'en-tête sur deux lignes, 24/12) :
            la pastille rouge et le libellé accessible restent, le détail est à un toucher. */}
        <span className={clsx(souci ? 'hidden sm:inline' : 'hidden 2xl:inline')}>{texte}</span>
      </button>
      {ouvert && (
        <div role="dialog" aria-label="État des services"
          className="absolute right-0 top-full mt-1 w-80 max-w-[90vw] bg-white border border-gray-200 rounded-lg shadow-lg z-50 p-2 text-sm">
          <ul className="divide-y divide-gray-100">
            {services.map(s => (
              <li key={s.nom} className="flex items-start gap-2 py-1.5 px-1">
                <span aria-hidden className={clsx('mt-1.5 w-2 h-2 rounded-full shrink-0', s.etat ? COULEUR[s.etat] : 'bg-gray-300')} />
                <span className="min-w-0">
                  {s.etat === 'geco' && <PastilleGeco />}
                  <span className="text-gray-800">{s.titre ?? s.nom}</span>
                  <span className="text-gray-500"> — {s.etat ? MOT[s.etat] : 'lecture…'}</span>
                  {s.libelle && <span className="block text-xs text-gray-500">{s.libelle}</span>}
                </span>
              </li>
            ))}
          </ul>
          <Link to="/settings?section=set-services" onClick={() => setOuvert(false)}
            className="block mt-1 px-1 pt-1.5 border-t border-gray-100 text-xs text-blue-700 hover:underline">
            Services et modèles IA…
          </Link>
        </div>
      )}
    </span>
  )
}
