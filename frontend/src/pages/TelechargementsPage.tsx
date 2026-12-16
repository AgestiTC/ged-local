/**
 * Téléchargements — Matothèque cliente de SeedMover (plan lycostorrent + SeedMover, étape 3 : lecture seule).
 * La file en cours, les règles de récupération, l'historique et les connexions, relus régulièrement.
 * Une panne de SeedMover laisse à l'écran la dernière lecture réussie.
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import clsx from 'clsx'
import { Download, ExternalLink, Loader2, Settings } from 'lucide-react'
import { extractApiError } from '../api'
import { lireEtatTelechargements, type EtatTelechargements, type Transfert } from '../api/telechargements'
import { usePolling } from '../hooks/usePolling'
import { formatOctets } from '../utils/format'

const REGLAGE = '/settings?section=set-telechargements'

const STATUTS: Record<string, { libelle: string; cls: string }> = {
  queued: { libelle: 'En attente', cls: 'bg-gray-100 text-gray-700' },
  running: { libelle: 'En cours', cls: 'bg-blue-100 text-blue-800' },
  paused: { libelle: 'En pause', cls: 'bg-amber-100 text-amber-800' },
  done: { libelle: 'Terminé', cls: 'bg-emerald-100 text-emerald-800' },
  cancelled: { libelle: 'Annulé', cls: 'bg-gray-100 text-gray-600' },
  error: { libelle: 'Échec', cls: 'bg-red-100 text-red-800' },
}
export const statutLisible = (s: string) => STATUTS[s] ?? { libelle: s, cls: 'bg-gray-100 text-gray-700' }

/** « 2026-12-16 10:01:00 » (heure de SeedMover) → « 16/12 10:01 ». */
export function quand(d: string | null): string {
  const m = d?.match(/^\d{4}-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/)
  return m ? `${m[2]}/${m[1]} ${m[3]}:${m[4]}` : (d ?? '')
}

export const pourcentage = (t: Transfert) =>
  t.octets_total > 0 ? Math.min(100, Math.round((t.octets_faits / t.octets_total) * 100)) : null

function Pastille({ statut }: { statut: string }) {
  const s = statutLisible(statut)
  return <span className={clsx('text-[11px] px-1.5 py-0.5 rounded font-medium whitespace-nowrap', s.cls)}>{s.libelle}</span>
}

function Bloc({ titre, nombre, children }: { titre: string; nombre?: number; children: ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-3 sm:p-4">
      <h2 className="text-sm font-semibold text-gray-800 mb-2">{titre}{nombre !== undefined && <span className="ml-1.5 text-gray-400 font-normal">{nombre}</span>}</h2>
      {children}
    </section>
  )
}

function LigneTransfert({ t, enCours }: { t: Transfert; enCours: boolean }) {
  const pc = pourcentage(t)
  return (
    <li className="py-2 border-b border-gray-100 last:border-0">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <div className="text-sm font-medium text-gray-800 break-words">{t.nom}</div>
          <div className="text-xs text-gray-500 break-words">
            {t.source} → {t.destination}{t.chemin_destination && <> › {t.chemin_destination}</>}
          </div>
        </div>
        <Pastille statut={t.statut} />
      </div>
      {enCours && t.statut === 'queued' && <div className="text-xs text-gray-400 mt-0.5">En file depuis {quand(t.mis_en_file)}{t.octets_total > 0 && <> · {formatOctets(t.octets_total)}</>}</div>}
      {enCours && t.statut !== 'queued' && pc !== null && (
        <div className="mt-1.5 flex items-center gap-2">
          <div className="h-1.5 flex-1 rounded-full bg-gray-100 overflow-hidden" role="progressbar" aria-valuenow={pc} aria-valuemin={0} aria-valuemax={100} aria-label={`${t.nom} : ${pc} %`}>
            <div className="h-full bg-blue-600" style={{ width: `${pc}%` }} />
          </div>
          <span className="text-xs text-gray-500 whitespace-nowrap">{pc} % · {formatOctets(t.octets_faits)} / {formatOctets(t.octets_total)}</span>
        </div>
      )}
      {!enCours && <div className="text-xs text-gray-400 mt-0.5">{quand(t.fin || t.mis_en_file)}{t.octets_total > 0 && <> · {formatOctets(t.octets_total)}</>}</div>}
      {t.erreur && <div className="text-xs text-red-700 mt-0.5 break-words">{t.erreur}</div>}
    </li>
  )
}

export default function TelechargementsPage() {
  const [etat, setEtat] = useState<EtatTelechargements | null>(null)
  const [lu, setLu] = useState<EtatTelechargements | null>(null)   // dernière lecture réussie
  const [echec, setEchec] = useState<string | null>(null)

  const charger = useCallback(async () => {
    try {
      const e = await lireEtatTelechargements()
      setEtat(e); setEchec(null)
      if (e.reglee && !e.erreur) setLu(e)
    } catch (e) { setEchec(extractApiError(e, 'Chargement impossible')) }
  }, [])
  useEffect(() => { void charger() }, [charger])
  const actif = !!lu?.file?.some(t => t.statut === 'running' || t.statut === 'queued')
  usePolling(charger, { intervalle: 5000, intervalleAuRepos: 60_000, actif, immediat: false })

  const d = lu
  const ligne = echec ?? (etat?.erreur
    ? `SeedMover ne répond pas : ${etat.erreur}${d ? ' — dernière lecture affichée.' : ''}`
    : d ? `SeedMover ${d.version ?? ''}${d.en_pause ? ' · file en pause' : ''}` : null)

  return (
    <div className="p-3 sm:p-6 max-w-7xl mx-auto">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-bold flex items-center gap-2"><Download size={20} className="text-indigo-600" /> Téléchargements</h1>
          <p className="text-sm text-gray-500">Les transferts de SeedMover, de la seedbox vers le NAS.</p>
          {ligne && <p className={clsx('text-xs mt-1 break-words', echec || etat?.erreur ? 'text-amber-700' : 'text-gray-500')}>{ligne}</p>}
        </div>
        <div className="flex items-center gap-2">
          <Link to={REGLAGE} className="p-2 rounded-md border border-gray-300 hover:bg-gray-50" title="Régler SeedMover" aria-label="Régler SeedMover"><Settings size={14} /></Link>
          {etat?.url && <a href={etat.url} target="_blank" rel="noopener noreferrer"
            className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50">
            <ExternalLink size={14} /> Ouvrir SeedMover</a>}
        </div>
      </div>

      {!etat && !echec && <div className="flex justify-center py-12 text-gray-400"><Loader2 className="animate-spin" /></div>}

      {etat && !etat.reglee && (
        <div className="bg-white rounded-xl border border-gray-200 p-6 text-sm text-gray-600 text-center">
          SeedMover n'est pas encore réglé. <Link to={REGLAGE} className="text-blue-600 underline">Indiquer son adresse et le compte</Link>.
        </div>
      )}

      {d && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Bloc titre="En cours" nombre={d.file?.length ?? 0}>
            {d.file?.length ? <ul>{d.file.map(t => <LigneTransfert key={t.id} t={t} enCours />)}</ul>
              : <p className="text-sm text-gray-400">Rien en cours.</p>}
          </Bloc>
          <Bloc titre="Règles de récupération" nombre={d.regles?.length ?? 0}>
            {d.regles?.length ? (
              <ul>{d.regles.map(r => (
                <li key={r.id} className="py-2 border-b border-gray-100 last:border-0">
                  <div className="flex items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-medium text-gray-800">{r.nom}</div>
                      <div className="text-xs text-gray-500 break-words">{r.source} → {r.destination}</div>
                      {r.filtre && r.filtre !== '.*' && <div className="text-xs text-gray-400 break-all">Noms : <code>{r.filtre}</code></div>}
                    </div>
                    <span className={clsx('text-[11px] px-1.5 py-0.5 rounded font-medium', r.active ? 'bg-emerald-100 text-emerald-800' : 'bg-gray-100 text-gray-600')}>
                      {r.active ? 'Active' : 'Arrêtée'}</span>
                  </div>
                  <div className="text-xs text-gray-400 mt-0.5">{r.deja_vus} élément{r.deja_vus > 1 ? 's' : ''} déjà récupéré{r.deja_vus > 1 ? 's' : ''}</div>
                </li>))}</ul>
            ) : <p className="text-sm text-gray-400">Aucune règle.</p>}
          </Bloc>
          <Bloc titre="Derniers transferts" nombre={d.historique?.length ?? 0}>
            {d.historique?.length ? <ul>{d.historique.map(t => <LigneTransfert key={t.id} t={t} enCours={false} />)}</ul>
              : <p className="text-sm text-gray-400">Aucun transfert terminé.</p>}
          </Bloc>
          <Bloc titre="Connexions de SeedMover" nombre={d.connexions?.length ?? 0}>
            <ul className="flex flex-wrap gap-2">{d.connexions?.map(c => (
              <li key={c.id ?? c.nom} className="text-xs px-2 py-1 rounded-md bg-gray-50 border border-gray-200">
                {c.nom} <span className="text-gray-400">· {c.type}{c.lecture_seule ? ' · lecture seule' : ''}</span></li>))}</ul>
          </Bloc>
        </div>
      )}
    </div>
  )
}
