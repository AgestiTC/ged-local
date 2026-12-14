/**
 * Paramètres › Maintenance
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, Bot, ChevronDown, ChevronRight, Download, FolderOpen, Lock, Pause, Play, RefreshCw, Save, Search, Trash2, X, XCircle } from 'lucide-react'
import { clsx } from 'clsx'
import { systemApi, statsApi, documentsApi, sourcesApi, type Source } from '../../api'
import SmbFolderPicker from '../ged/SmbFolderPicker'
import AcronymesEditor from './AcronymesEditor'
import { useToast } from '../common/Toast'
import { PlageLotsIA } from './PlageLotsIA'
import { RattrapageNuit } from './RattrapageNuit'
import { DocumentsEnErreur } from './DocumentsEnErreur'
import { CategoriesListeFermee } from './CategoriesListeFermee'
import { ProtectionSauvegardes, SupprimerSauvegarde, useProtectionSauvegardes } from './ProtectionSauvegardes'
import LoadingSpinner from '../common/LoadingSpinner'
import CollapsibleSection from '../common/CollapsibleSection'
import { useJobsStore, jobActif } from '../../stores/jobsStore'
import { usePolling } from '../../hooks/usePolling'
import { confirmerTexte } from '../common/Confirmation'
import { SANS_SOURCE } from '../../utils/commandeIndisponible'
import { extractApiError } from './parametresUtils'
import { formatOctets } from '../../utils/format'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function MaintenanceSection({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { setStats, counts, setCounts, acronymes, setAcronymes, backupAuto, setBackupAuto, backupRet, setBackupRet, concGpu, setConcGpu, concIo, setConcIo, plageLots, setPlageLots, prewarm, setPrewarm, backups, setBackups } = ctx
  const { secProps } = nav
  const toast = useToast()
  const [purgingDoublons, setPurgingDoublons] = useState(false)
  const [testingDoublons, setTestingDoublons] = useState(false)
  const [dryRunDoublons, setDryRunDoublons] = useState<Awaited<ReturnType<typeof documentsApi.purgeDoublons>> | null>(null)
  const [reenrichingLot, setReenrichingLot] = useState(false)
  const [embeddingLot, setEmbeddingLot] = useState(false)
  const [analysingLot, setAnalysingLot] = useState(false)
  const [normalisant, setNormalisant] = useState(false)
  const [showAcronymes, setShowAcronymes] = useState(false)
  const [backuping, setBackuping] = useState(false)
  const protection = useProtectionSauvegardes()
  const [showBackups, setShowBackups] = useState(false)

  const rafraichirCompteurs = useCallback(() => documentsApi.maintenanceCounts().then(setCounts).catch(() => {}), [])
  const actifsMaintenance = (counts?.jobs_enrich ?? 0) + (counts?.jobs_analyze ?? 0)
  usePolling(rafraichirCompteurs, { intervalle: 60_000, desactive: actifsMaintenance === 0, immediat: false })
  const nbJobsIaActifs = useJobsStore(st => st.jobs.filter(j => jobActif(j.statut) && (j.type === 'enrich' || j.type === 'analyze')).length)
  const nbJobsIaAvant = useRef(nbJobsIaActifs)
  useEffect(() => {
    if (nbJobsIaAvant.current > 0 && nbJobsIaActifs === 0) void rafraichirCompteurs()
    nbJobsIaAvant.current = nbJobsIaActifs
  }, [nbJobsIaActifs, rafraichirCompteurs])
  const testerDoublons = async () => {
    setTestingDoublons(true)
    try {
      const res = await documentsApi.purgeDoublons(true)
      setDryRunDoublons(res)
      toast.info(res.message)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setTestingDoublons(false)
    }
  }

  const purgerDoublons = async () => {
    setPurgingDoublons(true)
    try {
      const res = await documentsApi.purgeDoublons()
      toast.success(res.message)
      setDryRunDoublons(null)
      statsApi.getDocumentStats().then(setStats).catch(() => {})
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setPurgingDoublons(false)
    }
  }

  const rafraichirMaintenance = () => {
    statsApi.getDocumentStats().then(setStats).catch(() => {})
    documentsApi.maintenanceCounts().then(setCounts).catch(() => {})
    systemApi.iaStatus().then(s => { setIaPause(s.pause); setIaEnCours(s.en_cours) }).catch(() => {})
  }

  // Pause / reprise de l'IA (libère Ollama pour un autre usage).
  const [iaPause, setIaPause] = useState(false)
  const [iaEnCours, setIaEnCours] = useState(0)
  const [iaBusy, setIaBusy] = useState(false)

  const basculerIA = async (pause: boolean, annuler = false) => {
    setIaBusy(true)
    try {
      const r = await systemApi.iaPause(pause, annuler)
      setIaPause(r.pause)
      toast.success(pause
        ? `IA en pause — Ollama se libère${r.annulees ? ` (${r.annulees} tâche(s) en cours annulée(s))` : ''}. Le worker applique sous ~10 s.`
        : 'IA reprise — le traitement redémarre.')
      setTimeout(rafraichirMaintenance, 1500)
    } catch (e) { toast.error(extractApiError(e)) } finally { setIaBusy(false) }
  }

  // Normalise casse/accents des tags & catégories (fusionne les variantes ; sigles → MAJ).
  const normaliser = async () => {
    setNormalisant(true)
    try {
      const { resume } = await systemApi.normaliserMetadata()
      const n = Object.entries(resume).map(([k, v]) => `${k}: ${v}`).join(' · ')
      toast.success(`Normalisation faite${n ? ` — ${n}` : ''}`)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setNormalisant(false)
    }
  }

  // Sauvegarde de la base (pg_dump) → fichier dans storage/backups/.
  const sauvegarder = async () => {
    setBackuping(true)
    try {
      const r = await systemApi.backupDb()
      toast.success(`Sauvegarde ${r.chiffree ? 'chiffrée ' : ''}créée (${formatOctets(r.taille_octets)})`)
      systemApi.listBackups().then(setBackups).catch(() => {})
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setBackuping(false)
    }
  }

  // Relance l'IA (durable) sur les documents extraits AVEC texte mais non enrichis.
  const reenrichLot = async (inclureEchecs = false) => {
    setReenrichingLot(true)
    try {
      const res = await documentsApi.reenrichBatch(inclureEchecs)
      toast.success(res.message)
      rafraichirMaintenance()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setReenrichingLot(false)
    }
  }

  // Remet en file l'indexation sémantique (durable) des documents qui ont du texte mais aucun vecteur.
  const embedLot = async () => {
    setEmbeddingLot(true)
    try {
      const res = await documentsApi.embedBatch()
      toast.success(res.message)
      rafraichirMaintenance()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEmbeddingLot(false)
    }
  }

  // Ré-analyse le CONTENU (durable) des documents SANS texte (Tika/fetch SMB, zéro doublon).
  const analyserLot = async () => {
    setAnalysingLot(true)
    try {
      const res = await documentsApi.analyzeBatch('all')
      toast.success(res.message)
      rafraichirMaintenance()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setAnalysingLot(false)
    }
  }

  // Décrit les IMAGES cataloguées via l'IA vision (qwen2.5vl) → texte + embeddings → cherchables.
  // Ciblé (images seulement) pour NE PAS rapatrier vidéos/audio (risque disque).
  const [analysingImages, setAnalysingImages] = useState(false)
  const LOT_IMAGES = 5000   // taille d'un lot d'images par clic (le worker les traite progressivement)
  // Ciblage par DOSSIER : décrire seulement les images d'un dossier (au lieu de tout le NAS).
  const [imgSources, setImgSources] = useState<Source[]>([])
  const [imgSourceId, setImgSourceId] = useState('')
  const [imgPrefixe, setImgPrefixe] = useState('')
  const [imgPrefixeLabel, setImgPrefixeLabel] = useState('')
  const [imgPicker, setImgPicker] = useState(false)
  const [imgDossierNb, setImgDossierNb] = useState<number | null>(null)
  useEffect(() => { sourcesApi.list().then(setImgSources).catch(() => {}) }, [])
  // Recompte les images du dossier ciblé quand il change.
  useEffect(() => {
    if (!imgPrefixe) { setImgDossierNb(null); return }
    documentsApi.imagesCount(imgPrefixe).then(r => setImgDossierNb(r.images)).catch(() => setImgDossierNb(null))
  }, [imgPrefixe])

  // `cible` = 'dossier' (uniquement le dossier ciblé) | 'tout' (tout le NAS — déconseillé).
  const decrireImages = async (cible: 'dossier' | 'tout') => {
    const prefixe = cible === 'dossier' ? imgPrefixe : ''
    const restant = cible === 'dossier' ? (imgDossierNb ?? 0) : (counts?.images ?? 0)
    const lot = Math.min(restant, LOT_IMAGES)
    if (restant === 0) { toast.info('Aucune image à décrire dans ce périmètre'); return }
    const ou = cible === 'dossier' ? `du dossier « ${imgPrefixeLabel} »` : 'de TOUT le NAS (tous dossiers)'
    if (!await confirmerTexte(`Décrire un lot de ${lot} image(s) ${ou} (sur ${restant} restantes) ?\nTraitement long et gourmand en GPU. Reclique pour enchaîner les lots suivants.`)) return
    setAnalysingImages(true)
    try {
      const res = await documentsApi.analyzeBatch('images', LOT_IMAGES, prefixe || undefined)
      toast.success(res.message)
      rafraichirMaintenance()
      if (imgPrefixe) documentsApi.imagesCount(imgPrefixe).then(r => setImgDossierNb(r.images)).catch(() => {})
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setAnalysingImages(false)
    }
  }

  // Ligne « Total · Traité · Restant · en file » sous une action de maintenance.
  const ligneAvancement = (total: number, restant: number, enFile: number) => {
    const traite = Math.max(0, total - restant)
    const pct = total > 0 ? Math.round((traite / total) * 100) : 0
    return (
      <p className="text-xs mt-1 flex items-center gap-2 flex-wrap">
        <span className="text-gray-500">Total <strong>{total.toLocaleString('fr-FR')}</strong></span>
        <span className="text-green-600">· Traité <strong>{traite.toLocaleString('fr-FR')}</strong> ({pct}%)</span>
        <span className="text-amber-600">· Restant <strong>{restant.toLocaleString('fr-FR')}</strong></span>
        {enFile > 0 && <span className="text-violet-600 flex items-center gap-1"><LoadingSpinner size={10} /> {enFile.toLocaleString('fr-FR')} en file/en cours</span>}
      </p>
    )
  }

  // Compteurs réels (via /documents/maintenance/counts).
  const enEchecRepete = counts?.reenrich_echecs ?? 0   // déjà en échec 3 fois → plus relancés d'office
  const nonAnalyses = Math.max(0, (counts?.reenrich ?? 0) - enEchecRepete)   // relançables par le bouton
  const sansTexte = counts?.sans_texte ?? 0   // extraits/erreur SANS texte → ré-analyse contenu
  const aAnalyser = sansTexte + (counts?.medias ?? 0)   // + médias catalogued (scope 'all')
  return (
    <CollapsibleSection {...secProps('set-maintenance')} id="set-maintenance" icon={<AlertTriangle size={16} className="text-amber-600" />} title="Maintenance">
     <div className="pt-1">

    {/* ── Maintenance ──────────────────────────────────── */}
    <section>
      <div className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">
        {/* Pause / reprise de l'IA — libère Ollama pour un autre usage (ex. FOULEE). */}
        <div className={clsx('flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4', iaPause && 'bg-amber-50/60')}>
          <div>
            <p className="text-sm font-medium text-gray-700 flex items-center gap-2">
              {iaPause ? <Pause size={15} className="text-amber-600" /> : <Bot size={15} className="text-emerald-600" />}
              Traitement IA (Ollama)
              <span className={clsx('text-[10px] px-1.5 py-0.5 rounded-full',
                iaPause ? 'bg-amber-100 text-amber-700' : 'bg-emerald-50 text-emerald-600')}>
                {iaPause ? 'En pause' : 'Actif'}
              </span>
            </p>
            <p className="text-xs text-gray-400 mt-0.5">
              Met en pause les <strong>tâches de fond</strong> de l'IA (enrichissement, analyse, vision…) pour
              <strong> libérer Ollama</strong> pour un autre usage. Les demandes de <strong>« Créer »</strong> (rapport,
              comparatif, présentation…) passent quand même ; la synchro et la réorganisation (sans IA) continuent.
              {iaEnCours > 0 && !iaPause && <> Actuellement <strong>{iaEnCours}</strong> tâche(s) IA en cours.</>}
              <> Le worker applique le changement sous ~10 s.</>
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {iaPause ? (
              <button type="button" onClick={() => basculerIA(false)} disabled={iaBusy}
                className="flex items-center gap-1.5 px-3 py-2 text-sm border border-emerald-200 text-emerald-700 rounded-lg hover:bg-emerald-50 disabled:opacity-40 transition-colors">
                {iaBusy ? <LoadingSpinner size={14} /> : <Play size={14} />} Reprendre l'IA
              </button>
            ) : (
              <>
                <button type="button" onClick={() => basculerIA(true, false)} disabled={iaBusy}
                  title="Ne prend plus de nouvelles tâches IA ; celles en cours se terminent"
                  className="flex items-center gap-1.5 px-3 py-2 text-sm border border-amber-200 text-amber-700 rounded-lg hover:bg-amber-50 disabled:opacity-40 transition-colors">
                  {iaBusy ? <LoadingSpinner size={14} /> : <Pause size={14} />} Mettre en pause
                </button>
                <button type="button" onClick={() => basculerIA(true, true)} disabled={iaBusy}
                  title="Pause + annule les tâches IA en cours (libération immédiate d'Ollama)"
                  className="flex items-center gap-1.5 px-3 py-2 text-sm border border-red-200 text-red-600 rounded-lg hover:bg-red-50 disabled:opacity-40 transition-colors">
                  <XCircle size={14} /> Arrêter
                </button>
              </>
            )}
          </div>
        </div>
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4">
          <div>
            <p className="text-sm font-medium text-gray-700">Relancer l'IA sur les documents non analysés</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Ré-analyse (résumé, catégorie, tags) tous les documents <strong>extraits mais non
              enrichis</strong> — une tâche durable par document, suivie dans « Tâches ».
            </p>
            {counts && ligneAvancement(counts.enrich_total, counts.reenrich, counts.jobs_enrich)}
            {enEchecRepete > 0 && (
              <p className="text-xs text-red-600 mt-1">
                Dont <strong>{enEchecRepete.toLocaleString('fr-FR')}</strong> en échec répété (3 tentatives) :
                ignorés par le bouton, la raison est dans « Tâches ».{' '}
                <button type="button" onClick={() => reenrichLot(true)} disabled={reenrichingLot}
                  className="underline hover:text-red-700 disabled:opacity-40">
                  Réessayer quand même
                </button>
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={() => reenrichLot()}
            disabled={reenrichingLot || nonAnalyses === 0}
            className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-violet-200 text-violet-600 rounded-lg hover:bg-violet-50 disabled:opacity-40 transition-colors"
          >
            {reenrichingLot ? <LoadingSpinner size={14} /> : <Bot size={14} />}
            {reenrichingLot ? 'Envoi…' : `Relancer l'IA${nonAnalyses ? ` (${nonAnalyses})` : ''}`}
          </button>
        </div>
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4">
          <div>
            <p className="text-sm font-medium text-gray-700">Indexer les documents sans vecteurs</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Recalcule l'<strong>indexation sémantique</strong> des documents qui ont du texte mais
              <strong> aucun vecteur</strong> (étape d'embeddings tombée en échec) : invisibles de la recherche
              sémantique tant qu'ils n'en ont pas. Une tâche durable par document.
            </p>
            {counts && (
              <p className="text-xs text-gray-500 mt-1">
                <strong>{(counts.sans_embeddings ?? 0).toLocaleString('fr-FR')}</strong> document(s) à indexer
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={embedLot}
            disabled={embeddingLot || (counts?.sans_embeddings ?? 0) === 0}
            className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-violet-200 text-violet-600 rounded-lg hover:bg-violet-50 disabled:opacity-40 transition-colors"
          >
            {embeddingLot ? <LoadingSpinner size={14} /> : <Bot size={14} />}
            {embeddingLot ? 'Envoi…' : `Indexer${counts?.sans_embeddings ? ` (${counts.sans_embeddings})` : ''}`}
          </button>
        </div>
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4">
          <div>
            <p className="text-sm font-medium text-gray-700">Ré-analyser les documents sans contenu</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Ré-extrait le <strong>contenu</strong> des documents <strong>au texte vide</strong>
              (PDF scannés) <strong>et des médias catalogués</strong> (images/photos) : récupère le fichier
              (fetch NAS si distant, <strong>temporaire</strong>), relance Tika + IA (OCR/description vision)
              — <strong>sans créer de doublon</strong>. Tâche durable.
            </p>
            {counts && ligneAvancement(counts.docs_total, aAnalyser, counts.jobs_analyze)}
          </div>
          <button
            type="button"
            onClick={analyserLot}
            disabled={analysingLot || aAnalyser === 0}
            className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-blue-200 text-blue-600 rounded-lg hover:bg-blue-50 disabled:opacity-40 transition-colors"
          >
            {analysingLot ? <LoadingSpinner size={14} /> : <RefreshCw size={14} />}
            {analysingLot ? 'Envoi…' : `Ré-analyser${aAnalyser ? ` (${aAnalyser})` : ''}`}
          </button>
        </div>
        {/* Description IA vision des IMAGES cataloguées → les rend cherchables par contenu. */}
        <div className="px-4 py-3 border-t border-gray-100 space-y-3">
          <div>
            <p className="text-sm font-medium text-gray-700">Décrire les images (IA vision)</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Génère une <strong>description / OCR</strong> des <strong>photos cataloguées</strong> via
              le modèle <strong>vision</strong> (qwen2.5vl) → texte + embeddings → <strong>cherchables par
              contenu</strong>. Ciblé <strong>images uniquement</strong> (pas les vidéos/audio).
              <strong> Long et gourmand en GPU</strong> — vise de préférence un <strong>dossier précis</strong>
              (48 000 photos = plusieurs jours).
            </p>
            {counts && ligneAvancement(counts.images_total, counts.images, counts.jobs_analyze)}
          </div>

          {/* Étape 1 : choisir un dossier (source → Explorer → dossier). */}
          <div className="rounded-lg border border-violet-100 bg-violet-50/40 p-2.5 space-y-2">
            <div className="flex items-center gap-2 flex-wrap text-xs">
              <span className="text-gray-600 font-medium">🎯 1. Choisis un dossier :</span>
              {imgSources.length > 0 && (
                <select value={imgSourceId} onChange={e => setImgSourceId(e.target.value)}
                  className="text-xs border border-gray-200 rounded-md px-2 py-1 bg-white">
                  {imgSources.map(s => <option key={s.id} value={s.id}>{s.libelle}{s.hote ? ` (${s.hote})` : ''}</option>)}
                </select>
              )}
              <button type="button" onClick={() => setImgPicker(v => !v)} disabled={imgSources.length === 0}
                title={imgSources.length === 0 ? SANS_SOURCE : undefined}
                className="flex items-center gap-1 px-2 py-1 rounded-md border border-violet-300 text-violet-700 bg-white hover:bg-violet-50 disabled:opacity-50 disabled:hover:bg-white disabled:cursor-not-allowed">
                <FolderOpen size={13} /> {imgPicker ? 'Fermer' : 'Explorer…'}
              </button>
              {imgPrefixe && (
                <span className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-white text-violet-700 border border-violet-200 min-w-0">
                  <span className="truncate font-mono max-w-xs" title={imgPrefixe}>{imgPrefixeLabel}</span>
                  <button type="button" onClick={() => { setImgPrefixe(''); setImgPrefixeLabel('') }} title="Retirer" className="hover:text-violet-900 shrink-0">✕</button>
                </span>
              )}
            </div>
            {imgPicker && imgSources.length > 0 && (
              <SmbFolderPicker
                source={imgSources.find(s => s.id === imgSourceId) ?? imgSources[0]}
                onPick={(p, label) => { setImgPrefixe(p); setImgPrefixeLabel(label); setImgPicker(false) }}
                onClose={() => setImgPicker(false)}
              />
            )}

            {/* Étape 2 : lancer sur CE dossier (activé seulement si un dossier est choisi). */}
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs text-gray-600 font-medium">2. Lance :</span>
              <button
                type="button"
                onClick={() => decrireImages('dossier')}
                disabled={analysingImages || !imgPrefixe || (imgDossierNb ?? 0) === 0}
                className="flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg bg-violet-600 text-white hover:bg-violet-700 disabled:opacity-40 disabled:bg-gray-300 transition-colors"
                title={imgPrefixe ? `Décrire les ${imgDossierNb ?? 0} image(s) de ce dossier (+ sous-dossiers)` : 'Choisis d\'abord un dossier ci-dessus'}
              >
                {analysingImages ? <LoadingSpinner size={14} /> : <RefreshCw size={14} />}
                {imgPrefixe
                  ? `▶ Décrire CE dossier${imgDossierNb != null ? ` (${imgDossierNb})` : ''}`
                  : '▶ Décrire ce dossier (choisis un dossier)'}
              </button>
            </div>
          </div>

          {/* Option « tout le NAS » — reléguée, déconseillée (des jours de GPU). */}
          <div className="text-xs text-gray-400">
            Ou décrire <strong>toutes</strong> les images du NAS (déconseillé — plusieurs jours) :
            <button
              type="button"
              onClick={() => decrireImages('tout')}
              disabled={analysingImages || (counts?.images ?? 0) === 0}
              className="ml-2 underline text-gray-500 hover:text-gray-700 disabled:opacity-40"
            >
              Décrire tout le NAS{counts?.images ? ` (${counts.images})` : ''}
            </button>
          </div>
        </div>
        <div className="px-4 py-3">
          <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between gap-2 sm:gap-4">
            <div>
              <p className="text-sm font-medium text-gray-700">Purger les doublons</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Supprime les documents indexés plusieurs fois (même contenu ou même chemin).
                Conserve la version la mieux enrichie. <strong>« Tester »</strong> simule sans rien supprimer.
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={testerDoublons}
                disabled={testingDoublons || purgingDoublons}
                className="flex items-center gap-1.5 px-3 py-2 text-sm border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 disabled:opacity-40 transition-colors"
              >
                {testingDoublons ? <LoadingSpinner size={14} /> : <Search size={14} />}
                {testingDoublons ? 'Test…' : 'Tester la présence'}
              </button>
              <button
                type="button"
                onClick={purgerDoublons}
                disabled={purgingDoublons || testingDoublons}
                className="flex items-center gap-1.5 px-3 py-2 text-sm border border-red-200 text-red-600 rounded-lg hover:bg-red-50 disabled:opacity-40 transition-colors"
              >
                {purgingDoublons ? <LoadingSpinner size={14} /> : <Trash2 size={14} />}
                {purgingDoublons ? 'Purge…' : 'Purger'}
              </button>
            </div>
          </div>

          {/* Récap du dry-run (« Tester la présence ») */}
          {dryRunDoublons && (
            <div className="mt-3 rounded-lg border border-gray-200 bg-gray-50/60 p-3">
              <div className="flex items-center justify-between mb-1">
                <p className="text-sm font-medium text-gray-700">
                  {(dryRunDoublons.nb_a_supprimer ?? 0) > 0
                    ? `${dryRunDoublons.nb_a_supprimer} doublon(s) dans ${dryRunDoublons.nb_groupes} groupe(s)`
                    : 'Aucun doublon détecté ✓'}
                  {(dryRunDoublons.octets_recuperables ?? 0) > 0 &&
                    ` · ${formatOctets(dryRunDoublons.octets_recuperables ?? 0)} récupérables`}
                </p>
                <button type="button" onClick={() => setDryRunDoublons(null)} className="text-gray-400 hover:text-gray-600"><X size={14} /></button>
              </div>
              {(dryRunDoublons.apercu?.length ?? 0) > 0 && (
                <ul className="text-xs text-gray-500 space-y-1 max-h-48 overflow-auto mt-1">
                  {dryRunDoublons.apercu!.map((g, i) => (
                    <li key={i} className="flex items-start gap-1.5">
                      <span className="text-[10px] px-1 py-0.5 rounded bg-gray-200 text-gray-600 shrink-0 mt-0.5">{g.type}</span>
                      <span className="min-w-0">
                        <span className="text-green-700">garde</span> <strong>{g.garder.nom}</strong>
                        {' · '}<span className="text-red-500">retire</span> {g.supprimer.map(s => s.nom).join(', ')}
                      </span>
                    </li>
                  ))}
                  {(dryRunDoublons.nb_groupes ?? 0) > (dryRunDoublons.apercu?.length ?? 0) && (
                    <li className="text-gray-400">+{(dryRunDoublons.nb_groupes ?? 0) - (dryRunDoublons.apercu?.length ?? 0)} autre(s) groupe(s)…</li>
                  )}
                </ul>
              )}
            </div>
          )}
        </div>

        {/* Normalisation tags/catégories */}
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4">
          <div>
            <p className="text-sm font-medium text-gray-700">Normaliser les tags & catégories</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Fusionne les variantes d'<strong>accent et de casse</strong> (« présentation »/« presentation »)
              et force les <strong>sigles connus en MAJUSCULES</strong> (iban → IBAN). Réversible
              (sauvegarde côté serveur).{' '}
              <button type="button" onClick={() => setShowAcronymes(v => !v)} className="text-blue-600 hover:underline">
                {showAcronymes ? 'Masquer' : 'Gérer'} le dictionnaire d'acronymes
              </button>
            </p>
          </div>
          <button
            type="button"
            onClick={normaliser}
            disabled={normalisant}
            className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-blue-200 text-blue-600 rounded-lg hover:bg-blue-50 disabled:opacity-40 transition-colors"
          >
            {normalisant ? <LoadingSpinner size={14} /> : <RefreshCw size={14} />}
            {normalisant ? 'Normalisation…' : 'Normaliser'}
          </button>
        </div>
        {showAcronymes && (
          <div className="px-4 py-3 bg-gray-50/50">
            <AcronymesEditor value={acronymes} onChange={setAcronymes} />
          </div>
        )}

        {/* Liste fermée des catégories (prompts A3) : simulation, regroupement annulable */}
        <CategoriesListeFermee />

        {/* Sauvegarde de la base */}
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4">
          <div>
            <p className="text-sm font-medium text-gray-700">Sauvegarder la base de données</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Dump PostgreSQL (documents, métadonnées IA, embeddings, plans, journaux) dans
              <strong> storage/backups/</strong>. Restauration via <code className="text-[11px]">pg_restore</code> (documentée).
              {backups.length > 0 && <> Dernière : <strong>{new Date(backups[0].date).toLocaleString('fr-FR')}</strong> ({formatOctets(backups[0].taille_octets)}) · {backups.length} sauvegarde(s).</>}
            </p>
          </div>
          <button
            type="button"
            onClick={sauvegarder}
            disabled={backuping}
            className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-green-200 text-green-700 rounded-lg hover:bg-green-50 disabled:opacity-40 transition-colors"
          >
            {backuping ? <LoadingSpinner size={14} /> : <Save size={14} />}
            {backuping ? 'Sauvegarde…' : 'Sauvegarder'}
          </button>
        </div>

        {/* Sauvegarde AUTOMATIQUE (worker) */}
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4">
          <div>
            <p className="text-sm font-medium text-gray-700">Sauvegarde automatique</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Le worker sauvegarde la base à intervalle régulier et ne garde que les N plus récentes.
              <strong> Écris de préférence sur un disque externe</strong> (variable <code className="text-[11px]">BACKUP_DIR</code>
              = montage NAS/NFS) pour survivre à une perte du conteneur.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <select value={backupAuto}
              onChange={e => { const v = e.target.value; setBackupAuto(v); systemApi.updateConfig({ backup_auto_heures: v }).then(() => toast.success(v === '0' ? 'Sauvegarde auto désactivée' : `Sauvegarde auto : toutes les ${v} h`)).catch(() => toast.error('Échec')) }}
              className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white">
              <option value="0">Désactivée</option>
              <option value="1">Toutes les 1 h</option>
              <option value="3">Toutes les 3 h</option>
              <option value="6">Toutes les 6 h</option>
              <option value="12">Toutes les 12 h</option>
              <option value="24">Toutes les 24 h</option>
            </select>
            <select value={backupRet} aria-label="Sauvegardes conservées"
              onChange={e => { const v = e.target.value; setBackupRet(v); systemApi.updateConfig({ backup_retention: v }).then(() => toast.success(`Conserve ${v} sauvegardes`)).catch(() => toast.error('Échec')) }}
              className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white" title="Nombre de sauvegardes conservées">
              <option value="4">garder 4</option>
              <option value="8">garder 8</option>
              <option value="16">garder 16</option>
              <option value="24">garder 24</option>
            </select>
          </div>
        </div>

        {/* Phrase de protection : chiffrement + suppression protégée */}
        <ProtectionSauvegardes etat={protection.etat} recharger={protection.recharger} />

        {/* Concurrence du worker (tâches en parallèle) — réglable à chaud */}
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4 border-t border-gray-100">
          <div>
            <p className="text-sm font-medium text-gray-700">Tâches en parallèle</p>
            <p className="text-xs text-gray-400 mt-0.5">
              <strong>GPU</strong> = tâches qui utilisent l'IA (Analyse, vision, embeddings, transcription) :
              garde un plafond bas, la carte graphique ne gagne rien à en lancer plus (risque de saturation VRAM).
              <strong> I/O</strong> = synchro NAS et réorganisation (réseau/disque) : peuvent tourner
              <em> en plus</em>, à côté du GPU. Effet immédiat (~10 s), sans redémarrage.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <label className="text-xs text-gray-500 flex items-center gap-1">GPU
              <select value={concGpu} aria-label="Tâches GPU en parallèle"
                onChange={e => { const v = e.target.value; setConcGpu(v); systemApi.updateConfig({ concurrence_gpu: v }).then(() => toast.success(`GPU : ${v} tâche(s) en parallèle`)).catch(() => toast.error('Échec')) }}
                className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white">
                {['1', '2', '3', '4'].map(n => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
            <label className="text-xs text-gray-500 flex items-center gap-1">I/O
              <select value={concIo} aria-label="Tâches I/O en parallèle"
                onChange={e => { const v = e.target.value; setConcIo(v); systemApi.updateConfig({ concurrence_io: v }).then(() => toast.success(`I/O : ${v} tâche(s) en parallèle`)).catch(() => toast.error('Échec')) }}
                className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white">
                {['1', '2', '3', '4', '5', '6'].map(n => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          </div>
        </div>

        {/* Plage horaire des tâches de fond (plan lots IA, étape 4) */}
        <PlageLotsIA debut={plageLots.debut} fin={plageLots.fin}
          onEnregistre={(debut, fin) => setPlageLots({ debut, fin })} />

        {/* Rattrapage de nuit : erreurs, analyse IA et vecteurs manquants (remplace n8n, 18/11/2026) */}
        <RattrapageNuit />

        {/* Documents en erreur : par cause puis par dossier, export CSV, relance (28/11/2026) */}
        <DocumentsEnErreur />

        {/* Prewarm — garder le modèle de rapport chaud (réglable à chaud) */}
        <div className="flex flex-col items-start sm:flex-row sm:items-center sm:justify-between px-4 py-3 gap-2 sm:gap-4 border-t border-gray-100">
          <div>
            <p className="text-sm font-medium text-gray-700">Garder le modèle de rapport « chaud »</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Maintient le modèle de <strong>rapport</strong> résident en VRAM pour éviter un rechargement
              à froid au 1ᵉʳ rapport. <strong>Sur un GPU partagé</strong> (assistant vocal, autres projets),
              le <strong>désactiver</strong> rend la VRAM aux autres à la demande — utile si le modèle de
              rapport est petit (recharge en quelques secondes). Effet immédiat, sans redémarrage.
            </p>
          </div>
          <button type="button" role="switch" aria-checked={prewarm}
            onClick={() => { const v = !prewarm; setPrewarm(v); systemApi.updateConfig({ prewarm_enabled: v ? '1' : '0' }).then(() => toast.success(v ? 'Modèle de rapport gardé chaud' : 'Prewarm désactivé — VRAM rendue à la demande')).catch(() => { setPrewarm(!v); toast.error('Échec') }) }}
            className={clsx('relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors',
              prewarm ? 'bg-emerald-500' : 'bg-gray-300')}>
            <span className={clsx('inline-block h-4 w-4 rounded-full bg-white transition-transform', prewarm ? 'translate-x-6' : 'translate-x-1')} />
          </button>
        </div>

        {/* Liste des sauvegardes existantes (tableau nom · taille · localisation) */}
        <div className="px-4 py-3">
          <button type="button" onClick={() => setShowBackups(v => !v)}
            className="flex items-center gap-1.5 text-sm font-medium text-gray-700 hover:text-blue-600">
            {showBackups ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            Sauvegardes existantes <span className="text-xs text-gray-400 font-normal">({backups.length})</span>
          </button>
          {showBackups && (
            backups.length === 0 ? (
              <p className="text-xs text-gray-400 mt-2">Aucune sauvegarde pour l'instant.</p>
            ) : (
              <div className="mt-2 overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="text-left text-gray-500 border-b border-gray-100">
                      <th className="py-1.5 pr-3 font-medium">Nom</th>
                      <th className="py-1.5 pr-3 font-medium text-right">Taille</th>
                      <th className="py-1.5 pr-3 font-medium">Date</th>
                      <th className="py-1.5 pr-3 font-medium">Localisation</th>
                      <th className="py-1.5 pr-3 font-medium">Chiffrée</th>
                      <th className="py-1.5 pr-3 font-medium text-right">Télécharger</th>
                      <th className="py-1.5 font-medium text-right"><span className="sr-only">Supprimer</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {backups.map(b => (
                      <tr key={b.fichier} className="border-b border-gray-50 hover:bg-gray-50">
                        <td className="py-1.5 pr-3 font-mono text-gray-700 truncate max-w-[16rem]" title={b.fichier}>{b.fichier}</td>
                        <td className="py-1.5 pr-3 text-right text-gray-600 whitespace-nowrap">{formatOctets(b.taille_octets)}</td>
                        <td className="py-1.5 pr-3 text-gray-500 whitespace-nowrap">{b.date ? new Date(b.date).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—'}</td>
                        <td className="py-1.5 pr-3 font-mono text-gray-400 truncate max-w-[14rem]" title={b.dossier}>{b.dossier ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-gray-600">
                          {b.chiffree ? <span className="inline-flex items-center gap-1 text-green-700"><Lock size={12} aria-hidden="true" /> oui</span> : 'non'}
                        </td>
                        <td className="py-1.5 pr-3 text-right">
                          <a href={systemApi.backupDownloadUrl(b.fichier)} download
                            title="Télécharger cette sauvegarde"
                            className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-800">
                            <Download size={13} /> <span className="hidden sm:inline">Télécharger</span>
                          </a>
                        </td>
                        <td className="py-1.5 text-right whitespace-nowrap">
                          <SupprimerSauvegarde fichier={b.fichier} phraseDefinie={!!protection.etat?.phrase_definie}
                            onSupprimee={() => systemApi.listBackups().then(setBackups).catch(() => {})} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          )}
        </div>
      </div>
    </section>
     </div>
    </CollapsibleSection>
  )
}
