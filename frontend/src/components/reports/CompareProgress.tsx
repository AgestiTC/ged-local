/**
 * CompareProgress — Progression PUIS résultat du tableau comparatif.
 * ==================================================================
 * Se connecte au flux SSE et affiche l'avancement par groupe. À la fin, le tableau est
 * affiché à l'écran et le **format de sortie se choisit ici** (Excel · PDF · Word ·
 * Markdown) : les valeurs sont déjà extraites, changer de format ne relance pas l'IA.
 * Plus de téléchargement automatique — c'est l'utilisateur qui décide quoi emporter.
 */
import { useEffect, useRef, useState } from 'react'
import { CheckCircle, Circle, Loader, XCircle, Download, Copy, FileSpreadsheet, FileText, FileType2, Hash, Wrench } from 'lucide-react'
import { clsx } from 'clsx'
import { compareApi, suivreJob, type CompareFormat, type CompareResultat } from '../../api'
import type { CompareEvent } from '../../types'
import { copierTexte } from '../../utils/clipboard'
import { detailServeur } from '../../utils/iaDestination'
import { useToast } from '../common/Toast'
import FileIA from '../common/FileIA'
import { dureeLisible, estimerRestantMs } from '../../utils/estimationComparatif'

interface GroupeEtat {
  nom: string
  statut: 'pending' | 'running' | 'done' | 'error'
  /** Pourquoi l'IA a échoué sur ce groupe — affiché sous son nom, au lieu d'un simple « erreur ». */
  cause?: string
  /** Étape en cours (« Candidat A — 2.1-Délais », « … (nouvel essai) »). */
  etape?: string
  /** Grille : critères évalués / nombre de critères — la barre avance par critère. */
  pas?: number
  pasTotal?: number
  /** Grille : critères déjà évalués pour ce candidat, avec leur note. */
  faits?: CritereFait[]
}

interface CritereFait { critere: string; note: number | null; sur: number | null; ok: boolean }

/** Applique un événement « running » à l'état du candidat (étape, avancement, critère coché). */
export function appliquerRunning(g: GroupeEtat, ev: CompareEvent): GroupeEtat {
  const suivant: GroupeEtat = { ...g, statut: 'running' }
  if (ev.message) suivant.etape = ev.message
  if (typeof ev.pas === 'number') suivant.pas = ev.pas
  if (typeof ev.pas_total === 'number') suivant.pasTotal = ev.pas_total
  if (ev.critere_fait) {
    const fait: CritereFait = { critere: ev.critere_fait, note: ev.note ?? null, sur: ev.note_max ?? null, ok: !!ev.ok }
    // Un critère repêché au nouvel essai REMPLACE son échec : pas de doublon.
    const autres = (g.faits ?? []).filter(f => f.critere !== fait.critere)
    suivant.faits = [...autres, fait]
  }
  return suivant
}

/** Avancement global, en unités : critères quand la grille les annonce, sinon candidats. */
export function avancement(etats: GroupeEtat[]): { faits: number; total: number } {
  const pasTotal = etats.find(g => g.pasTotal)?.pasTotal
  if (!pasTotal) {
    return { faits: etats.filter(g => g.statut === 'done' || g.statut === 'error').length, total: etats.length }
  }
  const faits = etats.reduce((n, g) =>
    n + (g.statut === 'done' || g.statut === 'error' ? pasTotal
      : g.statut === 'running' ? Math.min(g.pas ?? 0, pasTotal) : 0), 0)
  return { faits, total: etats.length * pasTotal }
}

/** « Candidat A — 2.1-Délais » → « 2.1-Délais » : le nom est déjà affiché au-dessus. */
const sansNom = (etape: string, nom: string) =>
  etape.startsWith(`${nom} — `) ? etape.slice(nom.length + 3) : etape

interface Props {
  jobId: string
  groupeNoms: string[]
  onComplete: () => void
  onError: (msg: string) => void
}

const EXPORTS: { format: CompareFormat; label: string; Icon: typeof FileText }[] = [
  { format: 'xlsx', label: 'Excel', Icon: FileSpreadsheet },
  { format: 'pdf', label: 'PDF', Icon: FileText },
  { format: 'docx', label: 'Word', Icon: FileType2 },
  { format: 'md', label: 'Markdown', Icon: Hash },
]

export default function CompareProgress({ jobId, groupeNoms, onComplete, onError }: Props) {
  const [etats, setEtats] = useState<GroupeEtat[]>(
    groupeNoms.map(nom => ({ nom, statut: 'pending' }))
  )
  const [done, setDone] = useState(false)
  const [etape, setEtape] = useState<string | null>(null)
  const [criteres, setCriteres] = useState<string[]>([])
  const [resultat, setResultat] = useState<CompareResultat | null>(null)
  const esRef = useRef<EventSource | null>(null)
  const toast = useToast()
  // Chronométrage pour le temps estimé : lancement, 1er candidat démarré, dernier candidat fini.
  const debut = useRef(Date.now())
  const debutCandidats = useRef<number | null>(null)
  const derniereFin = useRef<number | null>(null)
  const [maintenant, setMaintenant] = useState(Date.now())

  useEffect(() => {
    const url = compareApi.getStreamUrl(jobId)
    const es = new EventSource(url)
    esRef.current = es

    es.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data) as CompareEvent

        if (event.statut === 'criteres' || event.statut === 'synthese') {
          if (event.colonnes) { setCriteres(event.colonnes); setEtape(null) }
          else if (event.message) setEtape(event.message)
        } else if (event.statut === 'running' && event.groupe) {
          debutCandidats.current ??= Date.now()
          if (event.critere_fait) derniereFin.current = Date.now()   // l'estimation suit les critères
          setEtats(prev => prev.map(g =>
            g.nom === event.groupe ? appliquerRunning(g, event) : g
          ))
        } else if (event.statut === 'done' && event.groupe) {
          derniereFin.current = Date.now()
          // Un groupe que l'IA n'a pas su extraire n'est pas « terminé » : il s'affiche en erreur.
          setEtats(prev => prev.map(g =>
            g.nom === event.groupe ? { ...g, statut: event.echec_ia ? 'error' : 'done', cause: event.cause } : g
          ))
        } else if (event.statut === 'complete') {
          es.close()
          setDone(true)
          setEtape(null)
          if (event.colonnes) setCriteres(event.colonnes)
          // Récupérer le tableau pour l'afficher — l'export vient ensuite, à la demande.
          compareApi.getResultat(jobId)
            .then(setResultat)
            .catch(() => toast.error('Tableau généré mais illisible — réessayez le téléchargement'))
          onComplete()
        } else if (event.statut === 'failed') {
          es.close()
          setEtats(prev => prev.map(g =>
            g.statut === 'running' ? { ...g, statut: 'error' } : g
          ))
          onError(event.erreur || 'Erreur lors de la comparaison')
        }
      } catch { /* ignorer */ }
    }

    es.onerror = () => {
      es.close()
      onError('Connexion SSE interrompue')
    }

    return () => es.close()
  }, [jobId])

  // Les pastilles suivent le RÉSULTAT en base, pas seulement le flux : après « Réparer », un
  // candidat réanalysé restait affiché en échec (constat du 02/11/2026).
  useEffect(() => {
    if (!resultat) return
    setEtats(prev => prev.map(g => {
      const r = resultat.groupes.find(x => x.nom === g.nom)
      return r ? { ...g, statut: r.echec_ia ? 'error' : 'done', cause: r.echec_ia ? r.cause_echec : undefined } : g
    }))
  }, [resultat])

  // Réparation SANS tout relancer : notes perdues, critères en échec, fiches manquantes (11/10/2026).
  const [reparation, setReparation] = useState(false)
  // Ce qu'il reste à réparer, compté pour le bandeau (12/10/2026 : bouton jugé trop discret).
  const manques = (resultat?.groupes ?? []).reduce((acc, g) => {
    const evs = Object.values(g.evaluations ?? {})
    acc.echecs += evs.filter(ev => ev.avis.startsWith('⚠')).length
    acc.notes += evs.filter(ev => ev.note === null && !ev.avis.startsWith('⚠')).length
    acc.fiches += ('fiche' in g && !g.fiche) ? 1 : 0
    acc.candidats += g.echec_ia && !evs.length ? 1 : 0
    return acc
  }, { notes: 0, echecs: 0, fiches: 0, candidats: 0 })
  // Page 1 des exports (02/11/2026) : sans recommandation, « Réparer » la rédige.
  const exploitables = (resultat?.groupes ?? []).filter(g => !g.echec_ia).length
  const sansRecommandation = !!resultat && !resultat.recommandation && exploitables >= 2
  const reco = resultat?.recommandation ?? null
  const aReparer = manques.notes + manques.echecs + manques.fiches + manques.candidats > 0 || sansRecommandation

  const reparer = async () => {
    setReparation(true)
    try {
      const { job_id } = await compareApi.reparer(jobId)
      const job = await suivreJob(job_id)
      if (job.statut !== 'completed') { toast.error(`Réparation impossible : ${job.erreur ?? 'Ollama ?'}`); return }
      const b = (job.resultat ?? {}) as Record<string, number | undefined>
      const nouveau = await compareApi.getResultat(jobId)
      setResultat(nouveau)
      // Seuls les postes réparés sont cités ; « rien » se dit (le 02/11, un bilan à zéro passait pour un succès).
      const postes: [number | undefined, string][] = [
        [b.candidats_reanalyses, 'candidat(s) réanalysé(s)'],
        [b.criteres_reevalues, 'critère(s) réévalué(s)'],
        [b.notes_recuperees, 'note(s) récupérée(s)'],
        [b.fiches_redigees, 'fiche(s) rédigée(s)'],
        [b.cellules_remises_en_texte, 'cellule(s) remise(s) en texte'],
        [b.recommandation_redigee, 'recommandation rédigée'],
      ]
      const faits = postes.filter(([n]) => (n ?? 0) > 0).map(([n, libelle]) => `${n} ${libelle}`)
      const restants = nouveau.groupes.filter(g => g.echec_ia).length
      if (!faits.length) toast.error("Rien n'a pu être réparé : l'IA a de nouveau échoué. Réessayez, ou relancez la comparaison.")
      else toast.success(`Réparé : ${faits.join(', ')}.`
        + (restants ? ` ${restants} candidat(s) encore en échec.` : ' Les exports sont à jour.'))
    } catch (e) {
      toast.error(detailServeur(e) ?? 'Réparation impossible (serveur ou Ollama ?)')
    } finally {
      setReparation(false)
    }
  }

  const copier = async () => {
    if (!resultat) return
    const ok = await copierTexte(resultat.markdown)
    if (ok) toast.success('Tableau copié (Markdown)')
    else toast.error('Copie impossible')
  }

  const nbDone = etats.filter(g => g.statut === 'done').length
  const total = etats.length
  // Avancement = candidats TRAITÉS (réussis ou en échec) : « Terminé ! » ne s'affiche plus à 50 %.
  // Avec une grille, il avance PAR CRITÈRE (25/11/2026) : il restait à 0 % tout le 1er candidat.
  const unites = avancement(etats)
  const pct = done ? 100 : unites.total > 0 ? Math.round((unites.faits / unites.total) * 100) : 0

  // Horloge à la seconde tant que ça tourne (temps écoulé) — arrêtée à la fin.
  useEffect(() => {
    if (done) return
    const t = setInterval(() => setMaintenant(Date.now()), 1000)
    return () => clearInterval(t)
  }, [done])
  // Estimé à la dernière fin de candidat, puis décompté : sinon « reste ~13 s » restait figé.
  const estime = estimerRestantMs(debutCandidats.current, derniereFin.current, unites.faits, unites.total)
  const restant = estime !== null ? estime - (maintenant - (derniereFin.current ?? maintenant)) : null
  const finVers = estime !== null
    ? new Date((derniereFin.current ?? maintenant) + estime).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }) : null

  return (
    <div className="space-y-4">
      {/* Barre de progression globale */}
      <div>
        <div className="flex justify-between items-center mb-1.5">
          <span className="text-xs font-medium text-gray-600">
            {done ? 'Terminé !' : etape ?? `Analyse en cours… ${nbDone}/${total}`}
          </span>
          <span className="text-xs text-gray-400">{pct}%</span>
        </div>
        <div className="w-full bg-gray-100 rounded-full h-2">
          <div
            className={clsx(
              'h-2 rounded-full transition-all duration-500',
              done ? 'bg-green-500' : 'bg-blue-500'
            )}
            style={{ width: `${pct}%` }}
          />
        </div>
        {!done && (
          <p className="mt-1 text-xs text-gray-400" aria-live="polite">
            Écoulé {dureeLisible(maintenant - debut.current)}
            {restant !== null
              ? restant > 0
                ? <> · reste ~{dureeLisible(restant)} (fin vers {finVers}, avant la synthèse)</>
                : ' · presque fini (plus long que prévu)'
              : debutCandidats.current !== null
                ? (etats.some(g => g.pasTotal) ? ' · estimation après le 1er critère' : ' · estimation après le 1er candidat')
                : ''}
          </p>
        )}
      </div>

      {/* En attente : la vraie raison, la file, le repère temporel et Continuer / Laisser / Annuler. */}
      {!done && etats.every(g => g.statut === 'pending') && <FileIA jobId={jobId} />}

      {/* Critères retenus (utile quand c'est l'IA qui les a déduits) */}
      {criteres.length > 0 && !resultat && (
        <div className="flex flex-wrap gap-1">
          {criteres.map(c => (
            <span key={c} className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-600 text-xs">{c}</span>
          ))}
        </div>
      )}

      {/* État par groupe */}
      <div className="space-y-1.5">
        {etats.map(groupe => (
          <div key={groupe.nom} className="text-xs">
          <div className="flex items-center gap-2.5">
            {groupe.statut === 'done' && <CheckCircle size={14} className="text-green-500 shrink-0" />}
            {groupe.statut === 'running' && <Loader size={14} className="text-blue-500 animate-spin shrink-0" />}
            {groupe.statut === 'pending' && <Circle size={14} className="text-gray-300 shrink-0" />}
            {groupe.statut === 'error' && <XCircle size={14} className="text-red-400 shrink-0" />}
            <span className={clsx(
              'truncate',
              groupe.statut === 'done' && 'text-gray-700 font-medium',
              groupe.statut === 'running' && 'text-blue-600 font-medium',
              groupe.statut === 'pending' && 'text-gray-400',
              groupe.statut === 'error' && 'text-red-400',
            )}>
              {groupe.nom}
            </span>
            {groupe.statut === 'running' && (
              <span className="text-blue-400 ml-auto shrink-0">analyse…</span>
            )}
            {groupe.statut === 'done' && (
              <span className="text-green-500 ml-auto shrink-0">✓</span>
            )}
          </div>
          {groupe.statut === 'running' && (groupe.etape || (groupe.faits?.length ?? 0) > 0) && (
            <div className="ml-6 mt-0.5 space-y-1">
              {groupe.etape && (
                <p className="text-[11px] text-blue-500 truncate" aria-live="polite">
                  {sansNom(groupe.etape, groupe.nom)}
                  {groupe.pasTotal ? ` · critère ${Math.min((groupe.pas ?? 0) + 1, groupe.pasTotal)}/${groupe.pasTotal}` : ''}
                </p>
              )}
              {(groupe.faits?.length ?? 0) > 0 && (
                <ul className="flex flex-wrap gap-1" aria-label={`Critères évalués pour ${groupe.nom}`}>
                  {groupe.faits!.map(f => (
                    <li key={f.critere} title={f.critere}
                      className={clsx('px-1.5 py-0.5 rounded text-[11px] max-w-[14rem] truncate',
                        f.ok ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-600')}>
                      {f.ok ? '✓' : '⚠'} {f.critere}
                      {f.ok && f.note !== null ? ` · ${f.note}${f.sur ? `/${f.sur}` : ''}` : ''}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {groupe.statut === 'error' && groupe.cause && (
            <p className="ml-6 mt-0.5 text-[11px] text-red-500 leading-snug">{groupe.cause}</p>
          )}
          </div>
        ))}
      </div>

      {/* ── Résultat : le tableau, puis le choix du format ── */}
      {done && (
        <div className="space-y-3 border-t border-gray-100 pt-3">
          {/* Bandeau orange EN TÊTE du résultat : ce qui manque, et le bouton pour le réparer. */}
          {aReparer && (
            <div className="rounded-lg border-2 border-orange-400 bg-orange-50 p-3 space-y-2">
              <p className="text-xs font-semibold text-orange-900">⚠️ Résultat incomplet — à réparer</p>
              <p className="text-xs text-orange-900/90">
                {[manques.notes && `${manques.notes} note(s) vide(s)`,
                  manques.echecs && `${manques.echecs} critère(s) en échec`,
                  manques.fiches && `${manques.fiches} fiche(s) non produite(s)`,
                  manques.candidats && `${manques.candidats} candidat(s) en échec`,
                  sansRecommandation && 'candidat recommandé non rédigé']
                  .filter(Boolean).join(' · ')}
              </p>
              <button type="button" onClick={reparer} disabled={reparation}
                title="Récupère les notes, réévalue les critères en échec et rédige les fiches manquantes, sans tout relancer"
                className="flex items-center justify-center gap-2 w-full py-2.5 rounded-lg bg-orange-500 hover:bg-orange-600 text-white text-sm font-semibold shadow-sm disabled:opacity-60 transition-colors">
                {reparation ? <Loader size={15} className="animate-spin" /> : <Wrench size={15} />}
                {reparation ? 'Réparation en cours… (quelques minutes)' : '🛠 Réparer sans tout relancer'}
              </button>
            </div>
          )}
          {reco && (
            // Même contenu que la page 1 des exports (PDF, Word, Excel).
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3 space-y-1.5">
              <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">Candidat recommandé par l'IA</p>
              <p className="text-sm font-bold text-emerald-900">{reco.candidat}</p>
              <p className="text-xs text-gray-700">{reco.pourquoi}</p>
              {reco.vigilance.length > 0 && (
                <ul className="text-xs text-amber-800 list-disc pl-4">
                  {reco.vigilance.map(v => <li key={v}>{v}</li>)}
                </ul>
              )}
              {reco.alternative && (
                <p className="text-xs text-gray-600"><strong>Alternative :</strong> {reco.alternative}</p>
              )}
              <p className="text-[11px] italic text-gray-500">Proposition de l'IA locale — à valider par la commission.</p>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-gray-500 mr-1">Télécharger en</span>
            {EXPORTS.map(({ format, label, Icon }) => (
              <a
                key={format}
                href={compareApi.getDownloadUrl(jobId, format)}
                download={`comparatif.${format}`}
                className="flex items-center gap-1 px-2 py-1 rounded-md border border-gray-200 text-xs text-gray-600 hover:border-blue-300 hover:text-blue-700 transition-colors"
              >
                <Icon size={12} /> {label}
              </a>
            ))}
            <button
              type="button"
              onClick={copier}
              disabled={!resultat}
              className="flex items-center gap-1 px-2 py-1 rounded-md border border-gray-200 text-xs text-gray-600 hover:border-blue-300 hover:text-blue-700 disabled:opacity-50 transition-colors"
            >
              <Copy size={12} /> Copier
            </button>
          </div>

          {!resultat ? (
            <div className="flex items-center gap-2 text-xs text-gray-400">
              <Loader size={13} className="animate-spin" /> Chargement du tableau…
            </div>
          ) : (
            <>
              {/* Tableau transposé : 1 ligne = 1 critère, 1 colonne = 1 entité comparée */}
              <div className="overflow-x-auto border border-gray-200 rounded-lg">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-gray-50">
                      <th className="text-left font-semibold text-gray-600 px-2.5 py-2 border-b border-gray-200">
                        Critère
                      </th>
                      {resultat.groupes.map(g => (
                        <th key={g.nom} className="text-left font-semibold text-gray-700 px-2.5 py-2 border-b border-l border-gray-200 min-w-[9rem]">
                          {g.nom}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {resultat.colonnes.map((col, i) => (
                      <tr key={col} className={i % 2 ? 'bg-gray-50/60' : undefined}>
                        <td className="align-top font-medium text-gray-600 px-2.5 py-1.5 border-b border-gray-100">
                          {col}
                        </td>
                        {resultat.groupes.map(g => (
                          <td key={g.nom} className="align-top text-gray-700 px-2.5 py-1.5 border-b border-l border-gray-100">
                            {g.valeurs?.[col] || '—'}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Offre lue en partie : à savoir avant de se fier à un « N/A » */}
              {resultat.groupes.some(g => (g.lu_pct ?? 100) < 100) && (
                <p className="text-xs text-amber-700">
                  Offres lues en partie (contexte de l'IA) :{' '}
                  {resultat.groupes.filter(g => (g.lu_pct ?? 100) < 100).map(g => `${g.nom} ${g.lu_pct} %`).join(' · ')}
                  {' '}— mettez les pièces utiles (mémoire technique, BPU) dans le groupe plutôt que tout le dossier.
                </p>
              )}

              {/* Classement : total pondéré et rang, calculés par Matothèque (pas par l'IA). */}
              {resultat.classement && (
                <div className="rounded-lg border border-amber-200 bg-amber-50/40 p-3 space-y-2">
                  <h3 className="text-xs font-semibold text-gray-800">🏆 Classement provisoire</h3>
                  <ol className="space-y-1.5">
                    {resultat.classement.lignes.map(l => (
                      <li key={l.nom} className="text-xs">
                        <div className="flex items-center gap-2">
                          <span className="w-7 shrink-0 font-semibold text-gray-700">
                            {({ 1: '🥇', 2: '🥈', 3: '🥉' } as Record<number, string>)[l.rang] ?? `${l.rang}.`}
                          </span>
                          <span className="flex-1 min-w-0 truncate text-gray-800">{l.nom}</span>
                          {l.incomplet && (
                            <span className="text-orange-700 shrink-0" title="Total partiel : note(s) manquante(s) ou critère en échec">
                              ⚠️ {l.notes_manquantes || ''}
                            </span>
                          )}
                          <span className="shrink-0 font-medium text-gray-700">{l.total} / {l.max}</span>
                          <span className="w-12 shrink-0 text-right text-gray-500">{l.pct} %</span>
                        </div>
                        <div className="ml-9 mt-0.5 h-1.5 rounded-full bg-gray-200 overflow-hidden">
                          <div className="h-full rounded-full bg-amber-500" style={{ width: `${Math.min(100, l.pct)}%` }} />
                        </div>
                      </li>
                    ))}
                  </ol>
                  <p className="text-[11px] text-gray-400">
                    Calculé à partir des notes proposées par l'IA — à valider par la commission. Dans l'Excel de la grille,
                    la feuille « Classement » se recalcule si une note est corrigée.
                  </p>
                </div>
              )}

              {/* Fiches points forts / faibles par candidat */}
              {resultat.groupes.some(g => 'fiche' in g) && (
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold text-gray-700">Fiches candidats</h3>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {resultat.groupes.map(g => (
                      <div key={g.nom} className="rounded-lg border border-gray-200 p-3 text-xs space-y-1.5">
                        <p className="font-semibold text-gray-800">{g.nom}</p>
                        {!g.fiche ? (
                          <p className="text-gray-400 italic">Fiche non produite par l'IA.</p>
                        ) : (
                          <>
                            {g.fiche.resume && <p className="text-gray-600 leading-relaxed">{g.fiche.resume}</p>}
                            {([
                              ['Points forts', g.fiche.points_forts, 'text-green-700'],
                              ['Points faibles', g.fiche.points_faibles, 'text-red-700'],
                              ['Vigilance', g.fiche.vigilance, 'text-amber-700'],
                            ] as const).filter(([, puces]) => puces.length > 0).map(([titre, puces, couleur]) => (
                              <div key={titre}>
                                <p className={clsx('font-medium', couleur)}>{titre}</p>
                                <ul className="list-disc pl-4 text-gray-700 space-y-0.5">
                                  {puces.map((p, i) => <li key={i}>{p}</li>)}
                                </ul>
                              </div>
                            ))}
                          </>
                        )}
                      </div>
                    ))}
                  </div>
                  <p className="text-[11px] text-gray-400">Proposition IA — à valider par la commission.</p>
                </div>
              )}

              {resultat.synthese && (
                <div className="rounded-lg bg-blue-50 border border-blue-100 p-3">
                  <h3 className="text-xs font-semibold text-blue-900 mb-1.5">Synthèse des écarts</h3>
                  <div className="text-xs text-blue-900/90 leading-relaxed whitespace-pre-wrap">
                    {resultat.synthese}
                  </div>
                </div>
              )}
            </>
          )}

          {/* Repli si le navigateur bloque les liens de téléchargement */}
          <a
            href={compareApi.getDownloadUrl(jobId, 'xlsx')}
            download="comparatif.xlsx"
            className="flex items-center justify-center gap-2 w-full py-2 bg-green-600 hover:bg-green-700 text-white text-xs font-medium rounded-lg transition-colors"
          >
            <Download size={13} />
            Télécharger le tableau Excel
          </a>
        </div>
      )}
    </div>
  )
}
