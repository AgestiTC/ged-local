/**
 * JobsIndicator — widget « Tâches en cours » (Header)
 * ===================================================
 * Poll le résumé des jobs durables (`/api/jobs/summary`, un seul appel) toutes les 2,5 s, affiche un badge + une liste
 * déroulante (progression, annulation) et émet un toast à la complétion — même si on est
 * sur une autre page. Comme les jobs vivent en base, revenir/rouvrir l'appli les retrouve.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Loader2, ListChecks, X, CheckCircle2, AlertCircle, Ban } from 'lucide-react'
import { clsx } from 'clsx'
import { boutonIntegre, useEntete } from './enteteIntegre'
import { Link } from 'react-router-dom'
import { jobsApi, type JobInfo } from '../../api'
import { useJobsStore, jobActif } from '../../stores/jobsStore'
import { useToast } from '../common/Toast'
import { usePolling } from '../../hooks/usePolling'

const LABEL: Record<string, string> = {
  enrich: 'Analyse IA',
  analyze: 'Analyse du contenu',
  reprise_texte: 'Reprise du texte + IA',
  ia_contenu: 'Lecture du contenu',
  ia_enrich: 'Analyse IA',
  ia_embed: 'Indexation sémantique',
  extraction: 'Analyse complète',
  presentation: 'Présentation',
  comparatif: 'Tableau comparatif',
  rapport: 'Rapport',
  fill_template: 'Remplissage modèle',
  indexation: 'Indexation',
  sync_source: 'Synchronisation',
  reorg_apply: 'Rangement NAS',
  reorg_undo: 'Annulation rangement',
  rangement_appliquer: 'Rangement (lot)',
  rangement_annuler: 'Annulation d’un lot',
  plan_propositions: 'Plan de classement',
  plan_regles: 'Plan de classement (règles seules)',
  inventaire_scan: 'Inventaire (scan)',
  inventaire_nuit: 'Inventaire (nuit)',
  remarkable_synchro: 'Notes reMarkable',
  remarkable_transcription: 'Lecture d’une note',
  remarkable_lecture_directe: 'Lecture d’une note',
  remarkable_correction: 'Correction d’une note',
  remarkable_relecture: 'Contrôle d’une note',
  remarkable_envoi: 'Envoi sur la reMarkable',
  plaud_synchro: 'Enregistrements PLAUD',
  plaud_transcription: 'Transcription d’un enregistrement',
  demo: 'Démo',
}
const lab = (t: string) => LABEL[t] ?? t

// Tâches récentes montrées dans le menu : autant que le serveur en renvoie (`NB_DERNIERS` = 10 dans
// backend/routers/jobs.py, route /jobs/summary). Plus bas, l'UI cachait la moitié de ce qu'elle recevait.
const NB_RECENTS_AFFICHES = 10

// Dossier visé par une indexation / synchro : sans lui, 18 lignes « Indexation » identiques ne
// disent pas où en est Matothèque. `partage` lève l'ambiguïté des homonymes (deux « Non classé »).
function cible(j: JobInfo): { dossier: string; partage: string | null } | null {
  const p = j.parametres ?? {}
  // Tâche portant sur UN document : son nom, quand l'API l'a noté (`cible`).
  if (j.type !== 'indexation' && j.type !== 'sync_source') {
    return typeof p.cible === 'string' && p.cible ? { dossier: p.cible, partage: null } : null
  }
  const partage = typeof p.partage === 'string' && p.partage ? p.partage : null
  const chemin = typeof p.chemin === 'string' ? p.chemin.replace(/^\/+|\/+$/g, '') : ''
  if (chemin) return { dossier: chemin, partage }
  return partage ? { dossier: partage, partage: null } : null
}
const titre = (j: JobInfo) => { const c = cible(j); return c ? `${lab(j.type)} — ${c.dossier}` : lab(j.type) }
const cheminComplet = (j: JobInfo) => { const c = cible(j); return c ? [c.partage, c.dossier].filter(Boolean).join('/') : undefined }

// Temps restant d'une tâche EN COURS, extrapolé de son rythme depuis le démarrage. `null` tant
// qu'on ne peut rien affirmer (énumération à 0 %, démarrage trop récent) : mieux vaut ne rien
// afficher qu'un chiffre inventé. Une tâche en file n'a pas d'estimation — sa taille est inconnue.
function resteSecondes(j: JobInfo): number | null {
  if (j.statut !== 'running' || !j.started_at || j.progress <= 0 || j.progress >= 100) return null
  const ecoule = (Date.now() - new Date(j.started_at).getTime()) / 1000
  if (!(ecoule >= 20)) return null
  // Seulement à partir d'un VRAI compteur : `fait/total` (indexation) ou « 21/31 fichier(s) »
  // (synchro). Le pourcentage seul ne suffit pas — beaucoup de tâches posent un jalon fixe
  // (« 20 % : analyse IA… ») qui n'avance plus : l'extrapoler annonçait « ≈ 2 h 31 » pour une
  // tâche de 40 minutes, et un chiffre qui grossit à mesure que le temps passe (09/10/2026).
  let fait = Number(j.resultat?.fait), total = Number(j.resultat?.total)
  if (!(fait > 0 && total > 0)) {
    const compteur = j.progress_message?.match(/(\d+)\s*\/\s*(\d+)/)
    if (!compteur) return null
    fait = Number(compteur[1]); total = Number(compteur[2])
  }
  const part = total > 0 ? Math.min(fait / total, 1) : 0
  return part > 0 && part < 1 ? ecoule * (1 - part) / part : null
}

function duree(s: number): string {
  if (s < 60) return `${Math.max(1, Math.round(s))} s`
  const min = Math.floor(s / 60)
  if (min < 10) return `${min} min ${String(Math.round(s % 60)).padStart(2, '0')} s`
  if (min < 60) return `${min} min`
  return `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, '0')} min`
}

function Titre({ job }: { job: JobInfo }) {
  const c = cible(job)
  return (
    <span className="flex-1 truncate" title={cheminComplet(job)}>
      {lab(job.type)}
      {c && <> — {c.dossier}{c.partage && <span className="font-normal text-gray-400"> · {c.partage}</span>}</>}
    </span>
  )
}

export default function JobsIndicator() {
  const { integre } = useEntete()
  const { jobs, setJobs } = useJobsStore()
  const [open, setOpen] = useState(false)
  // Compteurs RÉELS (COUNT en base) : la liste ci-dessous est plafonnée à 20 → sur un gros lot
  // elle sur-comptait (« 22 » = fenêtre, pas la réalité). Le badge s'appuie sur ces vrais totaux.
  const [stats, setStats] = useState<{ running: number; pending: number; echecs: number }>({ running: 0, pending: 0, echecs: 0 })
  const toast = useToast()
  const prev = useRef<Map<string, string>>(new Map())
  const monte = useRef(true)
  // Remis à vrai à chaque montage : en développement, React monte / démonte / remonte, et sans
  // cela le widget se croyait démonté pour toujours (liste vide alors que l'API répondait).
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])

  // Extrait en useCallback pour pouvoir forcer un rafraîchissement à l'ouverture du menu
  // (pas seulement au prochain tick du polling) → état toujours frais quand on regarde.
  const poll = useCallback(async () => {
    try {
      // UN appel : compteurs réels + 5 derniers + jobs qui tournent (souvent plus anciens que les
      // derniers sur un gros lot → la mini-barre suit un job réel au lieu de rester à 0 %).
      const r = await jobsApi.summary()
      if (!monte.current) return
      setStats({ running: r.en_cours, pending: r.en_attente, echecs: r.echecs_recents })
      const byId = new Map<string, JobInfo>()
      for (const j of r.derniers) byId.set(j.id, { ...j, resultat: null })   // le résumé n'envoie pas `resultat` des derniers
      for (const j of r.actifs) byId.set(j.id, j)
      const liste = [...byId.values()]
      // Toast de complétion : un job actif au tick précédent qui ne l'est plus.
      for (const j of liste) {
        const avant = prev.current.get(j.id)
        if (avant && jobActif(avant) && !jobActif(j.statut)) {
          if (j.statut === 'completed') toast.success(`${titre(j)} : terminé`)
          else if (j.statut === 'failed') toast.error(`${titre(j)} : échec`)
        }
      }
      prev.current = new Map(liste.map(j => [j.id, j.statut]))
      setJobs(liste)
    } catch { /* silencieux */ }
  }, [setJobs, toast])

  // Se tait onglet caché ; ralentit (5 s) quand plus rien ne tourne ni n'attend ; relit aussitôt
  // quand l'UI crée une tâche (`signalerNouveauJob`).
  const signal = useJobsStore(s => s.signalNouveauJob)
  usePolling(poll, { intervalle: 2500, intervalleAuRepos: 5000, actif: stats.running + stats.pending > 0, reveil: signal })

  const actifs = jobs.filter(j => jobActif(j.statut))
  const recents = jobs.filter(j => !jobActif(j.statut)).slice(0, NB_RECENTS_AFFICHES)
  // Vrais totaux (COUNT base) pour le badge : « N en cours » (+ « M en file » si file d'attente).
  const totalActifs = stats.running + stats.pending
  // Tâche mise en avant dans le header : en priorité une qui tourne vraiment (sinon barre
  // figée à 0 % sur un gros lot où seuls les jobs anciens — hors fenêtre — sont en cours).
  const enTete = actifs.find(j => j.statut === 'running') ?? actifs[0]
  // Les tâches en cours avancent EN PARALLÈLE : le temps restant est celui de la plus longue.
  const restes = actifs.map(resteSecondes).filter((s): s is number => s !== null)
  const resteMax = restes.length ? Math.max(...restes) : null

  const annuler = async (id: string) => { try { await jobsApi.cancel(id) } catch { /* ignore */ } }

  return (
    <div className="relative">
      <button
        type="button"
        // À l'ouverture, on force un refresh immédiat (sans attendre le prochain tick de 2,5 s).
        onClick={() => { if (!open) poll(); setOpen(o => !o) }}
        className={clsx('flex items-center gap-1.5 px-2 py-1 rounded-md text-xs transition-colors',
          totalActifs ? 'text-blue-600 bg-blue-50' : 'text-gray-400 hover:text-gray-600 hover:bg-gray-100',
          boutonIntegre(integre))}
        title={totalActifs ? `${stats.running} en cours · ${stats.pending} en file d'attente` : 'Aucune tâche active'}
      >
        {totalActifs ? <Loader2 size={14} className="animate-spin" /> : <ListChecks size={14} />}
        {/* Libellé masqué sur téléphone : l'icône (et sa rotation quand ça tourne) suffit. */}
        <span className="hidden sm:inline">
          Tâches{stats.running ? ` · ${stats.running.toLocaleString('fr-FR')} en cours` : ''}
          {stats.pending ? <span className="text-blue-400 md:text-white"> · {stats.pending.toLocaleString('fr-FR')} en file</span> : ''}
        </span>
        {/* Mini-barre de progression : visible sans ouvrir le menu. Sur téléphone, l'icône qui tourne suffit. */}
        {enTete && (
          <span className="hidden sm:flex items-center gap-1" title={`${titre(enTete)} — ${enTete.progress}%`}>
            <span className="w-12 h-1 bg-blue-100 md:bg-white/30 rounded-full overflow-hidden">
              <span className="block h-full bg-blue-500 transition-all" style={{ width: `${enTete.progress}%` }} />
            </span>
            <span className="tabular-nums text-[10px] text-blue-600 md:text-white">{enTete.progress}%</span>
          </span>
        )}
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
          <div className="absolute right-0 top-full mt-1 w-80 bg-white border border-gray-200 rounded-lg shadow-lg z-50 max-h-96 overflow-y-auto">
            <div className="px-3 py-2 border-b border-gray-100 flex items-baseline justify-between gap-2">
              <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Tâches</span>
              {resteMax !== null && (
                <span className="text-[10px] text-gray-400 tabular-nums"
                  title={"Temps restant estimé pour les tâches en cours, d'après leur rythme depuis le démarrage."
                    + (stats.pending ? ` Les ${stats.pending} tâches en file ne sont pas comptées : leur taille n'est connue qu'une fois démarrées.` : '')}>
                  ≈ {duree(resteMax)} restant{stats.pending ? ' · hors file' : ''}
                </span>
              )}
            </div>

            {stats.echecs > 0 && (
              <Link to="/logs" onClick={() => setOpen(false)}
                className="block px-3 py-1.5 text-xs text-red-600 bg-red-50 hover:bg-red-100 border-b border-red-100">
                {stats.echecs.toLocaleString('fr-FR')} tâche{stats.echecs > 1 ? 's' : ''} toujours en échec (24 h) — voir les journaux
              </Link>
            )}

            {actifs.length === 0 && recents.length === 0 && (
              <p className="px-3 py-5 text-xs text-gray-400 text-center">Aucune tâche récente</p>
            )}

            {actifs.map(j => (
              <div key={j.id} className="px-3 py-2 border-b border-gray-50">
                <div className="flex items-center gap-2 text-xs">
                  <Loader2 size={12} className="animate-spin text-blue-500 shrink-0" />
                  <span className="font-medium text-gray-700 flex-1 min-w-0 flex"><Titre job={j} /></span>
                  {resteSecondes(j) !== null && (
                    <span className="text-[10px] text-gray-400 tabular-nums shrink-0" title="Temps restant estimé">
                      ≈ {duree(resteSecondes(j) as number)}
                    </span>
                  )}
                  <span className="text-gray-400 shrink-0">{j.progress}%</span>
                  <button type="button" onClick={() => annuler(j.id)} title="Annuler"
                    className="text-gray-300 hover:text-red-500"><X size={12} /></button>
                </div>
                <div className="h-1 bg-gray-100 rounded-full overflow-hidden mt-1">
                  <div className="h-full bg-blue-500 transition-all" style={{ width: `${j.progress}%` }} />
                </div>
                {j.progress_message && <p className="text-[10px] text-gray-400 mt-0.5 truncate">{j.progress_message}</p>}
              </div>
            ))}

            {recents.map(j => (
              <div key={j.id} className="px-3 py-1.5 flex items-center gap-2 text-xs text-gray-400">
                {j.statut === 'completed'
                  ? <CheckCircle2 size={12} className="text-green-400 shrink-0" />
                  : j.statut === 'failed'
                  ? <AlertCircle size={12} className="text-red-400 shrink-0" />
                  : <Ban size={12} className="shrink-0" />}
                <Titre job={j} />
                <span>{j.statut === 'completed' ? 'OK' : j.statut === 'failed' ? 'échec' : 'annulé'}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
