/**
 * Rangement › Plan de classement — encart « Sagas » (plan docs/plan-sagas-films.md, étape 3, 28/11/2026).
 * Les sagas de films trouvées par Plex (tout de suite) puis par l'IA locale (la nuit) : on les renomme si
 * besoin, puis « Créer le dossier » ajoute `<rubrique>/<nom>` au plan et y PROPOSE les films — ils
 * apparaissent dans la colonne « Ranger dans » de la Carte ; un lot les rangera. « Ignorer » est retenu.
 */
import { useEffect, useState } from 'react'
import { Check, ChevronDown, ChevronRight, Clapperboard, EyeOff, Loader2, RefreshCw, Undo2 } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError } from '../../api'
import { sagasApi, type RechercheSagas, type SagaFilms } from '../../api/inventaire'
import { useToast } from '../common/Toast'

/** Libellé de la source d'une saga (« Plex », « IA · 78 % »). PURE. */
export function libelleSource(s: Pick<SagaFilms, 'source' | 'confiance'>): string {
  if (s.source === 'plex') return 'Plex'
  return s.confiance != null ? `IA · ${Math.round(s.confiance * 100)} %` : 'IA'
}

/** Le bandeau d'état des recherches ; null s'il n'y a rien à dire. PURE. */
export function bandeauSagas(plexConfigure: boolean, derniers: Partial<Record<'plan_sagas' | 'plan_sagas_ia', RechercheSagas>>): string | null {
  const ia = derniers.plan_sagas_ia
  const plex = derniers.plan_sagas
  const morceaux: string[] = []
  if (!plexConfigure) morceaux.push("Plex n'est pas configuré (Paramètres › Plex) : seule l'IA cherchera les sagas.")
  else if (plex?.message) morceaux.push(plex.message)
  if (ia && (ia.statut === 'pending' || ia.statut === 'running'))
    morceaux.push(ia.statut === 'running' ? "L'IA cherche les sagas des autres films…" : "L'IA cherchera les sagas des autres films cette nuit.")
  else if (ia?.message) morceaux.push(ia.message)
  return morceaux.length ? morceaux.join(' ') : null
}

export default function SagasFilms({ emplacementId, apresChangement }: { emplacementId: number; apresChangement: () => void }) {
  const toast = useToast()
  const [sagas, setSagas] = useState<SagaFilms[] | null>(null)
  const [bandeau, setBandeau] = useState<string | null>(null)
  const [occupe, setOccupe] = useState<number | 'chercher' | null>(null)
  const [ouverte, setOuverte] = useState<number | null>(null)
  const [noms, setNoms] = useState<Record<number, string>>({})
  const [voirIgnorees, setVoirIgnorees] = useState(false)

  const charger = async () => {
    try {
      const r = await sagasApi.lister(emplacementId)
      setSagas(r.sagas)
      setBandeau(bandeauSagas(r.plex_configure, r.derniers))
    } catch (err) { toast.error(extractApiError(err, 'Lecture des sagas impossible')) }
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { void charger() }, [emplacementId])

  const faire = async (cle: number | 'chercher', fn: () => Promise<string | void>) => {
    setOccupe(cle)
    try {
      const message = await fn()
      if (message) toast.success(message)
      await charger()
    } catch (err) { toast.error(extractApiError(err, 'Action impossible')) }
    finally { setOccupe(null) }
  }

  const accepter = (s: SagaFilms) => faire(s.id, async () => {
    const voulu = (noms[s.id] ?? s.nom).trim()
    if (voulu && voulu !== s.nom) await sagasApi.renommer(s.id, voulu)
    const r = await sagasApi.accepter(s.id)
    apresChangement()
    return `Dossier « ${r.dossier} » ajouté au plan : ${r.proposees} film(s) proposé(s) dans « Ranger dans ».`
      + (r.deja_decidees ? ` ${r.deja_decidees} déjà décidé(s), laissé(s) tel(s) quel(s).` : '')
  })

  const proposees = (sagas ?? []).filter(s => s.statut === 'proposee')
  const acceptees = (sagas ?? []).filter(s => s.statut === 'acceptee')
  const ignorees = (sagas ?? []).filter(s => s.statut === 'ignoree')

  return (
    <section className="border border-gray-200 rounded-lg p-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><Clapperboard size={16} /> Sagas de films</h2>
        <button type="button" disabled={occupe !== null} onClick={() => void faire('chercher', async () => {
          const r = await sagasApi.chercher(emplacementId)
          return r.statut === 'deja_en_file' ? 'Une recherche est déjà en file.' : 'Recherche lancée : Plex tout de suite, l\'IA cette nuit.'
        })} className="flex items-center gap-1 text-xs px-2 py-1 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">
          {occupe === 'chercher' ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} Chercher les sagas
        </button>
      </div>
      <p className="text-xs text-gray-500">Réunir les films d'une même suite (Dune, Astérix, James Bond 007…) dans un dossier.
        Plex les reconnaît par ses collections ; l'IA locale propose les autres. Rien ne bouge avant un lot.
        La recherche se relance seule après un scan qui trouve un film nouveau.</p>
      {bandeau && <p className="text-xs bg-amber-50 border border-amber-200 text-amber-800 rounded px-2 py-1">{bandeau}</p>}

      {sagas === null && <p className="text-xs text-gray-500 flex items-center gap-1"><Loader2 size={13} className="animate-spin" /> Chargement…</p>}
      {sagas !== null && proposees.length === 0 && (
        <p className="text-xs text-gray-500">{sagas.length ? 'Aucune nouvelle saga à proposer.' : 'Aucune saga pour l\'instant : lance une recherche.'}</p>)}

      <ul className="space-y-2">
        {proposees.map(s => (
          <li key={s.id} className="border border-gray-100 rounded p-2 space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-sm min-w-0">
              <button type="button" onClick={() => setOuverte(o => (o === s.id ? null : s.id))} aria-expanded={ouverte === s.id}
                aria-label={`Voir les films de ${s.nom}`} className="text-gray-400 hover:text-gray-700">
                {ouverte === s.id ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</button>
              <span className="text-gray-500 font-mono text-xs">{s.rubrique}/</span>
              <input value={noms[s.id] ?? s.nom} onChange={e => setNoms(n => ({ ...n, [s.id]: e.target.value }))}
                aria-label={`Nom du dossier de la saga ${s.nom}`}
                className="font-mono text-xs border border-gray-200 rounded px-1.5 py-0.5 w-48 max-w-full" />
              <span className={clsx('text-[11px] px-1.5 py-0.5 rounded', s.source === 'plex' ? 'bg-blue-50 text-blue-700' : 'bg-violet-50 text-violet-700')}
                title={s.raison ?? s.collection ?? undefined}>{libelleSource(s)}</span>
              <span className="text-xs text-gray-600">{s.nb_films} films{s.nb_ranges ? ` (dont ${s.nb_ranges} déjà rangé${s.nb_ranges > 1 ? 's' : ''})` : ''}</span>
              <span className="ml-auto flex gap-1.5">
                <button type="button" disabled={occupe !== null} onClick={() => void accepter(s)}
                  className="flex items-center gap-1 text-xs px-2 py-1 bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50">
                  {occupe === s.id ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />} Créer le dossier</button>
                <button type="button" disabled={occupe !== null}
                  onClick={() => void faire(s.id, async () => { await sagasApi.ignorer(s.id); return `« ${s.nom} » ne sera plus proposée.` })}
                  className="flex items-center gap-1 text-xs px-2 py-1 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">
                  <EyeOff size={13} /> Ignorer</button>
              </span>
            </div>
            {ouverte === s.id && (
              <ul className="text-xs text-gray-600 pl-6 space-y-0.5">
                {s.membres.map(m => (
                  <li key={m.chemin} className="flex gap-2 min-w-0">
                    <span className="font-mono truncate" title={m.chemin}>{m.chemin}</span>
                    {m.annee && <span className="text-gray-400">{m.annee}</span>}
                    {m.range && <span className="text-green-700">déjà rangé</span>}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>

      {acceptees.length > 0 && (
        <p className="text-xs text-gray-500">Dossiers créés : {acceptees.map(s => s.dossier).join(' · ')}</p>)}
      {ignorees.length > 0 && (
        <div className="text-xs text-gray-500">
          <button type="button" onClick={() => setVoirIgnorees(v => !v)} className="hover:underline">
            {voirIgnorees ? 'Masquer' : 'Voir'} les {ignorees.length} saga(s) ignorée(s)</button>
          {voirIgnorees && (
            <ul className="mt-1 space-y-1">
              {ignorees.map(s => (
                <li key={s.id} className="flex items-center gap-2">
                  <span className="font-mono">{s.dossier}</span>
                  <button type="button" disabled={occupe !== null}
                    onClick={() => void faire(s.id, async () => { await sagasApi.reprendre(s.id); return `« ${s.nom} » est de nouveau proposée.` })}
                    className="flex items-center gap-1 px-1.5 py-0.5 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">
                    <Undo2 size={12} /> Reprendre</button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
