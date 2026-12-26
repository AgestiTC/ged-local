/**
 * Couche API — DocFlow AI
 * ========================
 * Fonctions typées pour chaque endpoint backend.
 */

import type { VerificationTitre } from '../utils/wikiTitre'
import { signalerNouveauJob } from '../stores/jobsStore'
import { apiClient, apiClientLong } from './client'
import { paramsInfos, type ChoixInfos } from '../utils/filtresInfos'
import type { AuthUtilisateur } from '../utils/acces'
import type { CompteursMailsEntete } from '../stores/mailsEnteteStore'
import type {
  Document,
  InfosConnues,
  DocumentVersion,
  DossierSurveille,
  GenerateReportRequest,
  MetadonneeIA,
  ChampCorrigeable,
  PromptPreset,
  Template,
} from '../types'

/**
 * Message d'erreur LISIBLE renvoyé par l'API (`detail` de FastAPI), sinon message réseau.
 * À utiliser dans les `catch` plutôt qu'un texte générique : le backend explique souvent
 * précisément quoi faire (ex. « Mot de passe illisible : re-saisis-le »), et l'avaler
 * laisse l'utilisateur sans piste.
 */
export function extractApiError(e: unknown, defaut = 'Erreur inconnue'): string {
  if (e && typeof e === 'object') {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    if (err.response?.data?.detail) return err.response.data.detail
    if (err.message) return err.message
  }
  return defaut
}

// ─── Documents ───────────────────────────────────────────────────────────────

export interface ListDocumentsParams {
  page?: number
  page_size?: number
  statut?: string
  extension?: string
  source?: string
  q?: string
  tag?: string
  categorie?: string  // '__sans__' = non classé
  texte?: boolean     // true = uniquement docs avec texte (exclut médias catalogués)
  annee?: number
  lieu?: string
  pays?: string
}

/** Années et lieux connus ; chaque liste est comptée avec le choix fait dans l'autre. */
export interface FiltresInfos {
  annees: { annee: number; nb: number }[]
  lieux: { lieu: string; pays: string | null; nb: number }[]
}

export type GroupBy = 'extension' | 'categorie' | 'tag'
export interface DocumentGroup { valeur: string | null; nb: number }

export interface ListDocumentsResponse {
  total: number
  /** true = estimation (liste sans filtre sur un gros index) : afficher « ≈ » */
  total_approx?: boolean
  page: number
  page_size: number
  pages: number
  documents: Document[]
}

/** Un fichier de la liste à plat (« cocher tout le dossier ») : de quoi estimer le contexte sans relire l'arbre. */
export interface FichierPlat { id: string; nom: string; taille_octets?: number | null; texte_longueur?: number | null }

export interface TreeNode { chemin: string; nom: string; nb: number }
export interface TreeFile {
  id: string; nom: string; extension: string; statut: string; taille_octets?: number; chemin: string
  /** Copie d'un contenu déjà indexé ailleurs (même texte, même analyse que son original). */
  copie?: boolean
  /** Porte du texte extrait → utilisable comme matière d'un rapport. Faux = média/scan sans texte. */
  exploitable?: boolean
  /** Nombre de caractères extraits — base HONNÊTE de l'estimation du contexte (≠ taille du fichier). */
  texte_longueur?: number | null
}

/** Compteurs d'un dossier de la GED (explorateur de dossiers). */
export interface CompteursDossier { documents: number; sans_texte: number; en_cours: number; erreurs: number }
export interface EmplacementGED extends CompteursDossier { chemin: string; libelle: string }
export interface EmplacementsGED { chemin: ''; emplacements: EmplacementGED[]; totaux: CompteursDossier }
export interface DossierGED extends CompteursDossier { nom: string; chemin: string }
export interface FichierGED { id: string; nom: string; chemin: string; statut: string; extension: string | null; exploitable: boolean }
export interface NiveauGED {
  chemin: string
  fil: { libelle: string; chemin: string }[]
  totaux: CompteursDossier & { dossiers: number; fichiers: number }
  dossiers: DossierGED[]
  fichiers: FichierGED[]
  reste_fichiers: number
}

export const documentsApi = {
  list: (params?: ListDocumentsParams) =>
    apiClient.get<ListDocumentsResponse>('/documents', { params }).then(r => r.data),

  get: (id: string) =>
    apiClient.get<Document>(`/documents/${id}`).then(r => r.data),

  /** Le fichier ORIGINAL (local ou NAS), en mémoire — ex. un classeur indexé repris comme template. */
  fichier: (id: string) =>
    apiClient.get<Blob>(`/documents/${id}/file`, { params: { download: true }, responseType: 'blob' })
      .then(r => r.data),

  getText: (id: string) =>
    apiClient.get<{ document_id: string; nom: string; texte: string; nb_caracteres: number }>(
      `/documents/${id}/text`
    ).then(r => r.data),

  /** URL (relative → proxy) du fichier original : aperçu inline ou téléchargement. */
  fileUrl: (id: string, download = false) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/documents/${id}/file${download ? '?download=true' : ''}`
  },

  filtres: (choisis: ChoixInfos) =>
    apiClient.get<FiltresInfos>('/documents/filtres', { params: paramsInfos(choisis) }).then(r => r.data),

  groups: (by: GroupBy) =>
    apiClient.get<{ by: GroupBy; nb_groupes: number; groupes: DocumentGroup[] }>(
      '/documents/groups', { params: { by } }
    ).then(r => r.data),

  // Arbre de dossiers des documents indexés (chargement paresseux). prefixe='' = racines.
  tree: (prefixe = '', texte = true) =>
    apiClient.get<{ prefixe: string; dossiers: TreeNode[]; fichiers: TreeFile[]; tronque?: boolean }>(
      '/documents/tree', { params: { prefixe, texte } }
    ).then(r => r.data),

  /** Explorateur de dossiers (maquette A) : '' = les emplacements ; sinon le contenu direct du dossier,
   *  agrégé en SQL (sous-dossiers comptés, fichiers du niveau, fil d'Ariane). Copies exclues. */
  emplacementsGed: () =>
    apiClient.get<EmplacementsGED>('/documents/dossiers').then(r => r.data),
  dossierGed: (chemin: string) =>
    apiClient.get<NiveauGED>('/documents/dossiers', { params: { chemin } }).then(r => r.data),

  // Tous les fichiers sous un préfixe (récursif) → « cocher tout le dossier ».
  treeFlat: (prefixe: string, texte = true) =>
    documentsApi.treeFlatComplet(prefixe, texte).then(r => r.fichiers),

  /** Idem, avec `tronque` : vrai quand le dossier dépasse le plafond serveur (20 000) et que la liste est coupée. */
  treeFlatComplet: (prefixe: string, texte = true) =>
    apiClient.get<{ prefixe: string; fichiers: Array<FichierPlat>; tronque?: boolean }>(
      '/documents/tree', { params: { prefixe, texte, flat: true } }
    ).then(r => ({ fichiers: r.data.fichiers, tronque: !!r.data.tronque })),

  // Relance l'IA (tâche durable) → renvoie un job_id à suivre via jobsApi.
  // `route` indique l'aiguillage backend : 'enrich' (texte) ou 'analyze' (média/scan → OCR vision).
  enrich: (id: string) =>
    apiClient.post<{ job_id: string; statut: string; deja?: boolean; route?: 'enrich' | 'analyze' }>(`/documents/${id}/enrich`).then(nouveauJob),

  getMetadata: (id: string) =>
    apiClient.get<MetadonneeIA>(`/documents/${id}/metadata`).then(r => r.data),

  // Chaque champ envoyé est une correction faite à la main (B7) ; `rendre_a_ia` lève la protection.
  patchMetadata: (id: string, data: Partial<Pick<MetadonneeIA, 'tags' | 'categorie' | 'sous_categorie' | 'resume' | 'niveau_confidentialite' | 'mots_cles' | 'entites'>>
    & { rendre_a_ia?: ChampCorrigeable[] }) =>
    apiClient.patch<MetadonneeIA>(`/documents/${id}/metadata`, data).then(r => r.data),

  getVersions: (id: string) =>
    apiClient.get<{ document_id: string; versions: DocumentVersion[] }>(`/documents/${id}/versions`).then(r => r.data),

  delete: (id: string) =>
    apiClient.delete(`/documents/${id}`).then(r => r.data),

  // dry_run=true → simule (récap sans rien supprimer) ; sinon supprime.
  purgeDoublons: (dryRun = false) =>
    apiClient.post<{
      dry_run: boolean; supprimes?: number; message: string
      nb_groupes?: number; nb_a_supprimer?: number; octets_recuperables?: number
      apercu?: Array<{ type: string; garder: { nom: string; chemin: string; statut: string }; supprimer: Array<{ nom: string; chemin: string }> }>
    }>('/documents/purge-duplicates', null, { params: dryRun ? { dry_run: true } : undefined }).then(r => r.data),

  // Relance l'IA en lot sur les documents extraits mais non enrichis (tâches durables).
  // `inclureEchecs` : relance AUSSI les docs déjà en échec répété (ignorés par défaut).
  // Remet en file l'indexation sémantique (ia_embed) des originaux avec texte mais sans vecteurs.
  embedBatch: () =>
    apiClient.post<{ enqueued: number; message: string }>('/documents/embed-batch').then(r => r.data),
  reenrichBatch: (inclureEchecs = false) =>
    apiClient.post<{ enqueued: number; message: string }>('/documents/reenrich-batch', null,
      { params: inclureEchecs ? { inclure_echecs: true } : undefined }).then(r => r.data),

  // Analyse le CONTENU d'un doc (média/doc au texte vide), local ou SMB (fetch temporaire, zéro doublon).
  analyze: (id: string) =>
    apiClient.post<{ job_id: string; statut: string; deja?: boolean }>(`/documents/${id}/analyze`).then(r => r.data),

  // Analyse de contenu en lot : scope = empty (docs sans texte) | media (médias) | images (photos
  // cataloguées → description IA vision) | all. `limit` = taille max du lot ; `prefixe` = dossier ciblé.
  analyzeBatch: (scope: 'media' | 'images' | 'empty' | 'all' = 'empty', limit = 1000, prefixe?: string) =>
    apiClient.post<{ enqueued: number; message: string }>('/documents/analyze-batch', null, { params: { scope, limit, prefixe } }).then(r => r.data),
  // Nombre d'images cataloguées sous un dossier (pour cibler la description vision par dossier).
  imagesCount: (prefixe?: string) =>
    apiClient.get<{ images: number; prefixe: string | null }>('/documents/images/count', { params: { prefixe } }).then(r => r.data),

  // Compteurs réels pour les boutons de maintenance.
  maintenanceCounts: () =>
    apiClient.get<{ reenrich: number; reenrich_echecs: number; sans_embeddings?: number; sans_texte: number; medias: number; images: number; docs_total: number; enrich_total: number; images_total: number; jobs_enrich: number; jobs_analyze: number }>('/documents/maintenance/counts').then(r => r.data),
}

// ─── Jobs (tâches durables) ───────────────────────────────────────────────────

export interface JobInfo {
  id: string
  type: string
  statut: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  progress_message: string | null
  document_id: string | null
  parametres: Record<string, unknown> | null
  resultat: Record<string, unknown> | null
  erreur: string | null
  created_at: string | null
  started_at: string | null
  completed_at: string | null
}

export type JobResumeInfo = Omit<JobInfo, 'resultat'>

/** Réponse de `GET /api/jobs/summary` : compteurs réels, 5 plus récents, et jobs qui tournent. */
export interface JobsResume {
  en_cours: number
  en_attente: number
  /** Travaux des dernières 24 h ENCORE en échec : un même travail compte une fois, réussi depuis = 0. */
  echecs_recents: number
  /** Sans `resultat` ; `parametres` réduits au libellé (cible / chemin / partage). */
  derniers: JobResumeInfo[]
  /** Jobs qui tournent : avec `resultat` (compteur fait/total → temps restant). */
  actifs: JobInfo[]
}

/** Une tâche vue dans la file : type et avancement, jamais son contenu. */
export interface TacheFileIA {
  type: string
  libelle: string
  statut: string
  depuis: string | null
  avancement: number
  prioritaire: boolean
  creer: boolean
}

export interface FileIAEtat {
  job_id: string
  libelle: string
  statut: string
  raison: 'pause_ia' | 'hors_plage' | 'taches_devant' | 'gpu_occupe' | 'autre_etape' | 'reprise_prevue' | 'demarrage' | 'aucune'
  message: string
  position: number | null
  nb_devant: number
  devant: TacheFileIA[]
  en_cours: TacheFileIA[]
  budget: number
  pause_ia: boolean
  /** Hors de la plage horaire des lots IA : les tâches de fond attendent, comme en pause. */
  hors_plage?: boolean
  prioritaire: boolean
  peut_prioriser: boolean
  peut_agir?: boolean   // l'appelant a lancé la tâche (ou est admin) : Continuer / Annuler permis
  estimation: { debut: string; minutes: number; plafonnee: boolean } | null
}

export const jobsApi = {
  list: (params?: { statut?: string; type?: string; limit?: number }) =>
    apiClient.get<{ jobs: JobInfo[] }>('/jobs', { params }).then(r => r.data),
  // Compteurs RÉELS (COUNT en base, non plafonné) : en cours / en file — pour le badge « Tâches ».
  stats: () =>
    apiClient.get<{ running: number; pending: number; actifs: number }>('/jobs/stats').then(r => r.data),
  /** Compteurs + 5 derniers + jobs actifs en UN appel (badge « Tâches » : remplace list + list + stats). */
  summary: () =>
    apiClient.get<JobsResume>('/jobs/summary').then(r => r.data),
  get: (id: string) =>
    apiClient.get<JobInfo>(`/jobs/${id}`).then(r => r.data),
  cancel: (id: string) =>
    apiClient.post<{ job_id: string; statut: string }>(`/jobs/${id}/cancel`).then(r => r.data),
  /** Pourquoi la tâche attend, derrière quoi, jusqu'à quand (02/11/2026). */
  file: (id: string) =>
    apiClient.get<FileIAEtat>(`/jobs/${id}/file`).then(r => r.data),
  /** « Continuer » : part au prochain créneau GPU libre, devant tout le reste (tâches de « Créer »). */
  prioriser: (id: string) =>
    apiClient.post<{ job_id: string; prioritaire: boolean }>(`/jobs/${id}/prioriser`).then(r => r.data),
  purgeCount: (days = 365) =>
    apiClient.get<{ total_termines: number; anciens: number; days: number }>('/jobs/purge/count', { params: { days } }).then(r => r.data),
  purge: (scope: 'all' | 'older_than' = 'older_than', days = 365) =>
    apiClient.post<{ supprimes: number; scope: string; days: number | null }>('/jobs/purge', null, { params: { scope, days } }).then(r => r.data),
}

/** Diagnostic du fichier de log : permet de dire POURQUOI la page est vide (au lieu de rien). */
export interface LogsDiagnostic {
  existe?: boolean; taille_octets?: number; lisible?: boolean; erreur?: string | null
  actif?: boolean; erreur_handler?: string | null; aveugle?: boolean; conseil?: string | null
}
export interface LogsTail { lines: string[]; count: number; source: string | null; diagnostic?: LogsDiagnostic }

export const logsApi = {
  tail: (lines = 200) =>
    apiClient.get<LogsTail>('/logs/tail', { params: { lines } }).then(r => r.data),
}

/** Événement d'audit métier (observabilité Phase 2) — relie UI→API→worker par correlation_id. */
export interface AuditEvent {
  id: string; correlation_id: string | null; acteur: string; action: string
  cible: string | null; statut: string; duree_ms: number | null
  message: string | null; detail: Record<string, unknown> | null; created_at: string | null
  auteur?: string | null   // qui : identifiant SSO ou « jeton:<nom> » (null si authentification éteinte)
}
export const auditApi = {
  list: (params?: { action?: string; statut?: string; acteur?: string; correlation_id?: string; limit?: number }) =>
    apiClient.get<{ events: AuditEvent[] }>('/audit', { params }).then(r => r.data.events),
  actions: () =>
    apiClient.get<{ actions: string[] }>('/audit/actions').then(r => r.data.actions),
}

/**
 * Suit un job jusqu'à son état final (completed|failed|cancelled) en pollant `jobsApi.get`.
 * `onProgress` est appelé à chaque tick. Renvoie le job final.
 */
export async function suivreJob(
  jobId: string,
  onProgress?: (job: JobInfo) => void,
  intervalleMs = 1000,
): Promise<JobInfo> {
  // Attente entre deux polls (pas de dépendance externe).
  const pause = (ms: number) => new Promise<void>(r => { setTimeout(r, ms) })
  for (;;) {
    const job = await jobsApi.get(jobId)
    onProgress?.(job)
    if (job.statut === 'completed' || job.statut === 'failed' || job.statut === 'cancelled') return job
    await pause(intervalleMs)
  }
}

// ─── Doublons ────────────────────────────────────────────────────────────────

export interface DuplicateFile {
  chemin: string
  nom: string
  relatif: string
  taille_octets: number
  garder: boolean
  /** Emplacement de l'inventaire (Médiathèque, NAS 2, PC…) — copies sur disque, étape 6. */
  emplacement?: string
  emplacement_id?: number
  sur_serveur?: boolean
}

export interface DuplicateGroup {
  hash: string
  taille_octets: number
  fichiers: DuplicateFile[]
}

export interface PasseCopies {
  id: number
  statut: string
  debut?: string | null
  fin?: string | null
  octets_lus?: number
  nb_partielles?: number
  nb_completes?: number
  message?: string | null
}

export interface DuplicatesResponse {
  source?: 'inventaire'
  groupes: DuplicateGroup[]
  nb_groupes: number
  nb_groupes_affiches?: number
  nb_fichiers: number
  octets_recuperables: number
  nb_emplacements?: number
  derniere_passe?: PasseCopies | null
  dossier_quarantaine: string
}

/** Copies vues dossier par dossier : un emplacement, un dossier ou un fichier. */
export interface LigneCopies {
  emplacement_id: number
  chemin: string
  nom: string
  est_dossier: boolean
  /** Volume des fichiers qui ont une copie quelque part. */
  octets: number
  fichiers: number
  /** Pour un fichier : ses premiers autres exemplaires, et leur nombre total. */
  autres?: { emplacement: string; chemin: string }[]
  nb_autres?: number
}
export interface NiveauCopies { lignes: LigneCopies[]; reste: number; octets: number; fichiers: number }

export interface QuarantineResponse {
  deplaces: Array<{ chemin: string; destination: string }>
  erreurs: Array<{ chemin: string; erreur: string }>
  nb_deplaces: number
  nb_erreurs: number
  index_retires: number
  dossier_quarantaine: string
}

// Doublons parmi les fichiers INDEXÉS (hash exact + quasi-doublons IA)
export interface IndexedDupFile { id: string; nom: string; chemin: string; source: string; taille_octets: number; garder: boolean }
export interface IndexedDupGroup { type: 'hash' | 'ia'; cle: string; score: number; fichiers: IndexedDupFile[] }
export interface IndexedDupResponse {
  groupes: IndexedDupGroup[]; nb_groupes: number; nb_fichiers: number
  octets_recuperables: number; note: string | null
}

export const duplicatesApi = {
  // Copies sur disque : lues dans l'inventaire (étape 6), rien n'est parcouru à l'ouverture
  scan: () => apiClient.get<DuplicatesResponse>('/duplicates').then(r => r.data),

  /** Les mêmes copies, dossier par dossier ; sans emplacement, la liste des emplacements. */
  copiesParDossier: (emplacement?: number, chemin?: string) =>
    apiClient.get<NiveauCopies>('/duplicates/dossiers', { params: { emplacement, chemin } }).then(r => r.data),

  // Passe des copies tout de suite (sinon : chaque nuit, après la tournée de l'inventaire)
  lancerPasseCopies: () =>
    apiClient.post<{ job_id: string; statut: string }>('/inventaire/copies').then(r => r.data),

  quarantine: (chemins: string[]) =>
    apiClient.post<QuarantineResponse>('/duplicates/quarantine', { chemins }).then(r => r.data),

  // Doublons des fichiers indexés (hash + IA), périmètre par préfixe de chemin
  indexed: (opts: { prefixe?: string; mode?: 'hash' | 'ia' | 'both'; seuil?: number } = {}) =>
    apiClientLong.get<IndexedDupResponse>('/duplicates/indexed', {
      params: { prefixe: opts.prefixe, mode: opts.mode ?? 'both', seuil: opts.seuil },
    }).then(r => r.data),

  // Images floues (variance du Laplacien) : seuil = netteté minimale
  blurry: (seuil = 100) =>
    apiClientLong.get<{ images: BlurryImage[]; nb: number; seuil: number }>('/duplicates/blurry', {
      params: { seuil },
    }).then(r => r.data),
}

export interface BlurryImage { chemin: string; relatif: string; nom: string; taille_octets: number; nettete: number }

// ─── Liens documentaires (BC ↔ facture) ────────────────────────────────────────

export interface LinkedDoc { id: string; nom: string; chemin: string | null; existe: boolean }
export interface DocumentLink {
  id: string
  type_lien: string        // 'bc_facture' | 'reference' | 'manuel'
  reference: string | null
  score: number
  statut: 'suggere' | 'valide' | 'rejete'
  origine: 'auto' | 'manuel'
  source: LinkedDoc
  cible: LinkedDoc
}

export const linksApi = {
  // Détecte les paires partageant une référence et enregistre les nouvelles suggestions
  scan: (prefixe?: string) =>
    apiClientLong.post<{ documents_analyses: number; suggestions_trouvees: number; nouvelles: number }>(
      '/links/scan', { prefixe },
    ).then(r => r.data),

  list: (statut?: 'suggere' | 'valide' | 'rejete') =>
    apiClient.get<{ liens: DocumentLink[]; nb: number }>('/links', { params: { statut } }).then(r => r.data),

  forDocument: (id: string) =>
    apiClient.get<{ liens: DocumentLink[]; nb: number }>(`/links/document/${id}`).then(r => r.data),

  validate: (id: string) => apiClient.post<DocumentLink>(`/links/${id}/validate`).then(r => r.data),
  reject: (id: string) => apiClient.post<DocumentLink>(`/links/${id}/reject`).then(r => r.data),
  remove: (id: string) => apiClient.delete<{ supprime: boolean }>(`/links/${id}`).then(r => r.data),
}

// ─── Upload ──────────────────────────────────────────────────────────────────

/** Réponse d'une route qui crée un job : réveille tout de suite le relevé du badge « Tâches ». */
const nouveauJob = <T,>(r: { data: T }): T => { signalerNouveauJob(); return r.data }

export interface UploadResponse {
  jobs: Array<{ fichier: string; job_id?: string; statut: string; raison?: string }>
}

export const uploadApi = {
  uploadFiles: (files: File[], onProgress?: (pct: number) => void, folderTag?: string) => {
    const form = new FormData()
    files.forEach(f => form.append('files', f))
    if (folderTag) form.append('folder_tag', folderTag)
    return apiClient.post<UploadResponse>('/upload', form, {
      onUploadProgress: e => {
        if (onProgress && e.total) onProgress(Math.round((e.loaded * 100) / e.total))
      },
    }).then(nouveauJob)
  },
}

// ─── Extraction ──────────────────────────────────────────────────────────────

export const extractApi = {
  relancer: (documentId: string) =>
    apiClient.post<{ document_id: string; job_id: string; statut: string }>(`/extract/${documentId}`).then(nouveauJob),
}

// ─── Génération ──────────────────────────────────────────────────────────────

export interface GenerateResponse {
  job_id: string
  statut: string
  nb_documents: number
  model: string
  stream_url: string
}

export const generateApi = {
  startReport: (request: GenerateReportRequest) =>
    apiClientLong.post<GenerateResponse>('/generate/report', request).then(nouveauJob),

  /** Retourne l'URL SSE pour EventSource (relative si VITE_API_URL vide → proxy nginx) */
  getStreamUrl: (jobId: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/generate/stream/${jobId}`
  },

  // Remplissage d'un template DOCX = tâche durable → job_id à suivre (suivreJob), puis download.
  fillTemplate: (request: { document_ids: string[]; template_id: string; instructions?: string; model?: string }) =>
    apiClient.post<{ job_id: string; statut: string }>('/generate/fill-template', request).then(r => r.data),

  fillTemplateDownloadUrl: (jobId: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/generate/fill-template/download/${jobId}`
  },
}

// ─── Export ──────────────────────────────────────────────────────────────────

// ─── Historique des rapports (archive persistante) ─────────────────────────────
export interface RapportSource { id: string; nom: string }
export interface RapportResume {
  id: string; titre: string; mode?: string | null; prompt?: string | null
  modele?: string | null; nb_caracteres: number; sources: RapportSource[]; created_at?: string | null
}
export interface RapportDetail extends RapportResume { contenu: string }

// ─── Projets de la page Créer (brouillons, reprise, archive, corbeille) ──────────

export interface ProjetResume {
  id: string; titre: string; mode: string; statut: 'brouillon' | 'archive'
  supprime_le: string | null; created_at: string | null; updated_at: string | null; nb_resultats: number
}
export interface ProjetDetail extends ProjetResume {
  etat: Record<string, unknown>
  resultats: { id: string; type: string; ref: string; libelle: string | null; created_at: string | null }[]
}

export const projetsApi = {
  lister: (statut: 'brouillon' | 'archive' | 'corbeille' = 'brouillon', q?: string) =>
    apiClient.get<{ projets: ProjetResume[] }>('/projets', { params: { statut, q: q || undefined } }).then(r => r.data.projets),
  creer: (corps: { titre: string; mode: string; etat: Record<string, unknown> }) =>
    apiClient.post<ProjetDetail>('/projets', corps).then(r => r.data),
  lire: (id: string) => apiClient.get<ProjetDetail>(`/projets/${id}`).then(r => r.data),
  sauvegarder: (id: string, corps: { titre?: string; mode?: string; etat?: Record<string, unknown>; version?: string | null }) =>
    apiClient.patch<ProjetResume>(`/projets/${id}`, corps).then(r => r.data),
  archiver: (id: string) => apiClient.post<ProjetResume>(`/projets/${id}/archiver`).then(r => r.data),
  restaurer: (id: string) => apiClient.post<ProjetResume>(`/projets/${id}/restaurer`).then(r => r.data),
  dupliquer: (id: string) => apiClient.post<ProjetResume>(`/projets/${id}/dupliquer`).then(r => r.data),
  supprimer: (id: string, definitif = false) =>
    apiClient.delete<{ supprime: string }>(`/projets/${id}`, { params: { definitif } }).then(r => r.data),
  rattacher: (id: string, corps: { type: string; ref: string; libelle?: string }) =>
    apiClient.post(`/projets/${id}/resultats`, corps).then(r => r.data),
}

export const rapportsApi = {
  list: (limit = 100) =>
    apiClient.get<{ total: number; rapports: RapportResume[] }>('/rapports', { params: { limit } }).then(r => r.data),
  get: (id: string) =>
    apiClient.get<RapportDetail>(`/rapports/${id}`).then(r => r.data),
  // Suppression en lot : une sélection d'ids, ou tout l'historique (tout=true).
  removeMany: (ids: string[], tout = false) =>
    apiClient.post<{ supprimes: number }>('/rapports/delete', { ids, tout }).then(r => r.data),
}

// ─── Connecteurs cloud (Google Drive…) ─────────────────────────────────────────
export interface CompteConnecteur { id: string; type: string; libelle: string; identifiant?: string | null; chemin_base?: string | null }
export const connectorsApi = {
  comptes: () =>
    apiClient.get<{ comptes: CompteConnecteur[] }>('/connectors/comptes').then(r => r.data.comptes),
  // Démarre la connexion OAuth : renvoie l'URL de consentement Google à ouvrir.
  oauthStart: (libelle = 'Google Drive') =>
    apiClient.get<{ url: string; redirect_uri: string }>('/connectors/oauth/start', { params: { libelle } }).then(r => r.data),
  remove: (id: string) =>
    apiClient.delete(`/sources/${id}`).then(r => r.data),
  index: (id: string, chemin = '/') =>
    apiClient.post<{ job_id: string }>(`/connectors/${id}/index`, null, { params: { chemin } }).then(nouveauJob),
  // Teste la connexion d'un compte (auth + joignabilité) → pastille verte/rouge.
  test: (id: string) =>
    apiClientLong.post<{ ok: boolean }>(`/connectors/${id}/test`).then(r => r.data),
  // Crée un compte connecteur à identifiants (WebDAV, Synology…) — secret chiffré côté backend.
  createCredential: (body: {
    type: string; libelle: string; hote: string; identifiant: string; mot_de_passe: string; chemin_base?: string
  }) => apiClient.post<CompteConnecteur>('/connectors', body).then(r => r.data),
  // Appaire un compte reMarkable via son code à usage unique (my.remarkable.com/device/desktop).
  remarkablePair: (code: string, libelle = 'reMarkable') =>
    apiClientLong.post<CompteConnecteur>('/connectors/remarkable/pair', { code, libelle }).then(r => r.data),
}

export const exportApi = {
  toPdf: async (content: string, title: string, paysage = false): Promise<void> => {
    const response = await apiClientLong.post(
      '/export/pdf',
      { content, title, paysage },
      { responseType: 'blob' }
    )
    const url = URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `${title.replace(/\s+/g, '_')}.pdf`
    a.click()
    URL.revokeObjectURL(url)
  },

  toDocx: async (content: string, title: string): Promise<void> => {
    const response = await apiClientLong.post(
      '/export/docx',
      { content, title },
      { responseType: 'blob' }
    )
    const url = URL.createObjectURL(
      new Blob([response.data], {
        type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      })
    )
    const a = document.createElement('a')
    a.href = url
    a.download = `${title.replace(/\s+/g, '_')}.docx`
    a.click()
    URL.revokeObjectURL(url)
  },
}

// ─── Recherche ───────────────────────────────────────────────────────────────

// Étiquette de pertinence ABSOLUE — remplace le % à l'affichage, qui est relatif au lot
// (le meilleur résultat vaut toujours ~100 %, même quand tout le lot est hors-sujet).
export type Etiquette = 'elevee' | 'moyenne' | 'faible'

/** Ressource d'un Dossier trouvée par la recherche GED (plan GED-dossiers, lot 1). */
export interface RessourceTrouvee {
  type_resultat: 'ressource'
  id: string
  titre: string
  auteur: string | null
  type: string
  url: string | null
  note: string | null
  active: boolean
  dossier: { id: string; titre: string; slug: string }
  pertinence: number | null
  pertinent: boolean
  etiquette?: Etiquette
}

/** Plan GED-dossiers, lot 3 : propositions depuis un document ou un jalon. */
export interface Propositions {
  requete: string
  /** false : IA locale injoignable, proposé par les mots seulement. */
  par_le_sens: boolean
  ressources: RessourceTrouvee[]
  episodes: EpisodeTrouve[]
}

/** Épisode de podcast gardé, trouvé par la recherche GED (plan GED-dossiers, lot 2). */
export interface EpisodeTrouve {
  type_resultat: 'episode'
  id: string
  titre: string
  emission: string
  ressource_id: string
  dossier: { id: string; titre: string; slug: string }
  date_pub: string | null
  duree: number | null
  audio_url: string
  page_url: string | null
  pertinence: number | null
  pertinent: boolean
  etiquette?: Etiquette
}

export interface SearchResponse {
  query: string
  type: string
  total: number
  offset: number
  limit: number
  has_more: boolean
  nb_pertinents: number   // 0 → « Aucun document pertinent » (le reste est proposable)
  nb_masques: number
  seuils?: { haut: number; bas: number }
  /** « indisponible » : la recherche par le sens n'a PAS eu lieu (Ollama occupé ou arrêté). */
  moteur_semantique?: 'ok' | 'indisponible' | 'non_utilise'
  /** Mode sémantique sans moteur : les résultats viennent du texte seul. */
  repli_texte?: boolean
  /** Ressources des Dossiers, à côté des documents (page 1, sans filtre de fichier). */
  ressources?: RessourceTrouvee[]
  /** Épisodes de podcast gardés, même règle que les ressources. */
  episodes?: EpisodeTrouve[]
  resultats: Array<{
    type_resultat?: 'document'
    id: string
    nom: string
    extension: string
    type_groupe?: string   // catégorie large (PDF, Document, Image, Audio…) pour regrouper/filtrer
    taille_octets?: number
    statut: string
    chemin_copie?: string
    score: number
    pertinence?: number | null  // ③ pertinence ABSOLUE 0-100 (cosinus brut) — tranches GED
    pertinent?: boolean         // passe le gate absolu (cf. backend services/pertinence.py)
    etiquette?: Etiquette
    wiki_url?: string      // lien BookStack si le doc vient du wiki (carte spécifique « livre »)
    date_import: string
    infos?: InfosConnues | null
    metadonnees_ia: {
      categorie?: string
      tags: string[]
      resume?: string
      langue?: string
    }
  }>
}

export const searchApi = {
  search: (params: { q: string; type?: string; limit?: number; offset?: number; categorie?: string; extension?: string; annee?: number; lieu?: string; pays?: string }) =>
    apiClient.get<SearchResponse>('/search', { params }).then(r => r.data),

  getTags: () =>
    apiClient.get<{ total: number; tags: Array<{ tag: string; nb_documents: number }> }>('/search/tags').then(r => r.data),

  getCategories: () =>
    // `liste` = liste fermée + catégories des règles, proposée à la correction (B7).
    apiClient.get<{ total: number; categories: Array<{ categorie: string; nb_documents: number }>; liste?: string[] }>(
      '/search/categories'
    ).then(r => r.data),
}

// ─── Dossiers ────────────────────────────────────────────────────────────────

export const foldersApi = {
  list: () =>
    apiClient.get<{ dossiers: DossierSurveille[] }>('/folders').then(r => r.data),

  update: (id: string, data: Partial<DossierSurveille>) =>
    apiClient.put<DossierSurveille>(`/folders/${id}`, data).then(r => r.data),

  remove: (id: string, supprimerDocuments = false) =>
    apiClient.delete(`/folders/${id}`, { params: { supprimer_documents: supprimerDocuments } }).then(r => r.data),

  scan: (id: string) =>
    apiClient.post(`/folders/${id}/scan`).then(r => r.data),
}

// ─── Templates ───────────────────────────────────────────────────────────────

export const templatesApi = {
  list: () =>
    apiClient.get<{ templates: Template[] }>('/templates').then(r => r.data),

  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return apiClient.post<Template>('/templates', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data)
  },

  delete: (id: string) =>
    apiClient.delete(`/templates/${id}`).then(r => r.data),

  /** Le fichier du modèle tel qu'enregistré dans Matothèque — à ouvrir dans Excel / Word. */
  fichierUrl: (id: string) => `${import.meta.env.VITE_API_URL ?? ''}/api/templates/${id}/fichier`,

  /** Ce que le Tableau comparatif reconnaît dans un classeur (recalculé à chaque appel). */
  apercu: (id: string) =>
    apiClient.get<TemplateApercu>(`/templates/${id}/apercu`).then(r => r.data),

  /** Grille de forme inconnue : l'IA LOCALE en apprend la structure (mémorisée), puis l'aperçu à jour. */
  apprendre: (id: string) =>
    apiClientLong.post<TemplateApercu>(`/templates/${id}/apprendre`).then(r => r.data),
}

export interface TemplateApercu {
  type: 'grille' | 'liste' | 'colonnes' | 'inconnu'
  /** `ligne` : ligne du critère dans la grille (type « grille » seulement) — clé des corrections. */
  criteres: { nom: string; points: number | null; documents: string | null; ligne?: number }[]
  nb_candidats: number | null
  /** Échelle des notes de la grille (« Note sur 20 ») — type « grille » seulement. */
  note_max?: number
  /** Niveaux du barème lus dans le classeur (grille d'analyse seulement) — envoyés tels quels à l'IA. */
  bareme?: { note: number; libelle: string }[]
  message: string
  /** Structure apprise par l'IA locale (et non reconnue par les règles). */
  apprise?: boolean
}

/** Ce que l'utilisateur corrige dans la grille détectée, avant lancement (envoyé tel quel). */
export interface GrilleCorrection {
  criteres?: { ligne: number; nom?: string; points?: number | null; actif?: boolean }[]
  /** [] = retirer le barème lu. */
  bareme?: { note: number; libelle: string }[]
  note_max?: number
}

// ─── Prompts ─────────────────────────────────────────────────────────────────

/** Une version d'un prompt pré-enregistré (historique, A6). */
export interface PromptPresetVersion {
  version: number
  nom: string
  prompt_text: string
  description: string | null
  categorie: string | null
  modele_prefere: string | null
  auteur: string | null
  commentaire: string | null
  created_at: string | null
}

export const promptsApi = {
  list: () =>
    apiClient.get<{ prompts: PromptPreset[] }>('/prompts').then(r => r.data),

  create: (data: Omit<PromptPreset, 'id' | 'created_at'>) =>
    apiClient.post<PromptPreset>('/prompts', data).then(r => r.data),

  update: (id: string, data: Partial<PromptPreset>) =>
    apiClient.put<PromptPreset>(`/prompts/${id}`, data).then(r => r.data),

  delete: (id: string) =>
    apiClient.delete(`/prompts/${id}`).then(r => r.data),

  /** Historique d'un preset, le plus récent d'abord (A6). */
  versions: (id: string) =>
    apiClient.get<{ id: string; versions: PromptPresetVersion[] }>(`/prompts/${id}/versions`).then(r => r.data),

  /** Recopie une ancienne version en une NOUVELLE (rien d'écrasé). */
  restaurer: (id: string, version: number) =>
    apiClient.post<PromptPreset & { version: number }>(`/prompts/${id}/restaurer/${version}`).then(r => r.data),

  /** « Faire relire par l'IA » : proposition structurée + remarques (rien n'est enregistré). */
  relire: (request: { texte: string; mode?: string; model?: string }) =>
    apiClientLong.post<{ prompt: string; remarques: string[]; model: string }>('/prompts/relire', request)
      .then(r => r.data),
}

// ─── Consignes de base versionnées (documents de référence) ─────────────────

export type CleConsigne = 'reference_analyse' | 'reference_corrigee'

export interface ConsigneVersionInfo {
  version: number
  texte: string | null       // null = consigne d'origine (celle du code)
  origine: boolean
  commentaire: string | null
  created_at: string | null
}

export interface ConsigneDetail {
  cle: CleConsigne
  active: ConsigneVersionInfo | null
  versions: ConsigneVersionInfo[]
  origine_texte: string          // consigne d'origine (registre des prompts du backend)
  texte_actif: string            // version active, ou l'origine
  min_caracteres: number
  max_caracteres: number
  min_sections: number
  garde_fous?: string[]          // consignes communes à garder (refus à l'enregistrement sinon)
}

export const consignesApi = {
  get: (cle: CleConsigne) =>
    apiClient.get<ConsigneDetail>(`/consignes/${cle}`).then(r => r.data),
  /** Nouvelle version (jamais d'écrasement) ; `texte` null = revenir à l'origine. Garde-fou côté serveur (400). */
  enregistrer: (cle: CleConsigne, texte: string | null, commentaire?: string) =>
    apiClient.post<ConsigneVersionInfo>(`/consignes/${cle}`, { texte, commentaire }).then(r => r.data),
  /**
   * Prompt final assemblé par le serveur (A6) : consigne de base active (ou `corps` fourni) + critères
   * de notation + instructions complémentaires. Rien n'est enregistré.
   */
  rendu: (cle: CleConsigne, demande: { criteres: string[]; instructions?: string; corps?: string }) =>
    apiClient.post<{ cle: CleConsigne; texte: string; version: number }>(`/consignes/${cle}/rendu`, demande)
      .then(r => r.data),
}

// ─── Notifications (cloche de l'en-tête) ─────────────────────────────────────

export interface NotificationItem {
  id: string
  type: string
  titre: string
  contenu: string            // Markdown
  lu: boolean
  lien: string | null       // page de l'application à ouvrir (ex. /rangement?onglet=plan)
  periode_debut: string | null
  periode_fin: string | null
  created_at: string | null
}

/** Mes préférences d'alerte (étape 11 du rangement) — une ligne par personne. */
export interface PreferencesNotifications {
  alertes: { type: string; libelle: string; active: boolean }[]
  seuil_disque_pct: number
  seuil_croissance_pct: number
  seuil_croissance_gio: number
  silence_debut: string | null
  silence_fin: string | null
  /** Résumé quotidien par mail : heure d'envoi, null = éteint. */
  mail_heure?: number | null
  /** Motif du dernier envoi manqué. */
  mail_erreur?: string | null
  /** Adresse confirmée ; null = pas d'adresse, ou envoi non réglé par l'administrateur. */
  mail_adresse?: string | null
}

export interface PreferencesNotificationsMaj extends Omit<PreferencesNotifications, 'alertes' | 'mail_erreur' | 'mail_adresse'> {
  alertes: Record<string, boolean>
}

export const notificationsApi = {
  preferences: () =>
    apiClient.get<PreferencesNotifications>('/notifications/preferences').then(r => r.data),
  enregistrerPreferences: (p: PreferencesNotificationsMaj) =>
    apiClient.put<PreferencesNotifications>('/notifications/preferences', p).then(r => r.data),
  /** `sansLettres` : préférence « lettres d'info masquées » de Mes mails, pour les non-lus du ✉ (D9). */
  list: (sansLettres = false) =>
    apiClient.get<{ notifications: NotificationItem[]; non_lues: number; mails: CompteursMailsEntete | null }>(
      '/notifications', { params: sansLettres ? { sans_lettres: true } : undefined }).then(r => r.data),
  lire: (id: string) =>
    apiClient.post<NotificationItem>(`/notifications/${id}/lu`).then(r => r.data),
  toutLire: () => apiClient.post('/notifications/lu-tout').then(r => r.data),
  supprimer: (id: string) => apiClient.delete(`/notifications/${id}`).then(r => r.data),
  /** Bilan « idées d'évolution » à la demande (tâche durable). */
  genererIdees: () =>
    apiClient.post<{ job_id: string }>('/notifications/idees/generer').then(r => r.data),
}

// ─── Comparatif ──────────────────────────────────────────────────────────────

export interface CompareResponse {
  job_id: string
  statut: string
  nb_groupes: number
  colonnes: string[]
  criteres_auto: boolean
  stream_url: string
}

/** Formats de sortie du comparatif — choisis APRÈS génération (aucun appel IA re-déclenché). */
export type CompareFormat = 'xlsx' | 'pdf' | 'docx' | 'md'

/** Fiche points forts / faibles d'un candidat (null = l'IA ne l'a pas produite). */
export interface FicheCandidat {
  resume: string
  points_forts: string[]
  points_faibles: string[]
  vigilance: string[]
}

/** Total pondéré et rang d'un candidat — calculés par Matothèque, pas par l'IA (15/10/2026). */
export interface LigneClassement {
  nom: string
  total: number
  max: number
  pct: number
  rang: number
  notes_manquantes: number
  incomplet: boolean
}

export interface CompareResultat {
  job_id: string
  /** null : aucune note exploitable (comparatif sans notation). */
  classement?: { pondere: boolean; max: number; lignes: LigneClassement[] } | null
  colonnes: string[]
  groupes: {
    nom: string
    valeurs: Record<string, string>
    /** Absente des comparaisons antérieures au 11/10/2026 (fiches non demandées). */
    fiche?: FicheCandidat | null
    /** Part du texte des documents lue par l'IA (comparatif classique). */
    lu_pct?: number
    echec_ia?: boolean
    /** Cause lisible de l'échec (cause_echec_ia, 04/11/2026). */
    cause_echec?: string
    /** Grille d'analyse : avis + note par critère (clé = ligne de la grille). */
    evaluations?: Record<string, { avis: string; note: number | null }>
  }[]
  synthese: string | null
  markdown: string
  formats: CompareFormat[]
  /** Candidat recommandé par l'IA (page 1 des exports, 02/11/2026) ; absent des comparaisons antérieures. */
  recommandation?: RecommandationComparatif | null
}

export interface RecommandationComparatif {
  candidat: string
  pourquoi: string
  atouts: string[]
  vigilance: string[]
  alternative: string
}

export const compareApi = {
  start: (request: {
    groupes: { nom: string; document_ids: string[] }[]
    /** Facultatif — sans template ni colonnes, l'IA déduit les critères. */
    template_id?: string
    colonnes?: string[]
    model?: string
    instructions?: string
    synthese?: boolean
    /** Documents du marché (CCTP, règlement) : exigences confrontées à chaque offre. */
    documents_marche?: string[]
    /** Grille d'analyse corrigée avant lancement — absent : la grille telle que lue. */
    grille_correction?: GrilleCorrection
  }) => apiClientLong.post<CompareResponse>('/generate/compare', request).then(nouveauJob),

  /** Fait proposer par l'IA des critères de comparaison à partir de documents. */
  proposerCriteres: (request: { document_ids: string[]; instructions?: string; model?: string }) =>
    apiClientLong.post<{ colonnes: string[]; model: string }>('/generate/compare/criteres', request)
      .then(r => r.data),

  getResultat: (jobId: string) =>
    apiClient.get<CompareResultat>(`/generate/compare/resultat/${jobId}`).then(r => r.data),

  /** Répare une comparaison terminée (notes, critères en échec, fiches manquantes) — tâche durable. */
  reparer: (jobId: string) =>
    apiClient.post<{ job_id: string }>(`/generate/compare/reparer/${jobId}`).then(nouveauJob),

  getStreamUrl: (jobId: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/generate/compare/stream/${jobId}`
  },

  getDownloadUrl: (jobId: string, format: CompareFormat = 'xlsx') => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/generate/compare/download/${jobId}?format=${format}`
  },
}

// ─── Stats ───────────────────────────────────────────────────────────────────

export interface DocumentStats {
  total_documents: number
  par_statut: Record<string, number>
  taille_totale_octets: number
  categories: Array<{ categorie: string; nb_documents: number }>
}

export const statsApi = {
  getDocumentStats: () =>
    apiClient.get<DocumentStats>('/documents/stats').then(r => r.data),
}

// ─── Système ─────────────────────────────────────────────────────────────────

/**
 * `etat` : 'inconnu' n'existe que lu chez la passerelle AIGUILLEUR (injoignable, mesure périmée,
 * mot d'état non reconnu) — c'est du GRIS, jamais du rouge : ce n'est pas l'IA qui est en panne.
 */
export interface ServiceStatus {
  // 'geco' : l'IA locale est absente mais les demandes sont servies par IA GECO (bascule automatique ou bouton).
  url: string; ok: boolean; etat?: 'ok' | 'busy' | 'down' | 'inconnu' | 'geco'
  source?: 'ollama' | 'aiguilleur'; libelle?: string | null
}
export interface BookStackStatus extends ServiceStatus { configure?: boolean }
/** nature : http | delai | connexion | vide | inexploitable | non_json | autre */
export interface IAEchecNature { nature: string; code_http: number | null; nombre: number }
export interface IAEchecModele {
  modele: string; total: number; natures: IAEchecNature[]
  dernier: string | null; dernier_message: string | null; derniere_operation: string | null
}
export interface IAEchecsResume { heures: number; total: number; modeles: IAEchecModele[] }
export interface TranscriptionStatus extends ServiceStatus { configure?: boolean }
// Liste fermée des catégories (prompts A3, 18/11/2026).
export interface SimulationCategories {
  liste: string[]; fiches: number; fiches_changees: number; categories_changees: number
  manuelles_ignorees: number; deja_regroupees: number
  par_categorie: { categorie: string; fiches: number }[]
  exemples: { ancienne: string; nouvelle: string; fiches: number }[]
}
// Prompts système modifiables (Paramètres › Prompts, plan prompts A4-A5).
export interface PromptVersionIgnoree { version: number; raison: string }
export interface PromptSysteme {
  cle: string; usage: string; sortie: 'json' | 'texte'; description: string; variables: string[]
  nb_versions: number; version_active: number; modifie: boolean; ignoree: PromptVersionIgnoree | null
}
export interface PromptVersionSysteme {
  version: number; texte: string | null; origine: boolean; commentaire: string | null
  auteur: string | null; created_at: string | null
}
export interface PromptSystemeDetail {
  cle: string; usage: string; sortie: 'json' | 'texte'; description: string; variables: string[]
  origine: string; texte_actif: string; active: PromptVersionSysteme | null; versions: PromptVersionSysteme[]
  servie: { version: number; texte: string; pid: number; ignoree: PromptVersionIgnoree | null }
  longueur_min: number; longueur_max: number
  /** Consignes communes de l'origine, à garder : sinon l'enregistrement est refusé (19/11/2026). */
  garde_fous?: { nom: string; libelle: string }[]
}
export interface PromptEssai {
  cle: string; usage: string; model: string; reponse: string; duree_ms: number
  prompt_envoye: string; message: string | null
}
export interface PromptRelu {
  prompt: string; remarques: string[]; model: string; contrat_ok: boolean; erreurs: string[]; tronque: boolean
}
// Rattrapage de nuit (remplace n8n « réindexation », 18/11/2026) : réglages + dernier passage.
export interface RattrapageBilan { erreurs?: number; analyse_ia?: number; vecteurs?: number; total?: number; plafond?: number }
export interface RattrapageNuit {
  heure: string; plafond: number
  dernier: { date: string | null; statut: string; resultat: RattrapageBilan | null; erreur: string | null } | null
}
export interface ServicesStatus { tika: ServiceStatus; ollama: ServiceStatus; clamav?: ServiceStatus; bookstack?: BookStackStatus; transcription?: TranscriptionStatus }
export interface ModelInfo {
  role: string; resume: string; ecriture_fr: string; vitesse: string
  vram: string; verdict: string; taille_go: number; connu: boolean
  /** D'où vient le descriptif : catalogue écrit à la main · dérivé des faits · résumé par l'IA locale. */
  source?: 'catalogue' | 'auto' | 'ia'
}
export interface OllamaModel {
  name: string; size: number; digest?: string
  famille?: string | null; parametres?: string | null
  update?: boolean | null   // true = MAJ dispo, false = à jour, null = inconnu (compat)
  // Statut de vérification lisible : à jour · MAJ dispo · hors registre (import perso) · registre injoignable.
  update_statut?: 'a_jour' | 'maj_dispo' | 'absent' | 'injoignable'
  classe?: 'officiel' | 'uncensored'   // classification PERSISTÉE (registre/catalogue)
  info?: ModelInfo          // descriptif + évaluation (icône « i » + tableau comparatif)
  origine?: string          // « MATO » (Ollama) ; absent d'un ancien backend = MATO
  selectionnable?: boolean  // faux = affiché mais non utilisable (se fier à ce champ, pas à l'origine)
}
/** Modèle d'une IA externe (GECO), listé à part des modèles installés. */
export interface ModeleExterne {
  name: string; origine: string; selectionnable: boolean
  embedding?: boolean   // vrai = modèle d'embeddings : ni pour le chat, ni comme modèle GECO (masqué partout)
}
export type ExternesEtat = 'non_configure' | 'disponible' | 'injoignable'
export interface PullProgress { status: string; completed?: number; total?: number; error?: string }
export interface ConfigEntry { valeur: string; source: 'base' | 'env'; defini?: boolean }
/**
 * Antivirus. Trois populations à ne jamais confondre : `sain` (examiné, rien trouvé),
 * `non_scanne` (trop gros pour clamd ou clamd muet — INDEXÉ SANS ÊTRE EXAMINÉ), et
 * `inconnu` (indexé avant que l'application ne sache distinguer les deux, < v1.79.0).
 */
export interface AntivirusTableau {
  service: { actif: boolean; joignable: boolean; adresse: string | null }
  /** Limite INSTREAM de clamd : au-delà, il REFUSE de scanner, quel que soit l'état fiché. */
  limite: { octets: number; mo: number; documents_au_dessus: number; octets_au_dessus: number }
  total_documents: number
  repartition: Record<string, { documents: number; octets: number }>
  /** non_scanne + inconnu : le nombre de documents dont on ne peut rien affirmer. */
  a_examiner: number
  /**
   * Fichiers concernés, par état ACTIONNABLE (`infecte`, `non_scanne`, `desactive`).
   * `sain` n'y figure pas : lister 60 000 documents corrects n'apprend rien.
   * `detail` porte la signature ClamAV pour un fichier infecté.
   */
  apercus: Record<string, { id: string; nom: string; chemin: string; taille_octets: number; detail: string | null }[]>
}

export interface SystemConfig {
  tika_url: ConfigEntry; ollama_url: ConfigEntry; default_model: ConfigEntry
  ollama_direct_url?: ConfigEntry
  aiguilleur_url?: ConfigEntry
  modeles_externes_url?: ConfigEntry
  bookstack_url?: ConfigEntry; bookstack_token_id?: ConfigEntry; bookstack_token_secret?: ConfigEntry
  huggingface_token?: ConfigEntry; huggingface_user?: ConfigEntry; huggingface_password?: ConfigEntry
  gdrive_client_id?: ConfigEntry; gdrive_client_secret?: ConfigEntry
  dropbox_app_key?: ConfigEntry; dropbox_app_secret?: ConfigEntry
  transcription_url?: ConfigEntry; transcription_model?: ConfigEntry
  transcription_langue?: ConfigEntry; transcription_api_key?: ConfigEntry
  usage_models?: ConfigEntry
  admin_links?: ConfigEntry
  acronymes?: ConfigEntry
  search_cos_haut?: ConfigEntry; search_cos_bas?: ConfigEntry
  backup_auto_heures?: ConfigEntry; backup_retention?: ConfigEntry
  rapports_purge_jours?: ConfigEntry
  notif_idees_frequence?: ConfigEntry
  audit_retention_jours?: ConfigEntry
  rag_questions_retention_jours?: ConfigEntry
  rag_apprentissage?: ConfigEntry
  rag_fiches?: ConfigEntry
  concurrence_gpu?: ConfigEntry; concurrence_io?: ConfigEntry
  lots_ia_plage_debut?: ConfigEntry; lots_ia_plage_fin?: ConfigEntry
  prewarm_enabled?: ConfigEntry
  /** Traitement automatique des mails (étape 1) : mode, catégories ouvertes, seuil de confiance. */
  mail_auto_mode?: ConfigEntry; mail_auto_categories?: ConfigEntry; mail_auto_seuil?: ConfigEntry
  mail_archive_racine?: ConfigEntry
  /** Plan « écrire dans la boîte », étape 5 : interrupteurs des suites qui écrivent, catégories, purge de la corbeille. */
  mail_auto_ecrire_boite?: ConfigEntry; mail_auto_archiver?: ConfigEntry
  mail_auto_classer_categories?: ConfigEntry; mail_auto_archiver_categories?: ConfigEntry; mail_auto_corbeille_jours?: ConfigEntry
  parents_date_terme?: ConfigEntry   // AAAA-MM-JJ — ancre du rétroplanning « Devenir parent »
  // Fiche de l'utilisateur — au niveau de l'APPLICATION, pas d'un module : une adresse
  // sert à une distance, à un contrat, à un point sur une carte.
  profil_nom?: ConfigEntry
  profil_adresse?: ConfigEntry
  profil_code_postal?: ConfigEntry
  profil_ville?: ConfigEntry
  profil_email?: ConfigEntry
  profil_telephone?: ConfigEntry
  // Barème saisi et daté par l'utilisateur : rien n'est livré en dur, ces montants
  // changent chaque année. Absents = contrôles de plancher désactivés (et annoncés).
  bareme_smic_horaire?: ConfigEntry
  bareme_minimum_garanti?: ConfigEntry
  bareme_verifie_le?: ConfigEntry
  ha_url?: ConfigEntry; ha_token?: ConfigEntry   // Home Assistant (LAN) — diffusion
  plex_url?: ConfigEntry; plex_token?: ConfigEntry   // Plex (LAN) — titres des épisodes
  synology_photos_url?: ConfigEntry   // simple lien, montré près des photos
  // Authentification SSO (OpenID Connect) — secret masqué (`defini`), jamais relu
  oidc_issuer?: ConfigEntry; oidc_client_id?: ConfigEntry; oidc_client_secret?: ConfigEntry
  oidc_redirect_uri?: ConfigEntry; oidc_groupe_admin?: ConfigEntry; oidc_groupe_utilisateurs?: ConfigEntry; oidc_groupe_enfant?: ConfigEntry
  auth_session_inactivite_heures?: ConfigEntry; auth_session_max_jours?: ConfigEntry; auth_active?: ConfigEntry
  // Garde anti-SSRF : hôtes du LAN autorisés ; proxys dont X-Forwarded-For est cru (limite de connexion par IP)
  reseau_hotes_autorises?: ConfigEntry; proxys_confiance?: ConfigEntry
}
export interface ConfigUpdate {
  // Authentification SSO — secret vide = conserver ; auth_active "true"/"false" (contrôlé côté serveur)
  oidc_issuer?: string; oidc_client_id?: string; oidc_client_secret?: string
  oidc_redirect_uri?: string; oidc_groupe_admin?: string; oidc_groupe_utilisateurs?: string; oidc_groupe_enfant?: string
  auth_session_inactivite_heures?: string; auth_session_max_jours?: string; auth_active?: string
  reseau_hotes_autorises?: string; proxys_confiance?: string
  tika_url?: string; ollama_url?: string; default_model?: string
  ollama_direct_url?: string
  aiguilleur_url?: string   // passerelle lue par le seul voyant d'Ollama (vide = sonde directe)
  modeles_externes_url?: string   // liste des modèles GECO (lecture seule) ; vide = désactivée
  ia_destination?: string         // « local » | « geco » : bouton IA LOCAL / IA GECO (envoyer avec geco_modele)
  geco_modele?: string            // modèle GECO utilisé par « Auto » en mode GECO
  geco_bascule_auto?: string      // « true » | « false » : IA GECO automatique quand PC-GAME est arrêté
  bookstack_url?: string; bookstack_token_id?: string; bookstack_token_secret?: string
  huggingface_token?: string; huggingface_user?: string; huggingface_password?: string
  gdrive_client_id?: string; gdrive_client_secret?: string
  dropbox_app_key?: string; dropbox_app_secret?: string
  transcription_url?: string; transcription_model?: string
  transcription_langue?: string; transcription_api_key?: string
  usage_models?: string   // JSON {usage: modele}
  admin_links?: string    // JSON [{section, label, url}]
  acronymes?: string      // JSON [{sigle, definition}]
  search_cos_haut?: string; search_cos_bas?: string   // seuils cosinus 0-1
  backup_auto_heures?: string; backup_retention?: string   // sauvegarde auto
  rapports_purge_jours?: string   // purge auto de l'historique des rapports (0 = jamais)
  notif_idees_frequence?: string  // cloche : bilan « idées d'évolution » — mensuel | trimestriel | desactive
  audit_retention_jours?: string  // conservation du journal d'audit (0 = tout garder)
  rag_questions_retention_jours?: string  // journal des questions à l'IA (B2 ; 180 par défaut, 0 = tout garder)
  rag_apprentissage?: string  // « 1 » : le classement apprend des retours 👍/👎 (B4 ; éteint par défaut)
  rag_fiches?: string  // « 0 » : ne plus proposer les réponses validées (B5 ; allumé par défaut)
  concurrence_gpu?: string; concurrence_io?: string   // concurrence worker (GPU / I/O)
  rattrapage_nuit_heure?: string; rattrapage_nuit_plafond?: string   // rattrapage de nuit (plafond 0 = coupé)
  wiki_reindex_actif?: string; wiki_reindex_heure?: string          // réindexation automatique du wiki (03/12/2026)
  lots_ia_plage_debut?: string; lots_ia_plage_fin?: string   // plage des lots IA, « HH:MM » (vides = toujours)
  mail_auto_mode?: string; mail_auto_categories?: string; mail_auto_seuil?: string   // traitement automatique des mails
  mail_archive_racine?: string   // racine d'archivage des mails (.eml) dans la GED : smb://… ou dossier local
  mail_auto_ecrire_boite?: string; mail_auto_archiver?: string   // "1"/"0" — suites qui écrivent (étape 5)
  mail_auto_classer_categories?: string; mail_auto_archiver_categories?: string; mail_auto_corbeille_jours?: string
  prewarm_enabled?: string   // "1"/"0" — garder le modèle de rapport chaud en VRAM
  parents_date_terme?: string   // AAAA-MM-JJ — ancre du rétroplanning « Devenir parent »
  profil_nom?: string
  profil_adresse?: string
  profil_code_postal?: string
  profil_ville?: string
  profil_email?: string
  profil_telephone?: string
  bareme_smic_horaire?: string
  bareme_minimum_garanti?: string
  bareme_verifie_le?: string
  ha_url?: string; ha_token?: string   // Home Assistant : URL du LAN + jeton (chiffré)
  plex_url?: string; plex_token?: string   // Plex : URL du LAN + jeton X-Plex-Token (chiffré)
  synology_photos_url?: string
}
export interface AdminLink { section: string; label: string; url: string }
export type StatutLien = 'ok' | 'deplace' | 'mort' | 'injoignable'
export interface LienVerif { url: string; statut: StatutLien; code: number | null; url_finale?: string }

// ─── Sources (local / SMB) ────────────────────────────────────────────────────

export interface Source {
  id: string; libelle: string; type: 'local' | 'smb' | 'gdrive'
  chemin_base?: string | null; hote?: string | null; domaine?: string | null
  identifiant?: string | null; secret_defini: boolean; actif: boolean
  /** Synchro automatique : intervalle en minutes (null/0 = désactivée). */
  sync_intervalle_minutes?: number | null
  dernier_sync?: string | null
  /** Récap du dernier diff, une entrée par périmètre synchronisé. */
  dernier_sync_recap?: Record<string, SyncRecap> | null
  /** `rangement` : source réservée au Rangement (compte qui écrit) — la GED ne s'en sert jamais. */
  usage?: UsageSource
}
export type UsageSource = 'ged' | 'rangement'
export interface SyncRecap {
  nouveaux: number; modifies: number; absents: number; deplaces: number
  revenus: number; inchanges: number; traites: number; annule: boolean; date?: string
  /** Fichiers reconnus comme COPIES d'un contenu déjà indexé (ni téléchargés à nouveau, ni analysés). */
  copies?: number
  /** Fichiers à indexer qui ont ÉCHOUÉ (retentés à la synchro suivante). */
  echecs?: number
  /** Les premiers d'entre eux, nommés (le nombre, lui, est exact). */
  fichiers_en_echec?: string[]
  /** Sous-dossiers que le NAS a refusé d'ouvrir (droits du compte) : sautés, leurs documents laissés tels quels. */
  nb_dossiers_illisibles?: number
  dossiers_illisibles?: string[]
}
export interface SourceInput {
  libelle: string; type: 'local' | 'smb'
  chemin_base?: string; hote?: string; domaine?: string; identifiant?: string; secret?: string
  usage?: UsageSource
}
export interface BrowseEntry { nom: string; dossier: boolean; taille: number }

export interface SyncDossier {
  cle: string; partage: string | null; chemin: string
  chemin_arbre: string              // même chemin que le nœud des arbres de documents
  minutes: number | null            // réglage propre (null = suit la source)
  effectif_minutes: number          // intervalle réellement appliqué (0 = jamais)
  dernier: string | null; en_cours: boolean
}
export interface IndexedNode { chemin: string; nom: string; nb: number; enfants: IndexedNode[] }
export interface IndexedTree { racine: string; nb_documents: number; arbre: IndexedNode[] }

/** Un partage d'une source SMB, tel que Paramètres › Sources l'affiche (plan partages NAS, étape 6). */
export type ProfilPartage = 'complet' | 'sans_ia' | 'catalogue'

export interface PartageSource {
  partage: string
  suivi: boolean
  /** Libellé de l'AUTRE source du même NAS qui suit ce partage (un partage n'a qu'une source lectrice). */
  suivi_par: string | null
  /** null = NAS injoignable, on ne sait pas. */
  sur_nas: boolean | null
  fiches: number; volume: number; absentes: number; erreurs: number
  /** null = la fréquence de la source. */
  intervalle_minutes: number | null
  /** Profil de traitement (plan partages, étape 7) — vaut pour les fichiers qui ARRIVENT. */
  profil: ProfilPartage
  etat: 'ok' | 'injoignable'
  erreur: string | null; erreur_depuis: string | null
  dernier_sync: string | null
  recap: { nouveaux: number; modifies: number; deplaces: number; absents: number; revenus: number
           echecs: number; nb_dossiers_illisibles: number; date: string | null; perimetres: number } | null
  en_cours: number
}

export interface TableauPartages {
  nas_joignable: boolean
  erreur_nas: string | null
  intervalle_source: number | null
  partages: PartageSource[]
}

export const sourcesApi = {
  list: () => apiClient.get<{ sources: Source[] }>('/sources').then(r => r.data.sources),
  create: (s: SourceInput) => apiClient.post<Source>('/sources', s).then(r => r.data),
  update: (id: string, s: SourceInput) => apiClient.put<Source>(`/sources/${id}`, s).then(r => r.data),
  remove: (id: string) => apiClient.delete(`/sources/${id}`).then(r => r.data),
  test: (s: SourceInput) => apiClient.post<{ ok: boolean; erreur?: string; partages?: string[]; chemin?: string }>('/sources/test', s).then(r => r.data),
  shares: (id: string) => apiClient.get<{ partages: string[] }>(`/sources/${id}/shares`).then(r => r.data.partages),
  browse: (id: string, chemin = '/', partage?: string) =>
    apiClient.get<{ entries: BrowseEntry[] }>(`/sources/${id}/browse`, { params: { chemin, partage } }).then(r => r.data.entries),
  index: (id: string, chemin: string, partage?: string) =>
    apiClient.post<{ message: string }>(`/sources/${id}/index`, { chemin, partage, recursive: true }).then(nouveauJob),
  // Re-scanne les dossiers déjà indexés de la source (rattrape les nouveautés, idempotent).
  reindex: (id: string) =>
    apiClient.post<{ job_ids: string[]; nb: number; message: string }>(`/sources/${id}/reindex`).then(nouveauJob),
  // Synchro INCRÉMENTALE : ne traite que les écarts (nouveaux/modifiés/déplacés/disparus).
  // Sans changement, aucun fichier n'est téléchargé et l'IA n'est pas sollicitée.
  sync: (id: string) =>
    apiClient.post<{ job_ids: string[]; nb: number; message: string }>(`/sources/${id}/sync`).then(nouveauJob),
  // UN seul dossier, désigné par son chemin dans l'arbre des documents (clic droit de « Parcourir »).
  lancerDossier: (chemin: string, action: 'sync' | 'index') =>
    apiClient.post<{ job_id: string; deja_en_cours: boolean; message: string }>(
      '/sources/perimetre', { chemin, action }
    ).then(r => r.data),
  // Tous les dossiers surveillés, en chemins d'arbre — pour le repère visuel des explorateurs.
  dossiersSurveilles: () =>
    apiClient.get<{ dossiers: Array<{ chemin: string; minutes: number; source: string }> }>(
      '/sources/dossiers-surveilles'
    ).then(r => r.data.dossiers),
  // Surveillance DOSSIER PAR DOSSIER : `minutes` null = suit la source, 0 = jamais.
  syncDossiers: (id: string) =>
    apiClient.get<{ defaut_minutes: number; dossiers: SyncDossier[] }>(`/sources/${id}/sync-dossiers`).then(r => r.data),
  reglerSyncDossier: (id: string, cle: string, minutes: number | null) =>
    apiClient.patch<{ cle: string; minutes: number | null }>(`/sources/${id}/sync-dossiers`, { cle, minutes }).then(r => r.data),
  // Règle la synchro AUTOMATIQUE (intervalle en minutes ; 0 = désactivée).
  setSyncConfig: (id: string, intervalle_minutes: number | null) =>
    apiClient.patch<Source>(`/sources/${id}/sync-config`, { intervalle_minutes }).then(r => r.data),
  // Documents 'absent' (disparus du NAS) d'une source, et purge de l'index (ne touche aux fichiers).
  absents: (id: string) =>
    apiClient.get<{ total: number; documents: Array<{ id: string; nom: string; chemin: string; date: string | null }> }>(`/sources/${id}/absents`).then(r => r.data),
  // Plan partages NAS, étape 6 : un bloc par partage.
  partages: (id: string) => apiClient.get<TableauPartages>(`/sources/${id}/partages`).then(r => r.data),
  reglerPartage: (id: string, partage: string,
                  reglage: { suivi?: boolean; intervalle_minutes?: number | null; profil?: ProfilPartage }) =>
    apiClient.patch<{ partage: string; suivi: boolean; intervalle_minutes: number | null; profil: ProfilPartage }>(
      `/sources/${id}/partages`, { partage, ...reglage }).then(r => r.data),
  syncPartage: (id: string, partage: string) =>
    apiClient.post<{ job_ids: string[]; nb: number; message: string }>(`/sources/${id}/partages/sync`, { partage }).then(r => r.data),
  purgeAbsents: (id: string, ids: string[], tout = false) =>
    apiClient.post<{ retires: number }>(`/sources/${id}/purge-absents`, { ids, tout }).then(r => r.data),
  indexed: (id: string) =>
    apiClientLong.get<IndexedTree>(`/sources/${id}/indexed`).then(r => r.data),
  deindex: (id: string, chemins: string[]) =>
    apiClient.post<{ retires: number }>(`/sources/${id}/deindex`, { chemins }).then(r => r.data),
  progression: (id: string) =>
    apiClient.get<ProgressionSource>(
      `/sources/${id}/progression`
    ).then(r => r.data),
}

/** Avancement de l'indexation d'une source. Pendant un parcours SMB, l'indexation commence
 *  avant la fin de l'énumération : `trouves` / `traites_en_parcours` disent où on en est. */
export interface ProgressionSource {
  en_cours: boolean
  phase: string
  total: number
  fait: number
  trouves?: number
  traites_en_parcours?: number
}

// ─── Assistant (constitution de dossier) ──────────────────────────────────────

export interface PieceProposee {
  libelle: string
  // Le backend écarte déjà les documents hors-sujet (gate de pertinence) : une pièce peut
  // donc légitimement ressortir sans aucun document.
  documents: Array<{
    id: string; nom: string; extension: string; categorie?: string | null
    score: number; etiquette?: Etiquette
  }>
}

// Q&R « Poser une question » (E8) : réponse textuelle ancrée + documents justificatifs.
export type Confiance = 'Élevée' | 'Moyenne' | 'Faible'
export interface QADocument {
  id: string; nom: string; extension: string
  categorie?: string | null; employeur?: string | null; periode?: string | null
  score?: number | null; pertinence?: number | null   // pertinence 0-100 (cosinus absolu)
}
export interface QAReponse {
  question: string
  intent: { intent: string; personnes: string[]; organisations: string[]; type_piece: string[] }
  reponse: string            // vide si aucun fait ancré → voir `approchant`
  confiance: Confiance
  documents: QADocument[]
  approchant: boolean        // true → réponse vide, `documents` = candidats approchants (repli honnête)
  journal_id?: string | null // ligne du journal des questions (plan RAG, B2) ; null si le journal était indisponible
  fiche?: FicheReponse | null // réponse déjà validée pour une question proche (B5), proposée en tête
}

/** Réponse validée (👍 ou corrigée) dont les sources n'ont pas changé — proposée pour une question proche (B5). */
export interface FicheReponse {
  question_id: string; question: string; reponse: string; corrigee: boolean; date: string | null
  sources: { id: string; nom: string | null }[]; proximite: number
}
/** Ce qu'en dit le chat (en-tête `X-Rag-Fiche`) : l'IA a reçu le texte, l'écran l'annonce. */
export interface FicheIndice { question_id: string; date: string | null; corrigee: boolean; sources: string[] }

// ─── Journal des questions posées à l'IA (plan RAG, B2) ─────────────────────────
// Chacun voit et efface les siennes ; l'administrateur, avec `tous`, celles de tout le monde.
export type OrigineQuestion = 'chat' | 'question' | 'rag_applis'
export interface QuestionJournal {
  id: string; created_at: string | null; origine: OrigineQuestion; auteur: string | null
  question: string; statut: 'en_cours' | 'ok' | 'erreur' | 'interrompue'
  modele: string | null; nb_sources: number; duree_ms: number | null
  avis: AvisRag | null; corrigee: boolean   // retour de l'auteur (B3)
}
export interface QuestionJournalDetail extends QuestionJournal {
  reglages: Record<string, unknown>
  sources: { id: string | null; nom: string; passages: number[] }[]
  prompts: { cle: string; version: number }[]
  reponse: string | null
  retour: RetourReponse | null
  peut_juger: boolean   // seule la personne qui a posé la question juge sa réponse
  /** Fiche réponse de cette question (B5) : active, périmée (une source a changé) ou aucune. */
  fiche?: { etat: 'active' | 'perimee' | 'aucune'; raison: string | null }
}

// Retours sur une réponse (plan RAG, B3) : un clic, jamais obligatoire. Chaque champ s'envoie seul ;
// `null` retire (une source à `null` n'est plus jugée).
export type AvisRag = 'utile' | 'inutile'
export type JugementSource = 'pertinent' | 'hors_sujet'
export interface RetourReponse {
  avis: AvisRag | null
  correction: string | null
  sources: Record<string, JugementSource>
  updated_at?: string | null
}
export type RetourPatch = {
  avis?: AvisRag | null; correction?: string | null; sources?: Record<string, JugementSource | null>
}
export type FiltreAvis = 'utile' | 'inutile' | 'corrigee' | 'avec' | 'sans'

export const journalQuestionsApi = {
  lister: (params?: { tous?: boolean; origine?: OrigineQuestion; avis?: FiltreAvis; limit?: number; offset?: number }) =>
    apiClient.get<{
      total: number; retention_jours: number; questions: QuestionJournal[]
      retours: { utile: number; inutile: number; corrigees: number }
      /** Apprentissage du classement (B4) : réglage, questions dont des sources sont jugées, vecteurs prêts. */
      apprentissage?: { actif: boolean; questions_jugees: number; vectorisees: number }
      /** Réponses validées proposées pour une question proche (B5) : réglage et nombre de fiches. */
      fiches?: { actif: boolean; nombre: number }
    }>('/journal-questions', { params }).then(r => r.data),
  detail: (id: string) => apiClient.get<QuestionJournalDetail>(`/journal-questions/${id}`).then(r => r.data),
  juger: (id: string, patch: RetourPatch) =>
    apiClient.put<{ retour: RetourReponse | null }>(`/journal-questions/${id}/retour`, patch).then(r => r.data.retour),
  effacer: (id: string) => apiClient.delete<{ supprimees: number }>(`/journal-questions/${id}`).then(r => r.data),
  effacerTout: (tous = false) =>
    apiClient.delete<{ supprimees: number }>('/journal-questions', { params: { tous } }).then(r => r.data),
}

export const assistantApi = {
  // Déduit les pièces attendues d'un besoin + propose les fichiers (LLM + recherche → lent)
  pieces: (besoin: string, model?: string) =>
    apiClientLong.post<{ besoin: string; pieces: PieceProposee[] }>(
      '/assistant/pieces', { besoin, model }
    ).then(r => r.data),
  // Entrée « depuis une liste » : les pièces sont données (une par ligne), aucune IA ; une recherche par pièce
  liste: (pieces: string[]) =>
    apiClientLong.post<{ besoin: string; pieces: PieceProposee[] }>('/assistant/liste', { pieces }).then(r => r.data),
  // Répond à une question NL par une réponse ancrée + documents (plusieurs appels LLM → lent)
  question: (question: string, model?: string) =>
    apiClientLong.post<QAReponse>('/assistant/question', { question, model }).then(r => r.data),
}

// Dialogue LIBRE avec l'IA (aide à la rédaction, questions…). La GED n'y est consultée que selon le
// mode : 'auto' (si la question porte sur les documents), 'toujours', 'jamais'.
export type GedMode = 'auto' | 'toujours' | 'jamais'
export type GedSource = { id: string | null; nom: string }
export type ChatMessage = {
  role: 'system' | 'user' | 'assistant'; content: string
  gedSources?: GedSource[]   // documents sur lesquels la réponse s'appuie (côté client, jamais renvoyé)
  erreurIaLocale?: boolean   // l'échec vient de l'IA LOCALE (pose la proposition « passer sur IA GECO ») ; jamais persisté ni envoyé
  journalId?: string         // ligne du journal des questions (B2) → point d'accroche du retour 👍/👎 (B3)
  retour?: RetourReponse | null   // retour donné sur cette réponse (gardé avec la conversation)
  fiche?: FicheIndice             // réponse déjà validée pour une question proche, donnée à l'IA (B5)
}
export type ChatMeta = { gedUtilise: boolean; sources: GedSource[]; journalId?: string; fiche?: FicheIndice }

/**
 * Lit les en-têtes `X-Ged-Utilise` ("1"|"0") et `X-Ged-Sources` (JSON → percent-encoding, cf.
 * backend `_entetes_ged`). Tolérant : en-tête absent ou illisible → GED non utilisée.
 */
export function lireEntetesGed(headers: Pick<Headers, 'get'>): ChatMeta {
  const utilise = headers.get('X-Ged-Utilise') === '1'
  let sources: GedSource[] = []
  const brut = headers.get('X-Ged-Sources')
  if (utilise && brut) {
    try {
      const data: unknown = JSON.parse(decodeURIComponent(brut))
      if (Array.isArray(data)) {
        sources = data
          .filter((x): x is { id?: unknown; nom: string } => !!x && typeof (x as { nom?: unknown }).nom === 'string')
          .map(x => ({ id: typeof x.id === 'string' ? x.id : null, nom: x.nom }))
      }
    } catch { /* en-tête corrompu : on n'affiche simplement pas de sources */ }
  }
  // `X-Rag-Question` : présent dès que la question est journalisée (GED Auto ou Toujours), même sans source.
  const journalId = headers.get('X-Rag-Question') || undefined
  // `X-Rag-Fiche` (B5) : réponse déjà validée pour une question proche — même encodage que X-Ged-Sources.
  let fiche: FicheIndice | undefined
  const brutFiche = headers.get('X-Rag-Fiche')
  if (brutFiche) {
    try {
      const f = JSON.parse(decodeURIComponent(brutFiche)) as Partial<FicheIndice>
      if (f && typeof f.question_id === 'string') {
        fiche = { question_id: f.question_id, date: typeof f.date === 'string' ? f.date : null,
          corrigee: f.corrigee === true, sources: Array.isArray(f.sources) ? f.sources.filter(n => typeof n === 'string') : [] }
      }
    } catch { /* en-tête corrompu : pas d'annonce */ }
  }
  return { gedUtilise: utilise && sources.length > 0, sources, ...(journalId ? { journalId } : {}),
    ...(fiche ? { fiche } : {}) }
}

/** Réponse non-OK du serveur au chat : le message est celui du serveur (`detail`), affichable tel quel. */
export class ChatRefus extends Error {
  constructor(message: string) { super(message); this.name = 'ChatRefus' }
}

export const chatApi = {
  // Streaming : appelle `onChunk` au fil de l'eau, renvoie la réponse complète. `model` vide = défaut
  // Paramètres. `ged` : un GedMode (envoyé en `ged_mode`) ou un booléen hérité (`use_ged`, false =
  // jamais). `onMeta` est appelé UNE fois, dès les en-têtes, avec les sources GED utilisées.
  // `consigneSysteme` : clé d'une consigne système du registre backend (ex. 'internet.formulation'),
  // placée par le serveur en tête des messages — aucun texte de consigne ne part du navigateur (A6).
  stream: async (
    messages: ChatMessage[], model: string | undefined, ged: GedMode | boolean,
    onChunk: (t: string) => void, signal?: AbortSignal, onMeta?: (m: ChatMeta) => void,
    consigneSysteme?: string,
  ): Promise<string> => {
    const base = import.meta.env.VITE_API_URL ?? ''
    const choixGed = typeof ged === 'boolean' ? { use_ged: ged } : { ged_mode: ged }
    const res = await fetch(`${base}/api/generate/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // On n'envoie que role/content : `gedSources` est une donnée d'affichage locale.
      body: JSON.stringify({
        messages: messages.map(m => ({ role: m.role, content: m.content })),
        model: model || undefined, ...choixGed,
        ...(consigneSysteme ? { consigne_systeme: consigneSysteme } : {}),
      }),
      signal,
    })
    if (!res.ok || !res.body) {
      // Le refus du serveur (ex. 400 « modèle non installé / GECO ») porte son message dans `detail` :
      // on le garde pour l'afficher, repli sur l'ancien texte si le corps n'est pas du JSON exploitable.
      let detail = ''
      try {
        const corps = await res.json()
        if (typeof corps?.detail === 'string') detail = corps.detail
      } catch { /* corps vide ou non JSON */ }
      // Sans message du serveur (502 du proxy, 500…), ce n'est pas un refus : erreur ordinaire,
      // que l'écran rend par « IA injoignable » et non par un code HTTP brut.
      if (detail) throw new ChatRefus(detail)
      throw new Error(`chat HTTP ${res.status}`)
    }
    onMeta?.(lireEntetesGed(res.headers))
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let full = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      const chunk = decoder.decode(value, { stream: true })
      if (chunk) { full += chunk; onChunk(chunk) }
    }
    return full
  },
}

// ─── Présentations (diaporama IA) ─────────────────────────────────────────────

export interface Slide { titre: string; points: string[]; document_id?: string | null }
// Document source d'une présentation ; « illustrable » = PDF (1re page) ou photo
export interface DocumentPresentation { id: string; nom: string; extension: string; illustrable: boolean }
export interface Presentation {
  id: string; titre: string; theme?: string | null
  slides: Slide[]; modele_utilise?: string | null; created_at?: string
  documents?: DocumentPresentation[]
}

export const presentationsApi = {
  // Génération IA = tâche durable → renvoie un job_id à suivre (jobsApi/suivreJob)
  creer: (document_ids: string[], consigne?: string, model?: string) =>
    apiClient.post<{ job_id: string; statut: string }>('/presentations', { document_ids, consigne, model }).then(r => r.data),

  get: (id: string) =>
    apiClient.get<Presentation>(`/presentations/${id}`).then(r => r.data),

  // Édition dans la visionneuse : la liste COMPLÈTE des diapos dans l'ordre voulu (+ titre, thème)
  modifier: (id: string, corps: { titre?: string; theme?: string | null; slides: Slide[] }) =>
    apiClient.put<Presentation>(`/presentations/${id}`, corps).then(r => r.data),

  pptxUrl: (id: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/presentations/${id}/pptx`
  },

  // PNG d'un document source (rendu côté serveur, mis en cache) : visionneuse et éditeur
  illustrationUrl: (id: string, documentId: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/presentations/${id}/illustrations/${documentId}`
  },
}

// ─── Corbeille (déplacer vers « À supprimer » + restaurer) ────────────────────

export const corbeilleApi = {
  // Déplace le fichier vers la corbeille du NAS + retire de l'index (SMB peut être lent)
  envoyer: (documentId: string) =>
    apiClientLong.post<{ corbeille_id: string; nom: string; chemin_corbeille: string }>(
      `/corbeille/envoyer/${documentId}`
    ).then(r => r.data),

  // Annule : remet le fichier à sa place + ré-indexe
  restaurer: (corbeilleId: string) =>
    apiClientLong.post<{ nom: string; chemin_origine: string }>(
      `/corbeille/${corbeilleId}/restaurer`
    ).then(r => r.data),
}

// ─── BookStack (publication wiki) ─────────────────────────────────────────────

export interface BookStackBook { id: number; name: string; slug?: string }
export interface BookStackChapter { id: number; name: string; book_id?: number }
export interface BookStackShelf { id: number; name: string; slug?: string }
export interface BookStackTargets { books: BookStackBook[]; chapters: BookStackChapter[]; shelves: BookStackShelf[] }
export interface PublishResult { success: boolean; page_id: number; page_url: string; titre: string; shelf_id?: number | null
  /** Document déjà publié : sa page a été mise à jour (`mise_a_jour`) ou une page créée (`creee`). */
  mode?: 'creee' | 'mise_a_jour' }

/** La page du wiki déjà publiée pour un document de la GED. */
export interface PublicationWiki { page_id: number; page_url: string; titre: string; publie_le: string | null; publie_par: string | null }

export interface PublishInput {
  titre: string
  markdown?: string
  document_id?: string
  book_id?: number
  chapter_id?: number
  /** Nom d'un livre à créer à la volée (idempotent côté backend) */
  new_book?: string
  /** Nom d'un chapitre à créer (rattaché à book_id ou new_book) */
  new_chapter?: string
  /** Étagère existante où ranger le livre (optionnel) */
  shelf_id?: number
  /** Nom d'une étagère à créer (optionnel) */
  new_shelf?: string
  /** Document déjà publié : créer une seconde page au lieu de mettre à jour la sienne. */
  nouvelle_page?: boolean
  /** Mettre en forme selon le « Modèle de tuto » du wiki (titre, Prérequis, sections numérotées…). */
  gabarit_tuto?: boolean
}

export interface SuggestInput {
  markdown?: string
  document_id?: string
}

export interface BookStackSuggestion {
  titre: string
  book_id: number | null
  book_name: string | null
  nouveau_livre: string | null
  chapitre: string | null
  raison: string | null
}

export const bookstackApi = {
  // Livres + chapitres où publier (nécessite BookStack configuré)
  targets: () =>
    apiClient.get<BookStackTargets>('/bookstack/targets').then(r => r.data),

  // Crée une page (tuto) dans le wiki
  publish: (input: PublishInput) =>
    apiClientLong.post<PublishResult>('/bookstack/publish', input).then(r => r.data),

  // Propose un titre + emplacement par rapprochement thématique (LLM)
  suggest: (input: SuggestInput) =>
    apiClientLong.post<BookStackSuggestion>('/bookstack/suggest', input).then(r => r.data),

  /** Les pages qui portent déjà ce titre (casse et espaces ignorés) : on avertit, on ne bloque pas. */
  /** La page déjà publiée pour ce document, ou null : la fenêtre propose alors de la mettre à jour. */
  publication: (documentId: string) =>
    apiClient.get<{ publication: PublicationWiki | null }>('/bookstack/publication', { params: { document_id: documentId } })
      .then(r => r.data.publication),

  titreExiste: (titre: string) =>
    apiClient.get<VerificationTitre>('/bookstack/titre-existe', { params: { titre } }).then(r => r.data),
}

// ─── Passerelle de publication (projets & jetons entrants) ────────────────────

export interface PasserelleProjet {
  nom: string
  livres_autorises: string[]
  actif: boolean
  created_at: string | null
  last_used_at: string | null
}
/** Réponse de création/rotation : le jeton en clair n'est renvoyé QU'UNE seule fois. */
export interface PasserelleJeton extends Partial<PasserelleProjet> {
  nom: string
  jeton: string
  avertissement: string
}

export const passerelleApi = {
  // Liste les projets publieurs (jamais le hash du jeton)
  projets: () =>
    apiClient.get<{ projets: PasserelleProjet[] }>('/passerelle/projets').then(r => r.data.projets),
  // Crée un projet + génère son jeton (montré 1×)
  creer: (nom: string, livres_autorises: string[]) =>
    apiClient.post<PasserelleJeton>('/passerelle/projets', { nom, livres_autorises }).then(r => r.data),
  // Rotation du jeton (l'ancien cesse immédiatement)
  regenerer: (nom: string) =>
    apiClient.post<PasserelleJeton>(`/passerelle/projets/${encodeURIComponent(nom)}/regenerer`).then(r => r.data),
  // (Dés)activer / modifier la liste blanche des livres
  modifier: (nom: string, patch: { actif?: boolean; livres_autorises?: string[] }) =>
    apiClient.patch<PasserelleProjet>(`/passerelle/projets/${encodeURIComponent(nom)}`, patch).then(r => r.data),
  // Relève tout de suite les docs déposées par le cockpit dans [GED]/Docs-applications (sinon : 15 min)
  releverDocsCockpit: () =>
    apiClient.post<{ job_id: string | null; statut: 'demarre' | 'deja_en_cours' }>('/passerelle/docs-cockpit/relever')
      .then(r => r.data),
}

// ─── Diagnostic IA (analyse locale de l'installation Ollama) ─────────────────

export type NiveauConstat = 'critique' | 'important' | 'conseil' | 'info'

export interface ConstatIA {
  niveau: NiveauConstat
  titre: string
  detail: string
  action: string
  modele: string
}

export interface ModeleDiagnostic {
  nom: string
  taille_go: number
  parametres: string
  quantisation: string
  architecture: string
  moe: boolean
  experts: number
  experts_actifs: number
  contexte_max: number
  capacites: string[]
  projecteur: boolean
  template_ok: boolean
  analyse_complete: boolean
}

export interface ModeleCharge {
  nom: string
  taille_go: number
  part_gpu: number
  contexte: number
  permanent: boolean
}

export interface DiagnosticIA {
  ollama_version: string
  modeles: ModeleDiagnostic[]
  charges: ModeleCharge[]
  erreurs: string[]
  vram_go: number
  ram_go: number | null
  usages: Record<string, string>
  constats: ConstatIA[]
  prompt_internet: string
  prompt_local: { systeme: string; utilisateur: string }
}

export interface EtatMusique {
  configure: boolean; joignable: boolean; pret: boolean
  vram_libre_go: number | null; vram_totale_go: number | null; seuil_go: number
  /** Tâches de Matothèque qui occupent la carte (IA, embeddings) au moment de la lecture. */
  taches_matotheque?: number
  /** Modèles d'IA chargés sur la carte (d'après Ollama) : ce qui l'occupe. */
  modeles?: { nom: string; go: number }[]
}

// « Créer une musique ! » : ACE-Step dans le ComfyUI de PC-GAME, en tâche durable.
export const musiqueApi = {
  etat: () => apiClient.get<EtatMusique>('/musique/etat').then(r => r.data),
  preparer: (corps: { style: string; paroles: string; langue: string }) =>
    apiClientLong.post<{ tags: string; bpm: number; keyscale: string; paroles: string }>('/musique/preparer', corps).then(r => r.data),
  creer: (corps: { style: string; paroles: string; duree: number; langue: string; forcer?: boolean; bpm?: number; keyscale?: string }) =>
    apiClient.post<{ job_id: string }>('/musique', corps).then(r => r.data),
  fichierUrl: (jobId: string) => `${import.meta.env.VITE_API_URL ?? ''}/api/musique/${jobId}/fichier`,
}

export interface EtatVideo {
  configure: boolean; joignable: boolean
  /** Carte ENTIÈREMENT libre : la vidéo ne partage pas la carte (pas de dépassement possible). */
  pret: boolean
  /** Ce qui occupe la carte : modèles d'Ollama chargés, Voxtral éveillé. */
  occupants: string[]
  /** Le proxy Voxtral RÉPOND (sondé à chaque lecture) : la dictée est possible. */
  dictee: boolean
}

// « Créer une vidéo ! » : un dessin scanné animé par Wan 2.2 dans le ComfyUI de PC-GAME.
export const videoApi = {
  etat: () => apiClient.get<EtatVideo>('/video/etat').then(r => r.data),
  creer: (image: File, scenario: string, prompt: string) => {
    const corps = new FormData()
    corps.append('image', image)
    corps.append('scenario', scenario)
    corps.append('prompt', prompt)
    return apiClientLong.post<{ job_id: string; orientation: 'portrait' | 'paysage' }>('/video', corps).then(r => r.data)
  },
  // Dictée transcrite par Voxtral (100 % local) ; client long : le modèle peut devoir se réveiller.
  dictee: (audio: Blob) => {
    const corps = new FormData()
    corps.append('audio', audio, 'dictee.webm')
    return apiClientLong.post<{ texte: string }>('/video/dictee', corps).then(r => r.data)
  },
  fichierUrl: (jobId: string) => `${import.meta.env.VITE_API_URL ?? ''}/api/video/${jobId}/fichier`,
}

/** Une sauvegarde de la base ; `chiffree` = protégée par la phrase (format MATOSAV1). */
export interface Sauvegarde { fichier: string; taille_octets: number; date: string; dossier?: string; chiffree?: boolean }
/** État de la phrase de protection des sauvegardes (aucune clé n'est renvoyée). */
export interface ProtectionSauvegardes { phrase_definie: boolean; chiffrement_actif: boolean; phrase_min: number }

/** Une version du CHANGELOG (écran « Nouveautés »). */
export interface NoteVersion { version: string; date: string | null; titre: string | null; contenu: string }
export interface PageNouveautes { total: number; versions: NoteVersion[] }

export const systemApi = {
  /**
   * Analyse de l'installation IA. **100 % local** : le backend n'interroge que l'API d'Ollama.
   * VRAM et RAM sont saisies par l'utilisateur (Ollama ne les expose pas). Client long : un
   * `/api/show` par modèle, derrière un proxy, dépasse parfois 30 s au premier appel.
   */
  diagnosticIA: (materiel: { vram_go: number; ram_go?: number; gpu?: string }) =>
    apiClientLong.get<DiagnosticIA>('/system/diagnostic-ia', { params: materiel }).then(r => r.data),

  // Version applicative (source de vérité = fichier VERSION côté backend)
  version: () =>
    apiClient.get<{ name: string; version: string }>('/version').then(r => r.data),

  // Écran « Nouveautés » : le CHANGELOG, version par version (le plus récent d'abord)
  nouveautes: (depart = 0, limite = 10) =>
    apiClient.get<PageNouveautes>('/system/nouveautes', { params: { depart, limite } }).then(r => r.data),

  // Statut live des services (via backend → fiable derrière le proxy)
  services: () =>
    apiClient.get<ServicesStatus>('/system/services').then(r => r.data),

  rattrapageNuit: () =>
    apiClient.get<RattrapageNuit>('/system/rattrapage-nuit').then(r => r.data),

  // Le modèle d'un usage est-il chargé en mémoire (génération instantanée) ou à froid ?
  modelStatus: (usage = 'rapport') =>
    apiClient.get<{ usage: string; modele: string; charge: boolean }>('/system/model-status', { params: { usage } }).then(r => r.data),
  // Pré-charge le modèle (« Préparer ») pour éviter l'attente de chargement à la génération.
  warmModel: (usage = 'rapport') =>
    apiClientLong.post<{ usage: string; modele: string; ok: boolean; charge: boolean; duree_ms: number }>('/system/warm-model', null, { params: { usage } }).then(r => r.data),

  // Pause / reprise de l'IA (le worker cesse de réclamer les tâches Ollama → libère le GPU).
  iaStatus: () =>
    apiClient.get<{ pause: boolean; en_cours: number; hors_plage?: boolean; plage?: { debut: string; fin: string } | null }>(
      '/system/ia/status').then(r => r.data),
  /** Appels IA en échec par modèle — ce que le repli « même famille » absorbait en silence. */
  iaEchecs: (heures = 24) =>
    apiClient.get<IAEchecsResume>('/system/ia/echecs', { params: { heures } }).then(r => r.data),
  /** Bouton IA LOCAL / IA GECO : lisible par tout utilisateur connecté (alimente le bandeau). */
  iaDestination: () =>
    apiClient.get<{ destination: string; geco_modele: string; motif?: 'manuel' | 'auto' | null; depuis?: string; bascule_auto?: boolean }>(
      '/system/ia/destination').then(r => r.data),
  /** Bascule (admin) : `ia_destination` et `geco_modele` dans la MÊME requête. 422 + `detail` français en cas de refus. */
  basculerIa: (destination: 'local' | 'geco', gecoModele?: string) =>
    apiClient.put<{ ia_destination?: string }>('/system/config',
      { ia_destination: destination, ...(gecoModele !== undefined ? { geco_modele: gecoModele } : {}) }).then(r => r.data),
  iaPause: (pause: boolean, annuler = false) =>
    apiClient.post<{ pause: boolean; annulees: number }>('/system/ia/pause', { pause, annuler }).then(r => r.data),

  getConfig: () =>
    apiClient.get<{ config: SystemConfig }>('/system/config').then(r => r.data.config),

  updateConfig: (data: ConfigUpdate) =>
    apiClient.put<{ config: SystemConfig; mis_a_jour: string[]; reinitialises?: string[] }>('/system/config', data).then(r => r.data),

  /** Tableau de bord antivirus : ce qui a été examiné, et surtout ce qui ne l'a pas été. */
  antivirus: () =>
    apiClient.get<AntivirusTableau>('/system/antivirus').then(r => r.data),

  // Catalogue de services publics activables (piloté par la config, rechargeable).
  getAdminCatalogue: () =>
    apiClient.get<{ catalogue: AdminLink[] }>('/system/admin-catalogue').then(r => r.data.catalogue),

  // Vérifie l'état des liens Administration — SORTIE RÉSEAU (n'envoie que les URLs).
  verifierLiens: (urls: string[]) =>
    apiClient.post<{ resultats: LienVerif[] }>('/system/admin-links/verifier', { urls }).then(r => r.data.resultats),

  testService: (service: 'tika' | 'ollama' | 'ollama_direct' | 'aiguilleur' | 'modeles_externes' | 'bookstack' | 'huggingface' | 'transcription' | 'ha' | 'plex', overrides?: ConfigUpdate) =>
    apiClient.post<{ service: string; url?: string; ok: boolean; configure?: boolean; user?: string; type?: string; erreur?: string | null; nb?: number; nb_texte?: number }>(`/system/test/${service}`, overrides ?? {}).then(r => r.data),

  // Modèles Ollama installés (dynamique) — alimente le sélecteur + Paramètres
  models: (checkUpdates = false, vram_go?: number) =>
    apiClient.get<{
      models: OllamaModel[]
      evaluee_le: string | null
      /** Meilleur modèle installé par usage, d'après les faits. null = tableau jamais évalué. */
      recommandations: Record<string, string | null> | null
      defaut: string
      par_usage?: Record<string, string>
      /** Intentions que l'AIGUILLEUR sait router : un usage peut lui être confié (`usage:<intention>`). */
      intentions?: string[]
      externes?: ModeleExterne[]
      externes_etat?: ExternesEtat
      ia_destination?: string
      geco_modele?: string
    }>('/system/models', {
      params: { ...(checkUpdates ? { check_updates: true } : {}), ...(vram_go ? { vram_go } : {}) },
    }).then(r => r.data),

  /**
   * Recalcule le tableau comparatif des modèles depuis les faits de l'installation et le
   * persiste. **100 % local.** `avec_ia` fait résumer par l'IA locale les modèles non
   * répertoriés — plus long, d'où le client à timeout long.
   */
  reevaluerModeles: (vram_go: number, avec_ia = false) =>
    apiClientLong.post<{
      evaluations: Record<string, ModelInfo>
      recommandations: Record<string, string | null>
      par_usage: Record<string, string>
      evaluee_le: string
      vram_go: number
    }>('/system/models/reevaluer', null, { params: { vram_go, avec_ia } }).then(r => r.data),

  /** Supprime un modèle d'Ollama (`ollama rm`) ; `confirmation` = le nom recopié par l'utilisateur (400 sinon). */
  supprimerModeleIa: (name: string, confirmation: string) =>
    apiClient.post<{ supprime: string }>('/system/models/supprimer', { name, confirmation }).then(r => r.data),

  // Met à jour / télécharge un modèle (ollama pull) en streaming de progression
  pullModel: async (name: string, onProgress: (p: PullProgress) => void) => {
    const base = apiClient.defaults.baseURL ?? ''
    const resp = await fetch(`${base}/system/models/pull`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    })
    if (!resp.ok || !resp.body) throw new Error(`pull ${resp.status}`)
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const lines = buf.split('\n')
      buf = lines.pop() ?? ''
      for (const line of lines) {
        if (line.trim()) { try { onProgress(JSON.parse(line) as PullProgress) } catch { /* ignore */ } }
      }
    }
  },

  // Normalise la casse/accents des tags & catégories (fusionne les variantes ; sigles → MAJ).
  // Réversible (backup côté serveur). Long → apiClientLong.
  // Liste fermée des catégories (prompts A3) : simulation, regroupement (annulable), annulation.
  // Prompts système (Paramètres › Prompts, A4-A5) — administrateur seul.
  promptsSysteme: () =>
    apiClient.get<{ prompts: PromptSysteme[] }>('/system/prompts').then(r => r.data.prompts),
  promptSysteme: (cle: string) =>
    apiClient.get<PromptSystemeDetail>(`/system/prompts/${encodeURIComponent(cle)}`).then(r => r.data),
  // `texte` null = revenir au texte d'origine (celui du code). Toujours une NOUVELLE version.
  promptSystemeEnregistrer: (cle: string, texte: string | null, commentaire?: string) =>
    apiClient.post<PromptVersionSysteme>(`/system/prompts/${encodeURIComponent(cle)}/versions`, { texte, commentaire })
      .then(r => r.data),
  promptSystemeEssayer: (cle: string, corps: { texte?: string | null; variables?: Record<string, string>; message?: string | null }) =>
    apiClientLong.post<PromptEssai>(`/system/prompts/${encodeURIComponent(cle)}/essayer`, corps).then(r => r.data),
  promptSystemeRelire: (cle: string, texte: string | null) =>
    apiClientLong.post<PromptRelu>(`/system/prompts/${encodeURIComponent(cle)}/relire`, { texte }).then(r => r.data),
  categoriesSimulation: () =>
    apiClientLong.get<SimulationCategories>('/system/categories/simulation').then(r => r.data),
  categoriesRegrouper: () =>
    apiClientLong.post<{ ok: boolean; fiches_changees: number; categories_changees: number; manuelles_ignorees: number }>('/system/categories/regrouper').then(r => r.data),
  categoriesAnnuler: () =>
    apiClientLong.post<{ ok: boolean; fiches_restaurees: number }>('/system/categories/annuler').then(r => r.data),

  normaliserMetadata: () =>
    apiClientLong.post<{ ok: boolean; resume: Record<string, number> }>('/system/normaliser-metadata').then(r => r.data),

  // Sauvegarde de la base (pg_dump) → fichier dans storage/backups/. Long.
  backupDb: () =>
    apiClientLong.post<{ ok: boolean; fichier: string; taille_octets: number; date: string; chiffree?: boolean }>('/system/backup-db').then(r => r.data),

  listBackups: () =>
    apiClient.get<{ backups: Sauvegarde[] }>('/system/backups').then(r => r.data.backups),
  // Phrase de protection des sauvegardes : chiffre les sauvegardes et autorise leur suppression.
  // Jamais stockée côté serveur ; les opérations de clé prennent jusqu'à ~2 s.
  backupProtection: () =>
    apiClient.get<ProtectionSauvegardes>('/system/backup-protection').then(r => r.data),
  definirPhraseBackup: (phrase: string, ancienne?: string) =>
    apiClientLong.post<{ ok: boolean }>('/system/backup-protection', { phrase, ancienne }).then(r => r.data),
  reglerChiffrementBackup: (actif: boolean, phrase?: string) =>
    apiClientLong.post<{ ok: boolean; chiffrement_actif: boolean }>('/system/backup-protection/chiffrement', { actif, phrase }).then(r => r.data),
  supprimerBackup: (fichier: string, phrase: string) =>
    apiClientLong.post<{ ok: boolean }>(`/system/backups/${encodeURIComponent(fichier)}/supprimer`, { phrase }).then(r => r.data),
  // URL de téléchargement d'un fichier de sauvegarde (lien direct → proxy).
  backupDownloadUrl: (fichier: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/system/backups/${encodeURIComponent(fichier)}`
  },
}

// ─── Regroupements de documents (analyses persistantes) ───────────────────────
export interface RegroupementResume {
  id: string
  nom: string
  description?: string | null
  nb_documents: number
  prompt?: string | null
  modele?: string | null
  dernier_analyse_at?: string | null
  dernier_modele?: string | null
}
export interface RegroupementDetail extends RegroupementResume {
  documents: Array<{ id: string; nom: string; extension?: string | null }>
  dernier_rendu?: string | null
}

export const regroupementsApi = {
  list: () =>
    apiClient.get<{ regroupements: RegroupementResume[] }>('/regroupements').then(r => r.data.regroupements),
  get: (id: string) =>
    apiClient.get<RegroupementDetail>(`/regroupements/${id}`).then(r => r.data),
  create: (data: { nom: string; description?: string; document_ids: string[]; prompt?: string; modele?: string }) =>
    apiClient.post<RegroupementResume>('/regroupements', data).then(r => r.data),
  update: (id: string, data: Partial<{ nom: string; description: string; document_ids: string[]; prompt: string; modele: string }>) =>
    apiClient.put<RegroupementResume>(`/regroupements/${id}`, data).then(r => r.data),
  remove: (id: string) =>
    apiClient.delete(`/regroupements/${id}`).then(r => r.data),
  // Analyse = tâche durable → renvoie un job_id à suivre (suivreJob).
  analyser: (id: string, prompt?: string, model?: string) =>
    apiClient.post<{ job_id: string; statut: string }>(`/regroupements/${id}/analyser`, { prompt, model }).then(r => r.data),
}

// ─── HuggingFace — catalogue de modèles (exploration du hub) ──────────────────
export interface HfModel {
  id: string
  categorie: string | null
  created_at: string | null
  last_modified: string | null
  maintained: boolean
  uncensored: boolean
  gated: boolean
  downloads: number
  likes: number
  gguf: boolean
  tags: string[]
}
export interface HfCatalog {
  ok: boolean
  category: string
  count: number
  models: HfModel[]
  erreur?: string
  cache?: boolean
}
export interface HfCatalogParams {
  category?: 'llm' | 'embeddings' | 'vision' | 'audio'
  max_age_years?: number
  maintained_days?: number
  maintained_only?: boolean
  sort?: 'downloads' | 'likes' | 'lastModified'
  limit?: number
}

export interface HfModelDetail {
  ok: boolean
  id: string
  resume?: string
  resume_ia?: boolean
  resume_en?: string
  pipeline_tag?: string | null
  license?: string | null
  downloads?: number
  likes?: number
  gated?: boolean
  gguf?: boolean
  tags?: string[]
  ollama_ref?: string
  erreur?: string
}

export const huggingfaceApi = {
  // Appel réseau HF — à déclencher uniquement sur confirmation (garde-fou 100% local).
  catalog: (params: HfCatalogParams) =>
    apiClient.get<HfCatalog>('/huggingface/catalog', { params }).then(r => r.data),
  model: (id: string) =>
    apiClient.get<HfModelDetail>('/huggingface/model', { params: { id } }).then(r => r.data),
}

// --- Wiki (livres BookStack, lecture) ---
export interface WikiBook {
  id: number; name: string; slug?: string; description: string
  updated_at?: string; has_cover: boolean; cover_url: string | null
}
export interface WikiContentItem {
  type: 'chapter' | 'page'; id: number; name: string; slug?: string
  pages?: { id: number; name: string; slug?: string }[]
}
export interface WikiBookDetail {
  id: number; name: string; slug?: string; description: string
  contents: WikiContentItem[]; url: string; has_cover: boolean
}
// `projet` / `cle` : page publiée par un dépôt du cockpit — elle se corrige par une PROPOSITION (16/11/2026).
export type WikiOrigine = 'bookstack' | 'cockpit' | 'projet'
export interface WikiPageContent { id: number; name: string; html: string; url: string; origine?: WikiOrigine;
  projet?: string | null; cle?: string | null }
export interface WikiPageSource { id: number; titre: string; origine: WikiOrigine; converti: boolean;
  projet: string | null; cle: string | null; markdown: string }
export interface WikiPropositionDetail {
  id: string; page_id: number; book_id: number | null; titre: string; origine: WikiOrigine
  projet: string | null; cle: string | null; converti: boolean; markdown_avant: string; markdown_propose: string
  commentaire: string; auteur: { identifiant: string | null; nom: string | null; email: string | null }
  statut: 'proposee' | 'transmise' | 'a_reporter' | 'appliquee' | 'refusee'; fichier_nas: string | null
  decide_par: string | null; decide_le: string | null; motif: string | null; created_at: string | null
}
export interface WikiShelf { id: number; name: string; book_ids: number[] }

/** État de la réindexation du wiki (03/12/2026). */
export interface WikiIndexEtat {
  actif: boolean
  heure: string
  dernier: { date: string | null; statut: string; auto: boolean; resultat: { total?: number; indexes?: number; inchanges?: number } | null } | null
}

export const wikiApi = {
  books: () => apiClient.get<{ configured: boolean; base_url: string; books: WikiBook[]; shelves: WikiShelf[] }>('/wiki/books').then(r => r.data),
  book: (id: number) => apiClient.get<WikiBookDetail>(`/wiki/books/${id}`).then(r => r.data),
  page: (id: number) => apiClient.get<WikiPageContent>(`/wiki/pages/${id}`).then(r => r.data),
  // Markdown d'une page du cockpit, sans bandeau — point de départ d'une proposition
  source: (id: number) => apiClient.get<WikiPageSource>(`/wiki/pages/${id}/source`).then(r => r.data),
  // Propose une modification (déposée pour le cockpit, avec l'auteur de la session)
  proposer: (id: number, markdown: string, commentaire: string) =>
    apiClient.post<WikiPropositionDetail>(`/wiki/pages/${id}/proposition`, { markdown, commentaire }).then(r => r.data),
  // ── Administration des propositions (administrateurs) ──
  propositions: (toutes = false) =>
    apiClient.get<{ propositions: WikiPropositionDetail[] }>('/wiki/propositions', { params: { toutes } }).then(r => r.data.propositions),
  appliquerProposition: (id: string, forcer = false) =>
    apiClient.post<WikiPropositionDetail>(`/wiki/propositions/${id}/appliquer`, null, { params: { forcer } }).then(r => r.data),
  refuserProposition: (id: string, motif: string) =>
    apiClient.post<WikiPropositionDetail>(`/wiki/propositions/${id}/refuser`, { motif }).then(r => r.data),
  propositionReportee: (id: string, motif: string) =>
    apiClient.post<WikiPropositionDetail>(`/wiki/propositions/${id}/reportee`, { motif }).then(r => r.data),
  index: () => apiClient.post<{ job_id: string; statut: string }>('/wiki/index').then(nouveauJob),
  /** Réindexation automatique du wiki (réglage, heure) et dernière indexation — 03/12/2026. */
  indexEtat: () => apiClient.get<WikiIndexEtat>('/wiki/index/etat').then(r => r.data),
  // Gestion depuis Matothèque (répercuté direct dans BookStack, sans étape de synchro)
  renommerLivre: (id: number, name: string) =>
    apiClient.patch<{ id: number; name: string }>(`/wiki/books/${id}`, { name }).then(r => r.data),
  renommerEtagere: (id: number, name: string) =>
    apiClient.patch<{ id: number; name: string }>(`/wiki/shelves/${id}`, { name }).then(r => r.data),
  deplacerLivre: (id: number, from_shelf_id: number | null, to_shelf_id: number | null) =>
    apiClient.post<{ ok: boolean }>(`/wiki/books/${id}/deplacer`, { from_shelf_id, to_shelf_id }).then(r => r.data),
}

// ─── Dossiers thématiques — veille par sujet ──────────────────────────────────
// Ressources EXTERNES (podcasts, docs, livres, études) rassemblées par sujet. À ne pas
// confondre avec les Liens, qui relient des documents indexés entre eux.

export interface Ressource {
  id: string
  dossier_id: string
  titre: string
  auteur: string | null
  type: string          // voir dossiersApi.types() — liste servie par le backend
  url: string | null
  langue: string        // 'fr' | 'en' | …
  groupe: string | null
  note: string | null
  contenu: string | null   // texte long intégral (prompt à copier, extrait, mode d'emploi)
  /** Proposition de résumé par l'IA locale — persistée, éditable, DISTINCTE de `note`. */
  resume_ia: string | null
  /** URL du FLUX (podcast) — distincte de `url`, qui pointe la page de l'émission. */
  flux_url: string | null
  tags: string[]
  position: number
  favori: boolean
  active: boolean
}

export interface DossierResume {
  id: string
  titre: string
  slug: string
  description: string | null
  origine: string       // 'manuel' | 'seed:<cle>'
  parent_id: string | null      // null = dossier racine ; sinon = sous-dossier
  nb_ressources: number
  nb_sous_dossiers: number
  // CAPACITÉS du dossier : { 'emploi-domicile': { profil: 'assmat' } }. C'est ce qui fait
  // apparaître un onglet supplémentaire — jamais un test sur le slug.
  modules: Record<string, Record<string, string>>
  created_at: string | null
  updated_at: string | null
}

export interface DossierDetail extends DossierResume {
  parent: { id: string; titre: string; slug: string } | null   // fil d'Ariane
  sous_dossiers: DossierResume[]
  groupes: string[]     // ordre d'apparition = progression voulue, pas alphabétique
  ressources: Ressource[]
}

export interface SeedDisponible { cle: string; titre: string; nb: number; hierarchique?: boolean }

// Destination possible pour déplacer une ressource (toute la « famille » du dossier, indentée).
export interface CibleDeplacement { id: string; titre: string; slug: string; profondeur: number }

// Veille RSS : un dossier peut s'abonner à des flux ; les nouveautés arrivent en items à promouvoir.
export interface FluxRss {
  id: string
  url: string
  titre: string | null
  actif: boolean
  dernier_fetch: string | null
  dernier_etat: string | null   // 'ok' | 'erreur: …'
  non_lus: number
  erreurs_suivies?: number      // relevés en erreur d'affilée
  en_pause?: boolean            // sauté par le relevé automatique (10 erreurs de suite)
}

/** Relevé automatique de la veille (plan-veille-thematique, étape 2) : ce qui sort, et vers où. */
export interface VeilleAutoEtat {
  active: boolean
  heures: number
  dossiers: {
    id: string; slug: string; titre: string; veille_auto_le: string | null
    flux: (Pick<FluxRss, 'id' | 'url' | 'titre' | 'actif' | 'dernier_fetch' | 'dernier_etat'> & {
      erreurs_suivies: number; en_pause: boolean
    })[]
  }[]
}

export interface VeilleItem {
  id: string
  flux_id: string
  source: string | null         // titre du flux d'origine
  titre: string
  url: string | null
  auteur: string | null
  resume: string | null
  date_pub: string | null
  lu: boolean
  promu: boolean
  veille_slug?: string          // « Ma veille » : la veille (dossier) de l'article
  veille_titre?: string
}

/** « Ma veille » (plan-veille-thematique, étape 4). */
export interface MaVeille {
  veilles: { dossier_id: string; slug: string; titre: string; non_lus: number }[]
  items: VeilleItem[]
  nb: number
  non_lus: number
}

export type RessourceInput = {
  titre: string; auteur?: string | null; type?: string; url?: string | null
  /** `null` efface la proposition en base (ce que fait « Supprimer »). */
  resume_ia?: string | null
  flux_url?: string | null
  langue?: string; groupe?: string | null; note?: string | null; contenu?: string | null
  tags?: string[]; favori?: boolean; active?: boolean
}

/**
 * Jalon d'un rétroplanning. `mois` est un entier SIGNÉ : négatif = mois de grossesse
 * (-9 = 1ᵉʳ mois, -1 = 9ᵉ), 0 et au-delà = âge de l'enfant en mois. Un seul champ pour
 * les deux versants — c'est ce qui permet de calculer les fenêtres avec une seule formule.
 */
export interface Jalon {
  id: string
  dossier_id: string
  mois: number
  sa: number | null          // semaines d'aménorrhée, quand l'échéance se dit ainsi
  /** Date d'un rendez-vous PRIS. Prime sur `sa` et `mois` — cf. `date_prevue`. */
  date_reelle: string | null
  /** Dernier jour d'une période (congé posé) ; null = un seul jour. */
  date_fin: string | null
  /** Créneau « HH:MM ». Heures locales flottantes, jamais converties de fuseau. */
  heure_debut: string | null
  heure_fin: string | null
  titre: string
  detail: string | null
  categorie: string          // voir Planning.categories
  echeance: string | null    // formulation exacte quand elle est réglementaire
  url: string | null
  obligatoire: boolean
  position: number
  origine: string            // 'manuel' | 'seed:<cle>'
  fait: boolean
  fait_le: string | null
  note_perso: string | null
  /** Personne concernée (« Mlb »…) ; null = tout le foyer. Le briefing vocal s'en sert. */
  concerne: string | null
  /**
   * Date où poser le jalon sur un calendrier : `date_reelle` si elle existe, sinon calculée
   * depuis le terme (null tant qu'aucun terme n'est saisi et qu'aucune date n'est fixée).
   */
  date_prevue: string | null
  /** true = date au jour près (rendez-vous pris, ou déduite des SA) ; false = début de mois. */
  date_precise: boolean
}

export interface PlanningMois {
  index: number
  phase: 'grossesse' | 'enfant'
  libelle: string
  debut: string | null       // null tant qu'aucune date de terme n'est saisie
  fin: string | null
  jalons: Jalon[]
}

export interface Planning {
  dossier: { id: string; slug: string; titre: string }
  date_terme: string | null
  avertissement: string
  categories: Record<string, string>
  stats: { total: number; faits: number; obligatoires: number; obligatoires_faits: number }
  mois: PlanningMois[]
}

export type JalonInput = {
  /** Facultatif dès qu'une `date_reelle` est fournie : le backend le déduit du terme. */
  mois?: number | null
  titre: string; detail?: string | null; categorie?: string
  echeance?: string | null; url?: string | null; sa?: number | null; obligatoire?: boolean
  date_reelle?: string | null; heure_debut?: string | null; heure_fin?: string | null
  concerne?: string | null
}

/**
 * Proposition d'événement rendue par l'IA locale à partir d'un texte libre.
 * C'est une SUGGESTION : elle pré-remplit le formulaire, rien n'est enregistré.
 */
export interface PropositionJalon {
  titre: string
  detail: string | null
  categorie: string
  date_reelle: string | null
  heure_debut: string | null
  heure_fin: string | null
  obligatoire: boolean
  /** Mois déduit de la date par le backend, quand le terme est connu. */
  mois?: number
}

export interface EpisodePodcast {
  titre: string
  date_pub: string | null
  /** Durée en secondes, quand l'éditeur la publie. */
  duree: number | null
  audio_url: string
  audio_type: string | null
  audio_octets: number
  page: string | null
}
export interface EpisodesPodcast {
  titre_flux: string | null
  episodes: EpisodePodcast[]
  /** Items du flux sans audio (un flux mixte articles/épisodes en contient). */
  sans_audio: number
}

/** Un flux candidat renvoyé par l'annuaire, à choisir par l'utilisateur. */
export interface CandidatFlux {
  titre: string
  auteur: string
  feed_url: string
  nb_episodes: number
  vignette: string
  genre: string
}

export interface RechercheFlux {
  /** Ce qui a été envoyé à l'annuaire — affiché pour que la sortie réseau soit lisible. */
  terme: string
  candidats: CandidatFlux[]
  /** Nom de la plateforme si l'URL déjà enregistrée est une page d'écoute, pas un flux. */
  actuel_suspect: string | null
}

/** Une enceinte vue par Home Assistant. `etat` vaut `unavailable` si elle est hors ligne. */
export interface Enceinte { entity_id: string; nom: string; etat: string | null }

export const maisonApi = {
  enceintes: () =>
    apiClient.get<{ enceintes: Enceinte[] }>('/maison/enceintes').then(r => r.data.enceintes),
  diffuser: (entity_id: string, audio_url: string, titre?: string) =>
    apiClient.post<{ diffuse: boolean; enceinte: string }>('/maison/diffuser',
      { entity_id, audio_url, titre }).then(r => r.data),
}

export const dossiersApi = {
  types: () =>
    apiClient.get<{ types: string[]; seeds: SeedDisponible[] }>('/dossiers/types').then(r => r.data),

  list: () =>
    apiClient.get<{ dossiers: DossierResume[] }>('/dossiers').then(r => r.data.dossiers),

  // `ref` accepte l'UUID ou le slug (URLs lisibles : /dossiers/devenir-parent).
  get: (ref: string) =>
    apiClient.get<DossierDetail>(`/dossiers/${ref}`).then(r => r.data),

  // Ressources cherchables par le sens depuis la GED (plan GED-dossiers, lot 1) — IA locale seulement.
  indexation: (ref: string) =>
    apiClient.get<{ total: number; a_jour: number; a_indexer: number }>(`/dossiers/${ref}/indexation`).then(r => r.data),
  indexer: (ref: string) =>
    apiClient.post<{ job_id: string; statut: 'demarre' | 'deja_en_cours' }>(`/dossiers/${ref}/indexer`).then(r => r.data),

  // Épisodes de podcast gardés (lot 2). `lireEpisodes` = SORTIE RÉSEAU : seulement après confirmation.
  etatEpisodes: (ref: string) =>
    apiClient.get<import('../utils/ressourcesGed').EtatEpisodes>(`/dossiers/${ref}/episodes`).then(r => r.data),
  lireEpisodes: (ref: string) =>
    apiClient.post<{ job_id: string; statut: 'demarre' | 'deja_en_cours'; type: string }>(
      `/dossiers/${ref}/episodes/lire`).then(r => r.data),

  // Proposition (lot 3) : ce que les dossiers contiennent sur le sujet d'un document ou d'un jalon.
  // Lecture seule, sur clic ; IA locale seulement, rien n'est lu sur Internet ni diffusé.
  propositionsDocument: (documentId: string) =>
    apiClient.get<Propositions>(`/documents/${documentId}/propositions`).then(r => r.data),
  propositionsJalon: (jid: string) =>
    apiClient.get<Propositions>(`/dossiers/jalons/${jid}/propositions`).then(r => r.data),

  // `parent` (UUID ou slug) → crée un SOUS-dossier ; absent → dossier racine.
  create: (data: { titre: string; slug?: string; description?: string; parent?: string }) =>
    apiClient.post<DossierResume>('/dossiers', data).then(r => r.data),

  update: (ref: string, data: Partial<{ titre: string; description: string }>) =>
    apiClient.patch<DossierResume>(`/dossiers/${ref}`, data).then(r => r.data),

  remove: (ref: string) =>
    apiClient.delete<{ message: string }>(`/dossiers/${ref}`).then(r => r.data),

  addRessource: (ref: string, data: RessourceInput) =>
    apiClient.post<Ressource>(`/dossiers/${ref}/ressources`, data).then(r => r.data),

  updateRessource: (id: string, data: Partial<RessourceInput & { position: number }>) =>
    apiClient.patch<Ressource>(`/dossiers/ressources/${id}`, data).then(r => r.data),

  // Résumé IA (IA LOCALE) : propose un court texte, ne l'enregistre pas (l'UI décide).
  resumerRessource: (id: string) =>
    apiClientLong.post<{ resume: string }>(`/dossiers/ressources/${id}/resume`).then(r => r.data),

  removeRessource: (id: string) =>
    apiClient.delete<{ message: string }>(`/dossiers/ressources/${id}`).then(r => r.data),

  // Déplacement d'une ressource vers un autre dossier de la même famille.
  ciblesDeplacement: (ref: string) =>
    apiClient.get<{ cibles: CibleDeplacement[] }>(`/dossiers/${ref}/cibles-deplacement`).then(r => r.data.cibles),
  moveRessource: (id: string, dossier: string) =>
    apiClient.post<Ressource>(`/dossiers/ressources/${id}/deplacer`, { dossier }).then(r => r.data),
  // Déplace TOUTE une section (`groupe`, archivées comprises) vers un dossier de la même famille.
  moveGroupe: (ref: string, groupe: string, dossier: string) =>
    apiClient.post<{ deplacees: number; groupe: string; destination: { id: string; slug: string; titre: string } }>(
      `/dossiers/${ref}/groupes/deplacer`, { groupe, dossier }).then(r => r.data),

  // Import IA : colle une réponse d'IA web → l'IA la parse en ressources (aperçu, rien en base). Suit le
  // bouton IA LOCAL / IA GECO (« Auto ») : c'est le SERVEUR qui décide, l'écran relit la destination avant.
  parseImport: (texte: string) =>
    apiClientLong.post<{ ressources: RessourceInput[]; nb: number }>('/dossiers/importer/parse', { texte }).then(r => r.data),
  // Ajoute en masse les ressources validées (idempotent par URL/titre). `destination` : dossier de la même
  // famille (un sous-dossier) où créer les NOUVELLES ; la complétion des liens vaut pour les deux.
  importRessources: (ref: string, ressources: RessourceInput[], destination?: string) =>
    apiClient.post<{ ajoutees: number; completees: number; ignorees: number;
      destination?: { id: string; slug: string; titre: string } }>(
      `/dossiers/${ref}/ressources/import`, destination ? { ressources, destination } : { ressources }).then(r => r.data),

  // Installe un dossier pré-rempli. Idempotent : relancé, n'ajoute que ce qui manque.
  installerSeed: (cle: string) =>
    apiClient.post<{
      dossier_id: string; slug: string; cree: boolean
      ajoutees: number; ignorees: number; jalons_ajoutes: number
    }>(`/dossiers/seed/${cle}`).then(r => r.data),

  // ── Veille RSS ──────────────────────────────────────────────────────────────
  /** `non_lus` et `abonne` sont ceux de la personne connectée ; `abonne` vaut null sans identité. */
  listFlux: (ref: string) =>
    apiClient.get<{ flux: FluxRss[]; non_lus: number; abonne: boolean | null; releve_auto?: boolean }>(`/dossiers/${ref}/flux`).then(r => r.data),
  /** Case « Relever automatiquement » du dossier (administrateurs). */
  reglerReleveAuto: (ref: string, actif: boolean) =>
    apiClient.put<{ releve_auto: boolean; interrupteur: boolean }>(`/dossiers/${ref}/veille/releve-auto`, { actif }).then(r => r.data),
  /** Interrupteur général + liste des dossiers et flux relevés automatiquement (administrateurs). */
  lireVeilleAuto: () =>
    apiClient.get<VeilleAutoEtat>('/dossiers/veille/auto').then(r => r.data),
  reglerVeilleAuto: (data: { active?: boolean; heures?: number }) =>
    apiClient.put<VeilleAutoEtat>('/dossiers/veille/auto', data).then(r => r.data),
  suivreVeille: (ref: string) =>
    apiClient.post<{ abonne: boolean }>(`/dossiers/${ref}/veille/abonnement`).then(r => r.data),
  nePlusSuivreVeille: (ref: string) =>
    apiClient.delete<{ abonne: boolean }>(`/dossiers/${ref}/veille/abonnement`).then(r => r.data),
  mesAbonnementsVeille: () =>
    apiClient.get<{ abonnements: { dossier_id: string; slug: string; titre: string; non_lus: number }[] }>(
      '/dossiers/veille/abonnements',
    ).then(r => r.data),
  addFlux: (ref: string, url: string, titre?: string) =>
    apiClient.post<FluxRss>(`/dossiers/${ref}/flux`, { url, titre }).then(r => r.data),
  removeFlux: (id: string) =>
    apiClient.delete<{ message: string }>(`/dossiers/flux/${id}`).then(r => r.data),
  // ⚠️ Sortie réseau (action explicite) : télécharge tous les flux du dossier.
  refreshVeille: (ref: string) =>
    apiClientLong.post<{ nouveaux: number; flux: { id: string; titre: string | null; url: string; nouveaux: number; etat: string }[] }>(
      `/dossiers/${ref}/veille/refresh`,
    ).then(r => r.data),
  listVeille: (ref: string, nonLus = false) =>
    apiClient.get<{ items: VeilleItem[]; nb: number }>(`/dossiers/${ref}/veille`, { params: { non_lus: nonLus } }).then(r => r.data),
  markItemLu: (id: string, lu = true) =>
    apiClient.post<{ id: string; lu: boolean }>(`/dossiers/veille/${id}/lu`, { lu }).then(r => r.data),
  markAllLu: (ref: string) =>
    apiClient.post<{ marques: number }>(`/dossiers/${ref}/veille/lu-tout`).then(r => r.data),
  removeItem: (id: string) =>
    apiClient.delete<{ message: string }>(`/dossiers/veille/${id}`).then(r => r.data),
  promouvoirItem: (id: string, data: { type?: string; groupe?: string } = {}) =>
    apiClient.post<{ promu: boolean; deja_present: boolean }>(`/dossiers/veille/${id}/promouvoir`, data).then(r => r.data),
  /** « Ma veille » : les articles de mes veilles suivies (une seule avec `veille`). */
  maVeille: (params: { veille?: string; non_lus?: boolean } = {}) =>
    apiClient.get<MaVeille>('/dossiers/veille/moi', { params }).then(r => r.data),
  /** Tout marquer lu, pour moi, sur le filtre en cours. */
  maVeilleToutLu: (veille?: string) =>
    apiClient.post<{ marques: number }>('/dossiers/veille/moi/lu-tout', null, { params: veille ? { veille } : {} })
      .then(r => r.data),

  // ── Rétroplanning ──────────────────────────────────────────────────────────
  // `dateTerme` surcharge ponctuellement l'ancre enregistrée dans les Paramètres
  // (utile pour simuler « et si le terme tombait deux semaines plus tôt ? »).
  planning: (ref: string, dateTerme?: string) =>
    apiClient.get<Planning>(`/dossiers/${ref}/planning`, {
      params: dateTerme ? { date_terme: dateTerme } : undefined,
    }).then(r => r.data),

  addJalon: (ref: string, data: JalonInput) =>
    apiClient.post<Jalon>(`/dossiers/${ref}/jalons`, data).then(r => r.data),

  updateJalon: (id: string, data: Partial<JalonInput & { fait: boolean; note_perso: string | null }>) =>
    apiClient.patch<Jalon>(`/dossiers/jalons/${id}`, data).then(r => r.data),

  removeJalon: (id: string) =>
    apiClient.delete<{ message: string }>(`/dossiers/jalons/${id}`).then(r => r.data),

  /**
   * Transforme un texte libre en proposition d'événement — **IA LOCALE, n'écrit rien**.
   * Client à timeout long : un modèle froid met parfois une minute à répondre.
   */
  analyserJalon: (ref: string, texte: string) =>
    apiClientLong.post<{ proposition: PropositionJalon }>(`/dossiers/${ref}/jalons/analyser`,
      { texte }).then(r => r.data.proposition),

  /**
   * URL de l'export iCalendar. On rend une URL et pas un blob : le téléchargement passe par
   * une navigation normale du navigateur, seule voie fiable quand l'application est servie
   * en HTTP (les téléchargements pilotés en JS y sont capricieux).
   */
  /**
   * Épisodes d'un podcast, lus dans son flux. **POST** et non GET : c'est une sortie réseau
   * vers l'éditeur, pas une lecture de notre base — un préchargement ne doit pas la déclencher.
   */
  episodes: (rid: string) =>
    apiClientLong.post<EpisodesPodcast>(`/dossiers/ressources/${rid}/episodes`).then(r => r.data),

  /**
   * Retrouve l'adresse du flux RSS d'un podcast à partir de son nom (annuaire Apple).
   * **POST**, sortie Internet : seuls le titre et l'auteur sortent. N'écrit rien en base.
   */
  chercherFlux: (rid: string) =>
    apiClientLong.post<RechercheFlux>(`/dossiers/ressources/${rid}/chercher-flux`).then(r => r.data),

  planningIcsUrl: (ref: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/dossiers/${ref}/planning.ics`
  },

  /**
   * URL d'export iCalendar d'UN SEUL événement — celui qu'on vient d'ajouter ou de modifier,
   * à importer dans Google/Outlook/Apple sans y déverser tout le rétroplanning. Même `UID`
   * que dans l'export complet : réimporter met à jour, ne duplique pas.
   */
  jalonIcsUrl: (id: string) => {
    const base = import.meta.env.VITE_API_URL ?? ''
    return `${base}/api/dossiers/jalons/${id}.ics`
  },
}

// ─── Aide à la déclaration d'impôts (Administration) ────────────────────────────────
// La synthèse est rangée comme le FORMULAIRE (formulaire → case), pas comme les modules :
// on remplit une déclaration en la descendant. Le module d'origine reste sur la ligne,
// en `provenance`.

export interface SourceFiscale {
  libelle: string
  type: string            // 'document' | 'contrat' | 'fiche' | 'externe'
  ref: string | null      // id interne de l'objet (document, contrat…)
  url: string | null      // lien externe
  // Chemin INTERNE vers l'objet, fourni par le contributeur. Le front ne devine pas où vit
  // un contrat : il suivrait sinon la seule route qu'il connaît (la GED) et tomberait à côté.
  lien_interne: string | null
  annee: number | null
  // false = année DÉDUITE de la date du fichier (pas de la dépense). L'écran le montre et
  // propose de trancher, plutôt que d'afficher une précision qu'on n'a pas.
  annee_confirmee: boolean
}

export interface CandidatAnnee {
  annee: number
  score: number
  occurrences: number
  extrait: string | null   // le texte qui justifie la proposition — montré tel quel
  motif: string            // « au titre », « nom du fichier », « date »…
}

export interface EtatDatation {
  document_id: string
  nom: string
  annee: number | null
  confirmee: boolean
  annee_deduite: number | null
  origine_deduite: string
  texte_disponible?: boolean
  candidats?: CandidatAnnee[]
}

export interface QuestionFiscale {
  cle: string
  intitule: string
  aide: string | null
  options: { valeur: string; libelle: string }[]
}

export interface LigneFiscale {
  formulaire: string
  case: string | null     // null = une question doit d'abord trancher
  libelle: string
  montant: string | null  // chaîne : un montant destiné à être recopié ne passe pas par un float
  nature: string
  confiance: 'calcule' | 'partiel' | 'a_verifier' | 'a_saisir'
  note: string | null
  notice_url: string | null
  bareme_verifie_le: string | null
  provenance: string
  sources: SourceFiscale[]
  question: QuestionFiscale | null
}

export interface SyntheseFiscale {
  annee: number
  annees_disponibles: number[]
  millesime: { annee: number; verifie_le: string; avertissement: string; url_officielle: string }
  // La saison de déclaration, calculée à l'affichage. Aucune date limite n'est affirmée :
  // elles varient par département et changent chaque année.
  campagne: { etat: 'approche' | 'ouverte' | 'passee' | 'hors_saison'; annee_a_declarer: number; message: string }
  formulaires: { code: string; libelle: string; lignes: LigneFiscale[] }[]
  // Ce qui EXPLIQUE, par opposition à ce qu'on reporte : combien de documents ont été
  // examinés, pourquoi rien n'a été trouvé. Séparé des formulaires exprès — une alerte
  // rangée parmi les cases passerait pour un montant à recopier.
  alertes: LigneFiscale[]
  contributeurs: { cle: string; libelle: string; etat: 'ok' | 'vide' | 'erreur'; nb_lignes: number; message: string | null }[]
  reponses: Record<string, string>
  nb_lignes: number
}

export const fiscaliteApi = {
  synthese: (annee?: number) =>
    apiClient.get<SyntheseFiscale>('/fiscalite/synthese', { params: annee ? { annee } : {} }).then(r => r.data),

  /** Mémorise la réponse qui tranche une case, POUR L'ANNÉE, et rend la synthèse à jour. */
  repondre: (annee: number, cle: string, valeur: string) =>
    apiClient.post<SyntheseFiscale>('/fiscalite/reponses', { annee, cle, valeur }).then(r => r.data),

  disponible: () =>
    apiClient.get<{ disponible: boolean; contributeurs: string[] }>('/fiscalite/disponible').then(r => r.data),

  /**
   * Années candidates pour UNE pièce, la plus probable en tête, chacune avec l'extrait qui
   * la justifie. **Aucune sortie réseau** : la date est dans le texte déjà extrait par Tika.
   */
  datation: (documentId: string) =>
    apiClient.get<EtatDatation>(`/fiscalite/datation/${documentId}`).then(r => r.data),

  /** Fixe l'année de la pièce ; `null` la relâche (retour à la date du fichier). */
  dater: (documentId: string, annee: number | null) =>
    apiClient.post<EtatDatation>(`/fiscalite/datation/${documentId}`, { annee }).then(r => r.data),

  /**
   * Le récapitulatif imprimable, en Markdown — à passer tel quel à `exportApi`.
   *
   * Construit côté serveur **depuis la synthèse elle-même** : l'écran et le papier lisent la
   * même donnée et ne peuvent pas diverger. Le refaire ici créerait un second document de
   * référence, et c'est le papier qu'on croirait.
   */
  recapitulatif: (annee?: number) =>
    apiClient.get<{ annee: number; titre: string; texte: string }>('/fiscalite/recapitulatif',
      { params: annee ? { annee } : {} }).then(r => r.data),
}


// ─── Module emploi à domicile (onglet « Nounou » d'un dossier) ──────────────────────
// Le PROFIL porte le guichet (Pajemploi ou CESU), l'aide et le libellé de l'onglet :
// c'est le LIEU qui décide, pas le métier. Phase 1 = lecture seule.

export interface ProfilEmploi {
  cle: string
  onglet: string          // libellé de l'onglet — « Nounou », « Aide à domicile »…
  libelle: string
  lieu: string
  guichet: string
  aide: string
  socle: string
  resume: string
  documente: boolean
}

/** Un bloc de fiche. Le front rend n'importe quel bloc sans connaître son sujet. */
export interface BlocFiche {
  type: 'texte' | 'vis_a_vis' | 'tableau' | 'points'
  titre: string
  paragraphes?: string[]
  gauche?: string
  droite?: string
  lignes?: ({ sujet: string; employeur: string; salarie: string })[] | string[][]
  entetes?: string[]
  note?: string | null
  items?: { titre: string; detail: string }[]
  ton?: string
}

export interface Fiche {
  cle: string
  titre: string
  chapeau: string
  blocs: BlocFiche[]
}

export interface GroupeChecklist {
  titre: string
  // `cle` est STABLE et sert d'index aux réponses d'un entretien : ne jamais la dériver du
  // texte côté front, une reformulation perdrait les réponses déjà saisies.
  questions: { cle: string; texte: string; pourquoi: string }[]
}

export interface ContenuEmploiDomicile {
  profil: ProfilEmploi
  verifie_le: string
  avertissement: string
  avertissements: string[]
  fiches: Fiche[]
  checklist: GroupeChecklist[]
  // Sources livrées avec le module + liens pertinents repris d'Administration → liens
  // (dédoublonnés par URL) : la liste s'incrémente sans saisie en double.
  liens: { libelle: string; url: string; section?: string | null; origine: 'module' | 'administration' }[]
}

export const emploiDomicileApi = {
  /** Tout l'onglet en un appel : l'écran n'a rien à recomposer. */
  fiches: (profil?: string) =>
    apiClient.get<ContenuEmploiDomicile>('/emploi-domicile/fiches',
      { params: profil ? { profil } : {} }).then(r => r.data),
}


// ─── Visites : intervenants et entretiens ───────────────────────────────────────────
// La checklist appartient à l'ENTRETIEN, pas à la personne : une seconde visite a ses
// propres réponses, et c'est l'écart entre les deux qui informe.

export type AvisReponse = 'ok' | 'reserve' | 'non'

export interface Entretien {
  id: string
  intervenant_id: string
  rang: number                    // 1ᵉʳ, 2ᵉ… — sert à nommer et à proposer la reprise
  type: string                    // 'telephone' | 'visite' | 'seconde_visite' | 'suivi'
  statut: string                  // 'planifie' | 'fait' | 'annule'
  date_prevue: string | null
  heure_debut: string | null
  heure_fin: string | null
  lieu: string | null
  impression: number | null       // 1 à 5, saisie APRÈS la visite
  note: string | null
  reponses: Record<string, { avis: AvisReponse | null; texte: string | null }>
  nb_repondues: number
  jalon_id: string | null
  created_at: string | null
}

export interface Intervenant {
  id: string
  dossier_id: string
  profil: string
  nom: string
  prenom: string | null
  telephone: string | null
  email: string | null
  commune: string | null
  adresse: string | null
  agrement_numero: string | null
  agrement_echeance: string | null
  agrement_perime: boolean        // sans agrément valide : ni aide, ni accueil légal
  photo: boolean                  // un portrait existe (le contenu se sert par son URL)
  photo_accord: boolean           // l'accord de la personne a été recueilli
  places: number | null
  tarif_annonce: string | null
  // À partir de QUAND — une date, donc comparable et triable.
  disponible_le: string | null
  // `true` si cette date est déjà passée : une disponibilité périmée se lit encore comme
  // une promesse si rien ne le signale.
  disponible_depasse: boolean
  // QUELS jours, quels horaires — du texte libre, parce qu'« lundi au jeudi, pas le
  // mercredi après-midi » n'entre dans aucun champ typé.
  disponibilite: string | null
  // Disponibilités structurées (25/11/2026). `null` = NON RENSEIGNÉ — jamais « non » : une fiche
  // remplie à moitié ne doit pas écarter quelqu'un qu'on n'a pas encore interrogé.
  place_dispo: 'oui' | 'a_partir_du' | 'non' | null
  place_libelle?: string | null          // calculé par le serveur (« Disponible à partir du 01/09/2027 »)
  horaires: GrilleHoraires | null        // plusieurs plages par jour ; jour absent = ne travaille pas
  heures_semaine?: number | null         // total de la grille, calculé par le serveur
  vacances_scolaires: 'oui' | 'non' | null
  // Identité administrative : APERÇU MASQUÉ (« •••• 0189 ») ou null si rien n'est
  // enregistré. Le clair ne s'obtient que par `visitesExtrasApi.reveler`, un geste à la
  // fois — un champ affiché par défaut finit dans une capture d'écran.
  numero_secu: string | null
  iban: string | null
  statut: string
  note: string | null
  nb_entretiens: number
  prochain_rdv: Entretien | null
  created_at: string | null
}

export interface PlageHoraire { debut: string; fin: string }
export type GrilleHoraires = Partial<Record<string, PlageHoraire[]>>

export interface IntervenantDetail extends Intervenant {
  entretiens: Entretien[]
}

export type IntervenantInput = Partial<Omit<Intervenant,
  'id' | 'dossier_id' | 'agrement_perime' | 'nb_entretiens' | 'prochain_rdv' | 'created_at'>>
  & { nom: string }

export interface EntretienInput {
  type?: string
  date_prevue?: string | null
  heure_debut?: string | null
  heure_fin?: string | null
  lieu?: string | null
  note?: string | null
  /** 'precedent' = reprendre les réponses du dernier entretien, ou son id. */
  reprendre_de?: string
}

export const visitesApi = {
  lister: (ref: string) =>
    apiClient.get<{ dossier: { id: string; slug: string; titre: string }
      intervenants: Intervenant[]; statuts: string[]; types_entretien: string[] }>(
      `/emploi-domicile/${ref}/intervenants`).then(r => r.data),

  creer: (ref: string, body: IntervenantInput) =>
    apiClient.post<Intervenant>(`/emploi-domicile/${ref}/intervenants`, body).then(r => r.data),

  detail: (id: string) =>
    apiClient.get<IntervenantDetail>(`/emploi-domicile/intervenants/${id}`).then(r => r.data),

  modifier: (id: string, body: Partial<IntervenantInput>) =>
    apiClient.patch<Intervenant>(`/emploi-domicile/intervenants/${id}`, body).then(r => r.data),

  supprimer: (id: string) =>
    apiClient.delete(`/emploi-domicile/intervenants/${id}`).then(r => r.data),

  creerEntretien: (intervenantId: string, body: EntretienInput) =>
    apiClient.post<Entretien>(`/emploi-domicile/intervenants/${intervenantId}/entretiens`, body)
      .then(r => r.data),

  modifierEntretien: (id: string, body: Partial<EntretienInput> & { statut?: string; impression?: number | null }) =>
    apiClient.patch<Entretien>(`/emploi-domicile/entretiens/${id}`, body).then(r => r.data),

  /** UNE réponse à la fois : la fiche se remplit debout, au bout d'un VPN. */
  repondre: (entretienId: string, cle: string, avis: AvisReponse | null, texte: string | null) =>
    apiClient.post<Entretien>(`/emploi-domicile/entretiens/${entretienId}/reponse`,
      { cle, avis, texte }).then(r => r.data),

  /**
   * Dépose le portrait. **Envoi séparé de la saisie** : au bout d'un VPN mobile, une photo
   * qui échoue ne doit jamais emporter les champs déjà remplis.
   * Le `Content-Type` est laissé au navigateur — il doit y placer la limite multipart.
   */
  envoyerPhoto: (id: string, fichier: File) => {
    const corps = new FormData()
    corps.append('fichier', fichier)
    return apiClient.post<Intervenant>(`/emploi-domicile/intervenants/${id}/photo`, corps,
      { headers: { 'Content-Type': undefined as unknown as string } }).then(r => r.data)
  },

  supprimerPhoto: (id: string) =>
    apiClient.delete(`/emploi-domicile/intervenants/${id}/photo`).then(r => r.data),
}


// ─── Contrats de travail (phase 3) ──────────────────────────────────────────────────
// Le formulaire CALCULE : le salaire d'une assistante maternelle est mensualisé (lissé sur
// douze mois), et demander directement le montant reviendrait à faire faire le calcul par
// l'utilisateur — là où les contrats se trompent le plus. Chaque montant arrive donc avec
// sa formule en toutes lettres.

export interface CalculContrat {
  regime: 'complete' | 'incomplete'
  semaines: number
  heures_mensualisees: string
  salaire_mensuel: string
  heures_majorees_semaine: string
  formule: string
  detail: string[]
}

export interface FraisContrat {
  entretien_mensuel: string
  repas_mensuel: string
  km_mensuel: string
  total_mensuel: string
  detail: string[]
}

/** `bloquant` = le contrat serait illégal en l'état, pas seulement perfectible. */
export interface AlerteContrat { cle: string; message: string; bloquant: boolean }

export interface Contrat {
  id: string
  intervenant_id: string
  profil: string
  titre: string
  statut: 'brouillon' | 'a_signer' | 'signe' | 'termine'
  champs: Record<string, string | number | boolean | null>
  texte: string | null
  genere_le: string | null
  bareme_verifie_le: string | null
  document_id: string | null
  created_at: string | null
  calcul: CalculContrat | null
  frais: FraisContrat | null
  alertes: AlerteContrat[]
}

/** Une annexe au contrat — autorisations, personnes autorisées, renseignements. */
export interface Annexe {
  cle: string
  titre: string
  resume: string
}

/** Un poste du reste à charge. `saisi: false` = non renseigné, ce qui n'est PAS zéro. */
export interface PosteCout {
  cle: string
  libelle: string
  sens: 'sortie' | 'entree'
  origine: string
  saisi: boolean
  montant: string | null
}

export interface RestACharge {
  contrat_id: string
  postes: PosteCout[]
  sorties: string
  entrees: string
  total: string
  complet: boolean
  remarques: string[]
}

/**
 * Ce que le contrat permet au-delà de sa rédaction : annexes, dépôt en GED, coût réel,
 * rappels au planning.
 */
export const contratExtrasApi = {
  annexes: (contratId: string) =>
    apiClient.get<{ contrat_id: string; annexes: Annexe[] }>(
      `/emploi-domicile/contrats/${contratId}/annexes`).then(r => r.data),

  /** Le texte d'une annexe, en Markdown — à passer tel quel à `exportApi`. */
  annexe: (contratId: string, cle: string) =>
    apiClient.get<{ cle: string; titre: string; resume: string; texte: string; nom_fichier: string }>(
      `/emploi-domicile/contrats/${contratId}/annexes/${cle}`).then(r => r.data),

  /** Dépose le TEXTE RELU dans la GED. Idempotent : redéposer met à jour. */
  deposer: (contratId: string) =>
    apiClient.post<{ document_id: string; nom: string; chemin: string; octets: number }>(
      `/emploi-domicile/contrats/${contratId}/deposer`).then(r => r.data),

  /** Ce qui sort réellement du compte. Aucun taux inventé : tout vient d'un document. */
  cout: (contratId: string) =>
    apiClient.get<RestACharge>(`/emploi-domicile/contrats/${contratId}/cout`).then(r => r.data),

  /** Pose les trois prochaines échéances au planning. Idempotent. */
  rappels: (contratId: string) =>
    apiClient.post<{ poses: { titre: string; date: string }[]; deja_presents: number; note: string }>(
      `/emploi-domicile/contrats/${contratId}/rappels`).then(r => r.data),
}

/** Un écart entre deux fiches. `lacune` ne dit rien des personnes — c'est un trou d'entretien. */
export interface EcartComparaison {
  cle: string
  question: string
  groupe: string
  avis: (string | null)[]
  textes: (string | null)[]
  nature: 'divergence' | 'nuance' | 'lacune'
}

export interface Comparaison {
  personnes: { id: string; nom: string; prenom: string | null; statut: string; impression: number | null }[]
  reperes: { cle: string; libelle: string; valeurs: (string | number | null)[]; note: string }[]
  ecarts: EcartComparaison[]
  remarques: string[]
}

/** Le rendez-vous au planning, l'identité chiffrée, la comparaison. */
export const visitesExtrasApi = {
  /** Idempotent : rappuyer DÉPLACE le rendez-vous au lieu d'en semer un second. */
  poserAuPlanning: (entretienId: string) =>
    apiClient.post<{ entretien: Entretien; jalon: { id: string; titre: string; date_reelle: string | null } }>(
      `/emploi-domicile/entretiens/${entretienId}/planning`).then(r => r.data),

  retirerDuPlanning: (entretienId: string) =>
    apiClient.delete<{ entretien: Entretien }>(
      `/emploi-domicile/entretiens/${entretienId}/planning`).then(r => r.data),

  /** Enregistre n° de sécu et IBAN, CHIFFRÉS. Seuls les champs envoyés changent. */
  identite: (intervenantId: string, body: { numero_secu?: string | null; iban?: string | null }) =>
    apiClient.put<Intervenant>(
      `/emploi-domicile/intervenants/${intervenantId}/identite`, body).then(r => r.data),

  /**
   * Révèle UNE donnée en clair, à la demande. En POST et non en GET : un GET se met en
   * cache, entre dans l'historique et se rejoue en rechargeant la page.
   */
  reveler: (intervenantId: string, champ: 'numero_secu' | 'iban') =>
    apiClient.post<{ champ: string; valeur: string }>(
      `/emploi-domicile/intervenants/${intervenantId}/identite/reveler`, null,
      { params: { champ } }).then(r => r.data),

  comparer: (slug: string, ids: string[]) =>
    apiClient.get<Comparaison>(`/emploi-domicile/${slug}/comparaison`,
      { params: { ids: ids.join(',') } }).then(r => r.data),
}

// ─── Congés liés à la naissance (panneau du planning « Devenir parent ») ────────────────
// Deux gestes : SIMULER (enregistre les paramètres, ne touche pas à l'agenda) puis VALIDER
// (pose dans le planning, par parent et par type de congé).

export interface PeriodeConge {
  cle: string
  libelle: string
  debut: string
  fin: string
  jours: number
  obligatoire: boolean
  paye_par: string
  note: string | null
}

export interface EcheanceConge {
  cle: string
  libelle: string
  date: string
  note: string | null
  obligatoire: boolean
  /** Date déjà passée : un préavis manqué coûte le congé, pas un rappel à l'ordre. */
  depassee: boolean
  /** Jalon du préavis dans le planning (congé validé) — null tant que le congé n'est que simulé. */
  jalon_id?: string | null
  /** Employeur prévenu = jalon coché « fait » (même case que dans le planning). */
  prevenu?: boolean
  prevenu_le?: string | null
}

export interface PlanParentConges {
  periodes: PeriodeConge[]
  echeances: EcheanceConge[]
  alertes: { niveau: 'bloquant' | 'attention' | 'info'; message: string }[]
  reprise: string | null
}

/** Un parent × un type de congé : l'unité qui se valide, et qui porte un état. */
export interface GroupeConge {
  parent: 'mere' | 'coparent'
  type: string
  libelle: string
  /** simule = jamais posé · valide = posé et à jour · modifie = posé puis changé ·
   *  obsolete = posé mais sorti du plan. */
  etat: 'simule' | 'valide' | 'modifie' | 'obsolete'
  nb_poses: number
}

export interface Conges {
  parametres: {
    situation?: string
    naissance_reelle?: string | null
    mere?: Record<string, unknown>
    coparent?: Record<string, unknown>
  }
  terme: string | null
  /** Comptes Matothèque (adultes) parmi lesquels dire qui est la mère et qui est le co-parent. */
  personnes: { id: string; nom: string }[]
  situations: { cle: string; libelle: string; aide: string | null }[]
  regles: {
    verifie_le: string
    sources: { libelle: string; url: string }[]
    avertissement: string
    /** Dernier contrôle en ligne, lu en base (null = jamais lancé). */
    controle_en_ligne: ControleReglesConges | null
  }
  plan: {
    naissance: string | null
    previsionnel: boolean
    alertes: { niveau: string; message: string }[]
    mere: PlanParentConges
    coparent: PlanParentConges
  } | null
  agenda: { a_jour: boolean; groupes: GroupeConge[] }
  message?: string
}

/** Les règles du code face aux pages officielles : phrases témoins trouvées ou non. */
export interface ControleReglesConges {
  le: string
  regles_verifiees_le: string
  conforme: boolean
  absentes: number
  /** Phrases d'une page injoignable : ni présentes ni absentes. */
  non_verifiees: number
  /** Pages revues par l'administration après notre relevé. */
  pages_revues: number
  controles: { cle: string; libelle: string; url: string; ok: boolean | null }[]
  pages: { url: string; libelle: string; joignable: boolean; erreur: string | null;
           verifie_le_page: string | null; revue_depuis: boolean }[]
}

export interface CongesPatch {
  situation?: string
  naissance_reelle?: string | null
  mere?: Record<string, unknown>
  coparent?: Record<string, unknown>
}

export const congesApi = {
  lire: (slug: string) =>
    apiClient.get<Conges>(`/dossiers/${slug}/conges`).then(r => r.data),

  /** SIMULER : enregistre et recalcule. N'écrit rien dans l'agenda. */
  simuler: (slug: string, patch: CongesPatch) =>
    apiClient.put<Conges>(`/dossiers/${slug}/conges`, patch).then(r => r.data),

  /** VALIDER : pose dans le planning. Sans portée, tout est validé. */
  valider: (slug: string, portee?: { parents?: string[]; types?: string[] }) =>
    apiClient.post<Conges & { crees: number; mis_a_jour: number; retires: number }>(
      `/dossiers/${slug}/conges/agenda`, portee ?? {}).then(r => r.data),

  retirer: (slug: string, portee?: { parent?: string; type?: string }) =>
    apiClient.delete<Conges & { retires: number }>(
      `/dossiers/${slug}/conges/agenda`, { params: portee }).then(r => r.data),

  /** ACCÈS INTERNET — à n'appeler qu'après confirmation. Relit les pages officielles. */
  verifierRegles: () =>
    apiClient.post<ControleReglesConges>('/conges/regles/verification').then(r => r.data),
}

export const contratsApi = {
  lister: (intervenantId: string) =>
    apiClient.get<{
      intervenant: { id: string; nom: string; prenom: string | null; profil: string }
      bareme: { renseigne: boolean; verifie_le: string | null }
      contrats: Contrat[]
      // Les sources qui font foi : la trame générée est sérieuse mais n'est PAS un modèle
      // officiel, et il faut pouvoir comparer.
      sources: { libelle: string; url: string }[]
      avertissement: string
    }>(`/emploi-domicile/intervenants/${intervenantId}/contrats`).then(r => r.data),

  creer: (intervenantId: string, champs: Record<string, unknown> = {}) =>
    apiClient.post<Contrat>(`/emploi-domicile/intervenants/${intervenantId}/contrats`,
      { champs }).then(r => r.data),

  detail: (id: string) =>
    apiClient.get<Contrat>(`/emploi-domicile/contrats/${id}`).then(r => r.data),

  /** Les champs sont FUSIONNÉS : on envoie ce qui change, pas le formulaire entier. */
  modifier: (id: string, body: { champs?: Record<string, unknown>; statut?: string; texte?: string; titre?: string }) =>
    apiClient.patch<Contrat>(`/emploi-domicile/contrats/${id}`, body).then(r => r.data),

  /** Refuse (409) d'écraser un texte déjà corrigé sans `ecraser` — corrections préservées. */
  generer: (id: string, ecraser = false) =>
    apiClient.post<Contrat>(`/emploi-domicile/contrats/${id}/generer`, { ecraser })
      .then(r => r.data),

  /** Remplace jours, horaires et heures par ceux de la GRILLE de la fiche (409 si signé ou sans grille). */
  depuisGrille: (id: string) =>
    apiClient.post<Contrat & { repris: Record<string, string> }>(
      `/emploi-domicile/contrats/${id}/depuis-grille`).then(r => r.data),

  /** Remplit les champs ENCORE VIDES avec des valeurs plausibles — n'écrase aucune saisie. */
  exemple: (id: string) =>
    apiClient.post<Contrat & { champs_remplis: number }>(
      `/emploi-domicile/contrats/${id}/exemple`).then(r => r.data),

  supprimer: (id: string) =>
    apiClient.delete(`/emploi-domicile/contrats/${id}`).then(r => r.data),
}

/** Un mois du journal. `null` = **non saisi**, ce qui n'est pas la même chose que zéro. */
export interface MoisJournal {
  mois: number
  nom: string
  id: string | null
  heures: string | null
  jours_accueil: number | null
  repas: number | null
  km: string | null
  absences: number | null
  declare: boolean
  note: string | null
}

export interface Journal {
  contrat: { id: string; titre: string; profil: string; statut: string }
  annee: number
  annees_disponibles: number[]
  /** Toujours douze entrées, saisies ou non : c'est le trou qui informe. */
  mois: MoisJournal[]
  recapitulatif: {
    totaux: {
      heures: string; jours_accueil: number; repas: number; km: string
      absences: number; mois_saisis: number; mois_declares: number
    }
    heures_prevues: string | null
    ecart_heures: string | null
    montant_ecart: string | null
    salaire_annuel_prevu: string | null
    remarques: string[]
  }
}

/**
 * Journal mensuel — ce qui a RÉELLEMENT été fait, face au prévisionnel du contrat.
 *
 * Aucun bulletin de salaire n'en sort : il est édité par Pajemploi ou le CESU, et c'est lui
 * qui fait foi. Ce journal sert à remplir la déclaration, puis à solder la régularisation.
 */
export const journalApi = {
  lire: (contratId: string, annee?: number) =>
    apiClient.get<Journal>(`/emploi-domicile/contrats/${contratId}/journal`,
      { params: annee ? { annee } : undefined }).then(r => r.data),

  /** Seuls les champs ENVOYÉS changent : cocher « déclaré » n'efface pas les heures. */
  enregistrer: (contratId: string, annee: number, mois: number,
                body: Partial<Pick<MoisJournal, 'heures' | 'jours_accueil' | 'repas' | 'km' | 'absences' | 'declare' | 'note'>>) =>
    apiClient.put<Journal>(`/emploi-domicile/contrats/${contratId}/journal/${annee}/${mois}`, body)
      .then(r => r.data),

  /** Remet le mois à **non saisi** — pas à zéro. */
  vider: (contratId: string, annee: number, mois: number) =>
    apiClient.delete<Journal>(`/emploi-domicile/contrats/${contratId}/journal/${annee}/${mois}`)
      .then(r => r.data),
}

// ─── Scan → GED (scanners eSCL, profils, boîte à scans) ──────────────────────
// Cf. docs/plan-scan-vers-ged.md. Le scanner est piloté par le BACKEND (eSCL sur le LAN) ;
// l'UI ne fait que choisir un profil, lancer, suivre le job et confirmer un rangement.

export interface ScannerCapacites {
  modele: string; vitre: boolean; chargeur: boolean; recto_verso: boolean
  resolutions: number[]; couleurs: string[]; formats: string[]
  largeur_max?: number | null; hauteur_max?: number | null
}
export interface Scanner {
  id: string; nom: string; type: string; url: string; actif: boolean
  capacites: ScannerCapacites | null; dernier_test: string | null; dernier_etat: string | null
}
export interface ScannerInput { nom: string; url: string; actif?: boolean }
export interface ScanReglages {
  source?: 'vitre' | 'chargeur'; recto_verso?: boolean; couleur?: 'couleur' | 'gris' | 'nb'; dpi?: number
}
export interface ScanProfil {
  id: string; nom: string; icone: string | null; destination: string
  tags: string[]; mots_cles: string[]; modele_nom: string | null; reglages: ScanReglages
  scanner_id: string | null; classement: 'fixe' | 'ia_confirme'; position: number; actif: boolean
  /** Profil « à moi » (plan scans, phase 5) : id du propriétaire ; null = partagé. */
  proprietaire_id?: string | null
  /** Vu par la personne connectée : vrai si c'est son profil privé. */
  a_moi?: boolean
}
export type ScanProfilInput = Omit<ScanProfil, 'id' | 'proprietaire_id' | 'a_moi'> & { prive?: boolean }
export interface ScanProposition { profil_id: string; nom: string; score: number; raisons: string[] }
export interface ScanDocument {
  id: string; nom: string; chemin: string; statut: string; categorie: string | null; tags: string[]; resume: string
}
/** Proposition de rangement de l'IA (plan scans, phase 5) : locale (automatique) ou GECO (second avis). */
export interface ScanPropositionIA {
  reconnaissance: { type: string | null; emetteur: string | null; objet: string | null; date: string | null }
  profil_id: string | null; profil_nom: string | null
  destination: string | null; destination_rejetee: string | null
  nom: string | null; nom_par: 'ia' | 'gabarit' | null
  tags: string[]
  nouveau_profil: { nom: string; destination: string | null } | null
  confiance: number; raison: string
  par: 'local' | 'geco'; modele: string; cree_le: string
  pour_utilisateur_id: string | null
  mots_cles: { profil_id: string; nom: string } | null; accord_mots_cles: boolean
}
export interface ScanItem {
  id: string; statut: 'en_cours' | 'recu' | 'indexe' | 'range' | 'erreur'; origine: 'escl' | 'boite' | 'remarkable'
  nb_pages: number; erreur: string | null; reglages: ScanReglages
  created_at: string | null; range_at: string | null; profil_id: string | null; scanner_id: string | null
  document: ScanDocument | null; proposition: ScanProposition | null; pages_capturees?: number
  proposition_ia?: {
    local?: ScanPropositionIA; geco?: ScanPropositionIA
    /** Re-scan probable : un document déjà présent dont le texte ressemble à ce scan. */
    doublon?: { document_id: string; nom: string; chemin: string; similarite: number } | null
  } | null
  /** Proposition locale à jour, avec profil et dossier, confiance ≥ seuil réglé. */
  proposition_sure?: boolean
  utilisateur_id?: string | null
}
export interface ScanInbox {
  scans: ScanItem[]; nouveaux: number; boite_chemin: string
  propositions_en_file?: number; seuil_sure?: number
}

export const scanApi = {
  config: () => apiClient.get<{ boite_chemin: string; seuil_sure?: number }>('/scan/config').then(r => r.data),
  // Champ absent = inchangé (on peut n'envoyer que le seuil « proposition sûre », entre 0 et 1).
  setConfig: (body: { boite_chemin?: string; seuil_sure?: number }) =>
    apiClient.put<{ boite_chemin: string; seuil_sure?: number }>('/scan/config', body).then(r => r.data),

  scanners: () => apiClient.get<{ scanners: Scanner[] }>('/scan/scanners').then(r => r.data.scanners),
  creerScanner: (s: ScannerInput) => apiClient.post<Scanner>('/scan/scanners', s).then(r => r.data),
  modifierScanner: (id: string, s: ScannerInput) => apiClient.put<Scanner>(`/scan/scanners/${id}`, s).then(r => r.data),
  supprimerScanner: (id: string) => apiClient.delete(`/scan/scanners/${id}`).then(r => r.data),
  // Interroge l'appareil (capacités + statut) — long si l'adresse ne répond pas.
  testerScanner: (id: string) =>
    apiClientLong.post<{ ok: boolean; erreur?: string; capacites?: ScannerCapacites; statut?: { etat: string; chargeur: string | null }; scanner: Scanner }>(`/scan/scanners/${id}/test`).then(r => r.data),

  profils: () => apiClient.get<{ profils: ScanProfil[] }>('/scan/profils').then(r => r.data.profils),
  creerProfil: (p: ScanProfilInput) => apiClient.post<ScanProfil>('/scan/profils', p).then(r => r.data),
  modifierProfil: (id: string, p: ScanProfilInput) => apiClient.put<ScanProfil>(`/scan/profils/${id}`, p).then(r => r.data),
  supprimerProfil: (id: string) => apiClient.delete(`/scan/profils/${id}`).then(r => r.data),

  // Lance une capture (tâche durable). `finaliser` absent = déduit de la source (chargeur → oui).
  lancer: (body: { scanner_id: string; profil_id?: string | null; reglages?: ScanReglages; finaliser?: boolean }) =>
    apiClient.post<{ scan_id: string; job_id: string; finaliser: boolean }>('/scan/jobs', body).then(r => r.data),
  pageSuivante: (id: string) => apiClient.post<{ scan_id: string; job_id: string }>(`/scan/${id}/page-suivante`).then(r => r.data),
  terminer: (id: string) => apiClient.post<{ scan_id: string; job_id: string }>(`/scan/${id}/terminer`).then(r => r.data),

  inbox: (tout = false) =>
    apiClient.get<ScanInbox>('/scan/inbox', { params: { tout } }).then(r => r.data),
  // « Reproposer » (IA locale, tâche) ou « Demander l'avis de GECO » (calculé pendant la requête :
  // client long). Scan sensible : 409 `consentement_requis` tant que `consentement` n'est pas vrai.
  proposerIA: (id: string, body: { destination: 'local' | 'geco'; consentement?: boolean } = { destination: 'local' }) =>
    apiClientLong.post<{ scan_id: string; job_id?: string | null; deja_en_file?: boolean; par?: 'geco';
      proposition?: ScanPropositionIA | null; sensible?: boolean }>(`/scan/${id}/proposer-ia`, body).then(r => r.data),
  // Range d'un clic les propositions sûres (toujours un geste de l'utilisateur) ; `ids` = celles affichées.
  rangerSures: (ids: string[]) =>
    apiClient.post<{ jobs: { scan_id: string; job_id: string }[]; ignores: number }>('/scan/ranger-sures', { ids }).then(r => r.data),
  pageUrl: (id: string, n: number) => `/api/scan/${id}/pages/${n}`,
  ranger: (id: string, body: { profil_id?: string | null; nom?: string | null; dossier?: string | null }) =>
    apiClient.post<{ scan_id: string; job_id: string }>(`/scan/${id}/ranger`, body).then(r => r.data),
  retirer: (id: string) => apiClient.delete(`/scan/${id}`).then(r => r.data),
}


// ── Authentification (SSO du NAS) — plan d'authentification, étape 3 ─────────────────────────────

export interface AuthEtat {
  auth_active: boolean
  /** Origine (https://hôte) de la redirect_uri OIDC : la route TLS pour se connecter. null si non configuré. */
  adresse_connexion: string | null
  /** Lien du wiki (BookStack), pour le menu ; null si absent ou si personne n'est identifié. */
  wiki_url: string | null
  /** Adresse de Synology Photos (simple lien) ; null si non réglée ou si personne n'est identifié. */
  synology_photos_url?: string | null
  /** L'écran de connexion peut proposer « Recevoir un lien par mail ». */
  connexion_mail?: boolean
  utilisateur: AuthUtilisateur | null
  /** Présent pendant un accès de secours (authentification suspendue) : fin ISO. */
  suspension_jusqua?: string
  /** Présent quand l'authentification est éteinte (« authentification éteinte ») : l'API est ouverte sur le réseau. */
  alerte?: string
  /** Menus fermés à la personne connectée (plan menus par personne) ; vide pour un admin. */
  modules_fermes?: string[]
}

export interface PersonneAuth {
  id: string
  identifiant: string | null
  nom: string | null
  email: string | null
  role: 'admin' | 'utilisateur' | 'enfant'
  groupes: string[]
  bloque: boolean
  premiere_connexion: string | null
  derniere_connexion: string | null
  sessions: number
  /** Nombre de menus fermés à la personne (0 pour un admin). */
  modules_fermes?: number
}

/** Un menu de la personne, tel que l'écran « Menus et outils » le montre (GET /auth/utilisateurs/{id}/modules). */
export interface ModulePersonne {
  id: string
  libelle: string
  theme: string
  ferme: boolean
  /** Pourquoi la case est grisée (rôle) ; null = réglable. */
  raison: string | null
}
export interface ModulesPersonne {
  role: 'admin' | 'utilisateur' | 'enfant'
  /** Faux pour un administrateur : il a toujours tous les menus. */
  modifiable: boolean
  fermes: string[]
  modules: ModulePersonne[]
}

/** Ce qui est ouvert à une personne non administratrice (plan accès par dossier) : sans ouverture, rien. */
export type TypeOuverture = 'dossier' | 'categorie' | 'document'
export interface OuvertureAcces { id: string; type: TypeOuverture; valeur: string; cree_par: string | null; cree_le: string | null; /** Document seulement : son nom (null s'il a disparu de la GED). */ nom?: string | null }
export interface AccesPersonne {
  role: PersonneAuth['role']
  voit_tout: boolean
  ouvertures: OuvertureAcces[]
  apercu: { documents: number; detail: { type: TypeOuverture; valeur: string; documents: number }[] }
}
/** Une personne face à UN document : partagé directement (`ouverture_id`), ou déjà visible par son dossier / sa catégorie. */
export interface PartagePersonne { id: string; nom: string | null; role: PersonneAuth['role']; bloque: boolean; ouverture_id: string | null; par_regle: boolean }

export interface JetonAutomate {
  id: string
  nom: string
  role: 'admin' | 'utilisateur'
  /** `agent` = jeton de poste (agent du rangement), /api/agent seulement. */
  portee: 'lecture' | 'ecriture' | 'agent'
  createur: string | null
  cree: string | null
  derniere_utilisation: string | null
  expire: string | null
  revoque: string | null
  revoque_par: string | null
  /** Ni révoqué ni expiré. */
  actif: boolean
}

export interface NouveauJeton {
  nom: string
  role: 'admin' | 'utilisateur'
  portee: 'lecture' | 'ecriture'
  /** Obligatoire, 1 à 730 jours. */
  expire_jours: number
}

/** Un élément coché du périmètre GED d'un jeton : source entière, partage « <id source>:<partage> » ou catégorie. */
export interface PerimetreEntree {
  type: 'source' | 'partage' | 'categorie'
  valeur: string
}

export interface PerimetreJeton {
  jeton_id: string
  nom: string
  entrees: PerimetreEntree[]
  /** Aucun lieu coché : le jeton ne voit rien de la GED (refus par défaut). */
  vide: boolean
  resume: { source: number; partage: number; categorie: number }
  /** Documents visibles ; null = compte indisponible. */
  nb_documents: number | null
}

export interface ChoixPerimetre {
  sources: Array<{ id: string; libelle: string; type: string; hote: string | null; chemin_base: string | null; actif: boolean }>
  partages: Array<{ source_id: string; partage: string; suivi: boolean; personnel: boolean }>
  categories: Array<{ categorie: string; nb_documents: number }>
}

export const authApi = {
  /** URL de base de l'API (« /api » ou celle du .env) : l'écran de connexion en tire l'adresse du lien OIDC. */
  urlBase: (): string => apiClient.defaults.baseURL ?? '/api',
  me: () => apiClient.get<AuthEtat>('/auth/me').then(r => r.data),
  logout: () => apiClient.post<{ deconnecte: boolean; end_session_endpoint: string | null }>('/auth/logout').then(r => r.data),
  utilisateurs: () => apiClient.get<{ utilisateurs: PersonneAuth[] }>('/auth/utilisateurs').then(r => r.data.utilisateurs),
  deconnecter: (id: string) =>
    apiClient.post<{ sessions_supprimees: number }>(`/auth/utilisateurs/${id}/deconnecter`).then(r => r.data),
  bloquer: (id: string, bloque: boolean) =>
    apiClient.post<{ bloque: boolean; sessions_supprimees: number }>(`/auth/utilisateurs/${id}/bloquer`, { bloque }).then(r => r.data),
  // Ce qu'une personne voit, et « Partager avec… » d'un document
  acces: (id: string) => apiClient.get<AccesPersonne>(`/auth/utilisateurs/${id}/acces`).then(r => r.data),
  ouvrirAcces: (id: string, type: TypeOuverture, valeur: string) =>
    apiClient.post<OuvertureAcces>(`/auth/utilisateurs/${id}/acces`, { type, valeur }).then(r => r.data),
  fermerAcces: (id: string, ouvertureId: string) =>
    apiClient.delete<{ ferme: string }>(`/auth/utilisateurs/${id}/acces/${ouvertureId}`).then(r => r.data),
  // Menus et outils d'une personne (plan menus par personne, étape 3) : on enregistre ce qui est FERMÉ.
  modules: (id: string) => apiClient.get<ModulesPersonne>(`/auth/utilisateurs/${id}/modules`).then(r => r.data),
  reglerModules: (id: string, fermes: string[]) =>
    apiClient.put<ModulesPersonne>(`/auth/utilisateurs/${id}/modules`, { fermes }).then(r => r.data),
  partages: (documentId: string) =>
    apiClient.get<{ personnes: PartagePersonne[] }>(`/auth/utilisateurs/partages/${documentId}`).then(r => r.data.personnes),
  // Jetons d'automates (étape 4) — le jeton en clair n'est rendu QU'À la création.
  jetons: () => apiClient.get<{ jetons: JetonAutomate[] }>('/auth/jetons').then(r => r.data.jetons),
  creerJeton: (corps: NouveauJeton) =>
    apiClient.post<JetonAutomate & { jeton: string }>('/auth/jetons', corps).then(r => r.data),
  revoquerJeton: (id: string) => apiClient.post<JetonAutomate>(`/auth/jetons/${id}/revoquer`).then(r => r.data),
  // Périmètre GED d'un jeton (plan RAG ouvert aux applis, étape 2) : lieux cochés puis catégories, refus par défaut.
  perimetreJeton: (id: string) => apiClient.get<PerimetreJeton>(`/auth/jetons/${id}/perimetre`).then(r => r.data),
  remplacerPerimetreJeton: (id: string, entrees: PerimetreEntree[]) =>
    apiClient.put<PerimetreJeton>(`/auth/jetons/${id}/perimetre`, { entrees }).then(r => r.data),
  choixPerimetre: () => apiClient.get<ChoixPerimetre>('/auth/perimetre-ged/choix').then(r => r.data),
}

// ─── Agendas et contacts — comptes CalDAV / CardDAV (plan mails/agenda, D1, 25/11/2026) ──────────

export interface DavCollection {
  type: 'agenda' | 'carnet'
  nom: string
  url: string
  /** VEVENT (événements), VTODO (tâches)… — agendas seulement. */
  composants: string[]
}

export interface DavCompte {
  id: string
  libelle: string
  url_caldav: string | null
  url_carddav: string | null
  identifiant: string
  /** Le mot de passe n'est JAMAIS renvoyé : seulement s'il est enregistré. */
  secret_defini: boolean
  tls_verifier: boolean
  collections: DavCollection[]
  verifie_le: string | null
  erreur: string | null
}

export interface DavCompteInput {
  libelle: string
  url_caldav?: string | null
  url_carddav?: string | null
  identifiant: string
  secret?: string | null
  tls_verifier?: boolean
}

export const davApi = {
  lister: () => apiClient.get<{ comptes: DavCompte[] }>('/dav/comptes').then(r => r.data.comptes),
  creer: (body: DavCompteInput) => apiClient.post<DavCompte>('/dav/comptes', body).then(r => r.data),
  modifier: (id: string, body: Partial<DavCompteInput>) =>
    apiClient.patch<DavCompte>(`/dav/comptes/${id}`, body).then(r => r.data),
  supprimer: (id: string) => apiClient.delete(`/dav/comptes/${id}`).then(r => r.data),
  /** Un échec est une RÉPONSE (ok=false + motif), pas une erreur HTTP. */
  tester: (id: string) =>
    apiClient.post<{ ok: boolean; erreur: string | null; compte: DavCompte }>(`/dav/comptes/${id}/tester`)
      .then(r => r.data),
}

// ─── Boîtes mail (plan mails, étape 13, 25/11/2026) ─────────────────────────────────────────────

export interface FournisseurMail {
  cle: string
  nom: string
  imap_hote: string; imap_port: number; imap_chiffrement: 'ssl' | 'starttls'
  smtp_hote: string; smtp_port: number; smtp_chiffrement: 'ssl' | 'starttls'
  /** Microsoft : connexion OAuth obligatoire (pas encore branchée). */
  oauth: boolean
  /** Le fournisseur refuse le mot de passe habituel : il faut un mot de passe d'application. */
  mot_de_passe_application: boolean
  /** Serveur sur le réseau local (Synology MailPlus) : pas de sortie Internet. */
  local: boolean
  aide: string | null
}

export interface MailCompte {
  id: string
  fournisseur: string
  libelle: string
  adresse: string
  imap_hote: string; imap_port: number; imap_chiffrement: string; imap_verifier_tls: boolean
  identifiant: string
  secret_defini: boolean
  smtp_hote: string | null; smtp_port: number | null; smtp_chiffrement: string | null
  fenetre_jours: number
  etiquette_imap: boolean
  /** Signature ajoutée aux réponses envoyées depuis Matothèque (vide = le nom de la personne). */
  signature?: string
  /** Traitement automatique (A4) : la personne a ouvert cette boîte ; éteint, les suites restent « à blanc ». */
  traitement_auto?: boolean
  resume: { dossiers?: number; inbox?: number; smtp?: boolean }
  /** 'oauth_microsoft' : boîte connectée par OAuth (aucun mot de passe stocké). */
  auth?: string
  /** Dernière relève des en-têtes (étape 14), ou null si jamais relevée. */
  derniere_releve?: string | null
  verifie_le: string | null
  erreur: string | null
}

/** Fenêtre de rédaction (étape 16) : répondre, répondre à tous, transférer, nouveau mail. */
export type ModeRedaction = 'repondre' | 'tous' | 'transferer' | 'nouveau'

/** Ce qu'on envoie : `garder_pj` = joindre les pièces du mail transféré ; `fichiers` = pièces ajoutées. */
export interface MailRedige {
  a: string; cc: string; objet: string; texte: string; mode: ModeRedaction
  garder_pj?: boolean; fichiers?: File[]
}

/** Modèle de mail (étape 16) : un défaut du code (`defaut:<clé>`, retouchable, ↺) ou un modèle à soi. */
export interface MailModele {
  id: string
  cle_defaut: string | null
  a_moi: boolean
  /** Défaut retouché par la personne : ↺ le ramène au texte d'origine. */
  modifie: boolean
  nom: string
  objet: string
  texte: string
  defaut: { nom: string; objet: string; texte: string } | null
}

export interface MailModeles {
  modeles: MailModele[]
  marqueurs: { cle: string; libelle: string }[]
}

export interface MailModeleIn { nom: string; objet: string; texte: string }

function formulaireMail(m: MailRedige): FormData {
  const f = new FormData()
  f.append('a', m.a); f.append('cc', m.cc); f.append('objet', m.objet); f.append('texte', m.texte)
  f.append('mode', m.mode); f.append('garder_pj', m.garder_pj === false ? 'false' : 'true')
  for (const fichier of m.fichiers ?? []) f.append('fichiers', fichier, fichier.name)
  return f
}

export interface MailReponsePrete {
  mode: ModeRedaction
  a: string
  cc: string
  objet: string
  /** Transfert : les pièces jointes du mail d'origine (jointes par défaut). */
  pieces_origine: { nom: string; taille: number }[]
  personne: string
  /** Signature de la boîte, sinon le nom de la personne (décision R-1). */
  signature: string
  signature_de_la_boite: boolean
  /** La boîte a un serveur d'envoi (SMTP) : « Envoyer maintenant » est possible. */
  envoi_possible: boolean
  boite: { libelle: string; adresse: string }
}

export interface MailCompteInput {
  fournisseur: string; libelle: string; adresse: string
  imap_hote: string; imap_port: number; imap_chiffrement: 'ssl' | 'starttls'; imap_verifier_tls: boolean
  identifiant: string; secret: string
  smtp_hote?: string | null; smtp_port?: number | null; smtp_chiffrement?: 'ssl' | 'starttls' | null
  fenetre_jours?: number; etiquette_imap?: boolean
  /** Boîte commune : connecter quand même une adresse déjà connectée par quelqu'un d'autre (après confirmation). */
  malgre_doublon?: boolean
}

/** Droit d'un membre sur une boîte commune : chaque droit contient le précédent. */
export type DroitBoite = 'lecture' | 'traitement' | 'envoi'
export interface MembresBoite {
  membres: { utilisateur_id: string; nom: string; droit: DroitBoite }[]
  /** Adultes du foyer à qui la boîte peut encore être ouverte. */
  candidats: { id: string; nom: string }[]
}

export const mailApi = {
  /** Boîte commune (propriétaire seul) : qui a accès à ma boîte, et qui je peux ajouter. */
  membres: (id: string) => apiClient.get<MembresBoite>(`/mail/comptes/${id}/membres`).then(r => r.data),
  definirMembre: (id: string, utilisateurId: string, droit: DroitBoite) =>
    apiClient.put<MembresBoite>(`/mail/comptes/${id}/membres/${utilisateurId}`, { droit }).then(r => r.data),
  retirerMembre: (id: string, utilisateurId: string) =>
    apiClient.delete<MembresBoite>(`/mail/comptes/${id}/membres/${utilisateurId}`).then(r => r.data),
  fournisseurs: () => apiClient.get<{ fournisseurs: FournisseurMail[] }>('/mail/fournisseurs').then(r => r.data.fournisseurs),
  comptes: () => apiClient.get<{ comptes: MailCompte[] }>('/mail/comptes').then(r => r.data.comptes),
  /** Teste IMAP (+ SMTP) puis enregistre ; un échec n'enregistre rien (422 avec le motif). */
  connecter: (body: MailCompteInput) => apiClient.post<MailCompte>('/mail/comptes', body).then(r => r.data),
  tester: (id: string) =>
    apiClient.post<{ ok: boolean; erreur: string | null; compte: MailCompte }>(`/mail/comptes/${id}/tester`).then(r => r.data),
  supprimer: (id: string) => apiClient.delete(`/mail/comptes/${id}`).then(r => r.data),
  /** Réglages d'une boîte (libellé, fenêtre, signature des réponses…). */
  modifierCompte: (id: string, champs: { libelle?: string; fenetre_jours?: number; signature?: string; traitement_auto?: boolean }) =>
    apiClient.patch<MailCompte>(`/mail/comptes/${id}`, champs).then(r => r.data),
  /** Fenêtre « Répondre » (étapes 16/18) : à qui, objet, signature, envoi possible ? (mail relu en lecture seule) */
  preparerReponse: (id: string, mode: ModeRedaction = 'repondre') =>
    apiClientLong.get<MailReponsePrete>(`/mail/messages/${id}/reponse`, { params: { mode } }).then(r => r.data),
  /** Nouveau mail depuis une boîte : signature et serveur d'envoi. */
  preparerNouveau: (compteId: string) =>
    apiClient.get<MailReponsePrete>(`/mail/comptes/${compteId}/nouveau`).then(r => r.data),
  brouillonNouveau: (compteId: string, m: MailRedige) =>
    apiClientLong.post<{ dossier: string }>(`/mail/comptes/${compteId}/nouveau/brouillon`, formulaireMail(m))
      .then(r => r.data),
  envoyerNouveau: (compteId: string, m: MailRedige) =>
    apiClientLong.post<{ envoye: boolean; copie: string | null }>(`/mail/comptes/${compteId}/nouveau/envoyer`,
      formulaireMail(m)).then(r => r.data),
  /** « Rédiger » : texte proposé par l'IA LOCALE d'après la consigne. Rien n'est écrit ni envoyé. */
  redigerReponse: (id: string, consigne: string) =>
    apiClientLong.post<{ texte: string; modele: string; au_nom_de: string; le: string }>(
      `/mail/messages/${id}/reponse/rediger`, { consigne }).then(r => r.data),
  /** « Créer le brouillon » : déposé dans le dossier Brouillons de la boîte. */
  brouillonReponse: (id: string, m: MailRedige) =>
    apiClientLong.post<{ dossier: string }>(`/mail/messages/${id}/reponse/brouillon`, formulaireMail(m))
      .then(r => r.data),
  /** « Envoyer maintenant » : SMTP de la boîte, journalisé ; une réponse fait passer le mail « traité ». */
  envoyerReponse: (id: string, m: MailRedige) =>
    apiClientLong.post<{ envoye: boolean; copie: string | null; mail: MailResume }>(
      `/mail/messages/${id}/reponse/envoyer`, formulaireMail(m)).then(r => r.data),
  /** Modèles de mail de la personne (défauts + les siens) et marqueurs possibles. */
  modeles: () => apiClient.get<MailModeles>('/mail/modeles').then(r => r.data),
  creerModele: (m: MailModeleIn) =>
    apiClient.post<MailModeles & { id: string }>('/mail/modeles', m).then(r => r.data),
  /** `defaut:<clé>` → enregistre la version retouchée du défaut. */
  modifierModele: (id: string, m: MailModeleIn) =>
    apiClient.put<MailModeles>(`/mail/modeles/${encodeURIComponent(id)}`, m).then(r => r.data),
  /** Modèle à soi : supprimé. Défaut retouché : ↺ revient au texte par défaut. */
  supprimerModele: (id: string) =>
    apiClient.delete<MailModeles>(`/mail/modeles/${encodeURIComponent(id)}`).then(r => r.data),
  /** OAuth Microsoft (365 / Exchange / Outlook.com) : l'adresse de connexion Microsoft où envoyer le navigateur. */
  /** « Relever maintenant » : met une relève en file (le worker la fait). */
  relever: (id: string) => apiClient.post<{ en_file: boolean; deja?: boolean }>(`/mail/comptes/${id}/relever`).then(r => r.data),
  /** Bouton 🔄 de l'en-tête : relève toutes les boîtes de l'utilisateur. */
  releverTout: () => apiClient.post<{ boites: number; lancees: number }>('/mail/relever-tout').then(r => r.data),
  /** `malgreDoublon` : après l'alerte « déjà connectée par X », la personne veut quand même sa propre connexion. */
  demarrerMicrosoft: (malgreDoublon = false) => apiClient.get<{ url: string }>('/mail/oauth/microsoft/demarrer',
    { params: malgreDoublon ? { malgre_doublon: true } : undefined }).then(r => r.data.url),
  /** Mailjet (mailing, offre gratuite) — SORTIE INTERNET, à confirmer avant l'appel. */
  testerMailjet: () =>
    apiClient.post<{ ok: boolean; erreur?: string; expediteurs?: { adresse: string; etat: string }[] }>('/system/mailjet/tester')
      .then(r => r.data),
  // ─── Écran « Mes mails » (étape 15 + D2) ───
  /** `sansLettres` (M6) : tuiles comptées sans les lettres d'info, quand la personne les masque. */
  tableau: (compteId?: string, sansLettres = false) =>
    apiClient.get<MailTableau>('/mail/tableau', {
      params: { ...(compteId ? { compte_id: compteId } : {}), ...(sansLettres ? { sans_lettres: true } : {}) },
    }).then(r => r.data),
  messages: (f: MailFiltres = {}) =>
    apiClient.get<{ total: number; messages: MailResume[] }>('/mail/messages', { params: f }).then(r => r.data),
  /** Lecture sécurisée : corps relu sur la boîte (marque lu), HTML isolé, pièces jointes listées. */
  lire: (id: string) => apiClientLong.get<MailLecture>(`/mail/messages/${id}`).then(r => r.data),
  /** D5c / D6c : ce que l'IA locale propose depuis ce mail. Rien n'est créé. */
  proposerRdv: (id: string) =>
    apiClientLong.post<ReponseProposition<PropositionRdv>>(`/mail/messages/${id}/proposer`, { quoi: 'rdv' }).then(r => r.data),
  proposerTache: (id: string) =>
    apiClientLong.post<ReponseProposition<PropositionTache>>(`/mail/messages/${id}/proposer`, { quoi: 'tache' }).then(r => r.data),
  poserStatut: (id: string, statut: MailStatut | null) =>
    apiClient.patch<MailResume>(`/mail/messages/${id}`, { statut }).then(r => r.data),
  statutLot: (ids: string[], statut: MailStatut | null) =>
    apiClient.post<{ modifies: number }>('/mail/messages/statut', { ids, statut }).then(r => r.data),
  marquerLus: (ids: string[]) =>
    apiClientLong.post<{ marques: number; erreurs: string[] }>('/mail/messages/marquer-lus', { ids }).then(r => r.data),
  /** « Mes abonnements » (plan mails-tri-pj, M3) : lettres d'info regroupées par expéditeur. */
  abonnements: (compteId?: string) =>
    apiClient.get<{ total: number; abonnements: MailAbonnement[] }>('/mail/abonnements',
      { params: compteId ? { compte_id: compteId } : {} }).then(r => r.data),
  /** « Se désinscrire » : SORTIE INTERNET, toujours après l'accord de l'utilisateur (`confirme`). En un clic
   *  (RFC 8058) le serveur s'en charge ; sinon il rend le lien ou le mailto, que le navigateur ouvre. */
  desinscrire: (messageId: string) =>
    apiClientLong.post<{ mode: 'un_clic' | 'lien' | 'mailto'; fait?: boolean; statut_http?: number;
      url?: string | null; mailto?: string | null ; envoye_a?: string }>('/mail/abonnements/desinscrire',
      { message_id: messageId, confirme: true }).then(r => r.data),
  /** Étape 6 (écrire-boîte, B4) : désinscription d'une SÉLECTION, avec UNE confirmation — un résultat par ligne
   *  (fait, `lien` à finir dans le navigateur, ou `erreur`). Le `mailto:` est ENVOYÉ par le serveur depuis la boîte. */
  desinscrireLot: (messageIds: string[]) =>
    apiClientLong.post<{ faits: number; resultats: MailDesinscriptionResultat[] }>('/mail/abonnements/desinscrire-lot',
      { message_ids: messageIds, confirme: true }).then(r => r.data),
  /** Indésirables (M2) : `false` = « Ce n'est pas indésirable » (liste blanche de l'expéditeur), `true` =
   *  « Toujours indésirable » (liste noire). Les autres mails de l'expéditeur sont rejugés ; rien n'est
   *  déplacé dans la boîte. */
  jugerIndesirable: (id: string, indesirable: boolean) =>
    apiClient.post<{ liste: 'blanche' | 'noire'; motif: string; rejuges: number }>(
      `/mail/messages/${id}/indesirable`, { indesirable }).then(r => r.data),
  /** Tri (M4) : changer la catégorie (liste fermée D-10). Le tri du mail est figé et la correction sert
   *  d'exemple à l'IA locale ; rien n'est écrit dans la boîte. */
  poserCategorie: (id: string, categorie: string) =>
    apiClient.patch<MailResume>(`/mail/messages/${id}/categorie`, { categorie }).then(r => r.data),
  /** Pièces jointes à ranger (M5) : celles de mes boîtes (`a_ranger` par défaut), ou toutes celles d'un mail. */
  pieces: (params: { compte_id?: string; mail_id?: string; etat?: 'a_ranger' | 'range' | 'ignore' | 'tout' } = {}) =>
    apiClient.get<{ pieces: MailPiece[]; seuil: number; sures: number }>('/mail/pieces', { params }).then(r => r.data),
  /** La liste fermée où ranger : mes profils de rangement et leurs dossiers. */
  destinationsPieces: () =>
    apiClient.get<{ profils: MailPieceProfil[] }>('/mail/pieces/destinations').then(r => r.data.profils),
  /** « Ranger » : relue sur la boîte, examinée par l'antivirus, écrite dans le dossier, indexée (tâche de fond). */
  rangerPiece: (id: string, choix: { profil_id?: string; dossier?: string; nom?: string } = {}) =>
    apiClient.post<{ piece_id: string; job_id: string }>(`/mail/pieces/${id}/ranger`, choix).then(r => r.data),
  /** « Valider les PJ sûres (N) » : seules les PJ affichées et sûres sont rangées ; les autres sont laissées. */
  rangerPiecesSures: (ids: string[]) =>
    apiClient.post<{ jobs: { piece_id: string; job_id: string }[]; ignorees: number }>(
      '/mail/pieces/ranger-sures', { ids }).then(r => r.data),
  ignorerPiece: (id: string, ignorer = true) =>
    apiClient.post<MailPiece>(`/mail/pieces/${id}/ignorer`, { ignorer }).then(r => r.data),
  reproposerPiece: (id: string) =>
    apiClient.post<{ piece_id: string; job_id: string | null; deja_en_file: boolean }>(
      `/mail/pieces/${id}/proposer`).then(r => r.data),
  /** Traitement automatique (étape 2) : défaire une suite faite (statut proposé d'avant ; pièce en quarantaine,
   *  fiche retirée), ou « ne rien faire » d'une suite encore prévue. */
  annulerSuite: (id: string) => apiClient.post<MailSuiteAction>(`/mail/actions/${id}/annuler`).then(r => r.data),
  /** Étape 4 : le brouillon de réponse préparé par l'IA locale, pour l'ouvrir dans la fenêtre « Répondre ». */
  brouillonSuite: (id: string) => apiClient.get<MailBrouillonPrepare>(`/mail/actions/${id}/brouillon`).then(r => r.data),
  /** Étape 5, « Faire quand même » : une suite « à décider » est faite sur décision de la personne (seuil et règle
   *  de l'expéditeur déjà validé levés) — faite tout de suite, ou partie en tâche de fond. 409 si impossible. */
  faireSuite: (id: string) => apiClient.post<MailSuiteAction>(`/mail/actions/${id}/faire`).then(r => r.data),
  /** Archivage d'un mail dans la GED (plan mails-ecrire-boite, étape 2) : l'état et le dossier proposé (B7 : à côté des
   *  pièces jointes rangées, sinon <racine>/Mails/<Catégorie>/<AAAA>). */
  archivage: (id: string) => apiClient.get<MailArchivage>(`/mail/messages/${id}/archivage`).then(r => r.data),
  /** Dossiers du serveur (étape 1) : l'arbre de mes boîtes, ordre du serveur, compteurs du cache. */
  dossiers: (compteId?: string) =>
    apiClient.get<{ dossiers: MailDossier[] }>('/mail/dossiers', { params: compteId ? { compte_id: compteId } : {} })
      .then(r => r.data.dossiers),
  /** « Suivre ce dossier » (B5) : coché, une relève part ; décoché, ses mails quittent Matothèque (pas le serveur). */
  suivreDossier: (id: string, suivi: boolean) =>
    apiClient.patch<{ dossier: MailDossier; releve_lancee: boolean }>(`/mail/dossiers/${id}`, { suivi }).then(r => r.data),
  /** Étape 3 : déplacer des mails (d'UNE boîte) vers un dossier du serveur — `UID MOVE`, journalisé dans la suite
   *  de chaque mail (`classer_dossier`, annulable). 409 si le dossier a changé sur le serveur (relever d'abord). */
  deplacerMails: (ids: string[], dossierId: string) =>
    apiClient.post<{ deplaces: number; actions: MailSuiteAction[]; dossier: MailDossier }>('/mail/messages/deplacer', { ids, dossier_id: dossierId })
      .then(r => r.data),
  /** Étape 3 : créer un dossier sur le serveur (sous `parent_id` : sous-dossier, avec le séparateur du serveur). */
  creerDossier: (choix: { compte_id: string; libelle: string; parent_id?: string }) =>
    apiClient.post<{ dossier: MailDossier }>('/mail/dossiers', choix).then(r => r.data.dossier),
  /** Étape 3 : renommer un dossier (jamais un dossier à usage spécial) ; le cache et les sous-dossiers suivent. */
  renommerDossier: (id: string, libelle: string) =>
    apiClient.patch<{ dossier: MailDossier; releve_lancee: boolean }>(`/mail/dossiers/${id}`, { libelle }).then(r => r.data.dossier),
  /** Étape 3 : supprimer un dossier VIDE du serveur (409 s'il contient des mails ou des sous-dossiers). */
  supprimerDossier: (id: string) => apiClient.delete<{ supprime: string }>(`/mail/dossiers/${id}`).then(r => r.data),
  /** Étape 4 (B1) : « Supprimer » = mettre dans la CORBEILLE DU SERVEUR (déplacement journalisé `supprimer`, annulable). */
  supprimerMails: (ids: string[]) =>
    apiClient.post<{ supprimes: number; actions: MailSuiteAction[]; dossier: MailDossier }>('/mail/messages/supprimer', { ids }).then(r => r.data),
  /** Étape 4 : sortir des mails de la corbeille (retour au dossier d'origine, sinon la réception). */
  restaurerMails: (ids: string[]) => apiClient.post<{ restaures: number }>('/mail/messages/restaurer', { ids }).then(r => r.data),
  /** Étape 4 : IRRÉVERSIBLE — mails de la corbeille seulement ; `confirmation` = « SUPPRIMER » dès deux mails. */
  supprimerDefinitivement: (ids: string[], confirmation?: string) =>
    apiClient.post<{ supprimes: number; traces: MailTraceSuppression[] }>('/mail/messages/supprimer-definitivement', { ids, confirmation }).then(r => r.data),
  /** Étape 4 : vider la corbeille du serveur (tout, ou plus vieux que `jours`) ; confirmation « SUPPRIMER » toujours. */
  viderCorbeille: (dossierId: string, choix: { jours?: number; confirmation: string }) =>
    apiClient.post<{ supprimes: number; gardes: number; motifs: string; traces: number }>(`/mail/dossiers/${dossierId}/vider`, choix).then(r => r.data),
  /** Étape 4 : les suppressions définitives des 30 derniers jours (quand, par qui, quel mail). */
  tracesCorbeille: (compteId?: string) =>
    apiClient.get<{ traces: MailTraceSuppression[]; jours: number }>('/mail/corbeille/traces', { params: compteId ? { compte_id: compteId } : {} }).then(r => r.data),
  /** « Archiver dans la GED » : relu sur la boîte, antivirus, écrit, indexé (tâche de fond). 409 si déjà archivé. */
  archiver: (id: string, choix: { profil_id?: string; dossier?: string; nom?: string } = {}) =>
    apiClient.post<{ archive: MailArchive; job_id: string }>(`/mail/messages/${id}/archiver`, choix).then(r => r.data),
  /** Défaire un archivage : fichier en quarantaine à côté de son dossier, fiche retirée. */
  annulerArchive: (id: string) => apiClient.post<{ archive: MailArchive }>(`/mail/archives/${id}/annuler`).then(r => r.data),
}

export type MailPieceStatut = 'a_proposer' | 'a_ranger' | 'en_cours' | 'range' | 'ignore' | 'refuse'

/** Proposition de rangement d'une PJ : même contrat que celle d'un scan (profil, dossier de la liste fermée,
 *  nom, tags, confiance), plus `deja` (même contenu déjà dans la GED) et `proche` (texte presque identique). */
export interface MailPieceProposition {
  reconnaissance?: { type: string | null; emetteur: string | null; objet: string | null; date: string | null }
  profil_id?: string | null
  profil_nom?: string | null
  destination?: string | null
  destination_rejetee?: string | null
  nom?: string | null
  tags?: string[]
  confiance?: number
  raison?: string
  deja?: { document_id: string; nom: string; chemin: string }
  proche?: { document_id: string; nom: string; chemin: string; similarite: number }
}

export interface MailPiece {
  id: string
  compte_id: string
  mail_id: string | null
  nom: string
  type: string | null
  taille: number | null
  expediteur: string | null
  objet: string | null
  date_mail: string | null
  statut: MailPieceStatut
  proposition: MailPieceProposition | null
  erreur: string | null
  document_id: string | null
  chemin: string | null
  range_le: string | null
  /** Rangeable par « Valider les PJ sûres » (seuil des scans, pas de document presque identique). */
  sure: boolean
}

export interface MailPieceProfil {
  id: string
  nom: string
  /** Le dossier du profil d'abord, puis ses sous-dossiers réels. */
  dossiers: string[]
}

export interface MailAbonnement {
  compte_id: string
  expediteur: string | null
  expediteur_nom: string | null
  nb: number
  non_lus: number
  dernier: string | null
  dernier_objet: string | null
  desinscription: { un_clic: boolean; lien: boolean; mailto: boolean } | null
  /** Mail porteur du lien de désinscription (à passer à `desinscrire`). */
  message_id: string | null
  ids: string[]
  /** Étape 6 (écrire-boîte) : une suite « se désinscrire » attend votre décision (lettres jamais ouvertes). */
  a_decider?: boolean
  /** Étape 6 : désinscription déjà faite depuis Matothèque (date ISO), et comment. */
  desabonne_le?: string | null
  desabonne_mode?: 'un_clic' | 'mailto' | 'lien' | null
}

/** Résultat d'une ligne de `desinscrireLot`. */
export interface MailDesinscriptionResultat {
  message_id: string
  expediteur: string | null
  mode: 'un_clic' | 'lien' | 'mailto' | null
  fait: boolean
  statut_http?: number
  envoye_a?: string
  url?: string | null
  erreur?: string
}

export type MailStatut = 'a_traiter' | 'a_repondre' | 'traite'

/** Le mail d'où vient un RDV ou une tâche (D5c / D6c). `mail_id` nul : le mail a quitté le cache des mails. */
/** Un mail archivé (.eml) dans la GED (plan mails-ecrire-boite, étape 2). */
export interface MailArchive {
  id: string
  mail_id: string | null
  statut: 'en_cours' | 'archive' | 'erreur' | 'annule'
  dossier: string | null
  nom: string | null
  chemin: string | null
  document_id: string | null
  erreur: string | null
  archive_le: string | null
}

export interface MailArchivage {
  archive: MailArchive | null
  dossier_propose: string | null
  /** `pieces` : à côté des pièces jointes rangées ; `racine` : sous la racine réglée ; `aucun` : à choisir. */
  origine: 'pieces' | 'racine' | 'aucun'
  nom_propose: string
  racine_reglee: boolean
}

export interface LienMail {
  mail_id: string | null
  objet: string | null
  expediteur: string | null
  expediteur_nom: string | null
  /** Étape 3 du traitement automatique : créé par Matothèque seule, pas par un clic — « proposé ». */
  propose?: boolean
}

/** Ce que l'IA locale propose depuis un mail (D5c / D6c) : valeurs LOCALES, prêtes pour le formulaire. */
export interface PropositionRdv {
  titre: string
  journee: boolean
  jour: string | null
  jour_fin: string | null
  heure: string | null
  heure_fin: string | null
  lieu: string | null
  /** Finit toujours par la ligne « Depuis le mail … ». */
  note: string
  trouve: boolean
}

export interface PropositionTache {
  titre: string
  echeance: string | null
  /** 0 aucune, 1 haute, 5 normale, 9 basse (iCalendar). */
  priorite: number
  note: string
  trouve: boolean
}

export interface ReponseProposition<P> {
  proposition: P
  /** Faux : l'IA n'a rien pu proposer (muette, GECO refusé) ; `motif` dit pourquoi. */
  ia: boolean
  motif: string | null
  modele: string | null
  mail: { id: string; objet: string | null; expediteur: string | null; expediteur_nom: string | null }
}

/** Une suite prévue pour un mail (traitement automatique, étape 1) : ce que Matothèque ferait, pourquoi, et son état. */
export interface MailSuiteAction {
  id: string
  action: 'ranger_piece' | 'creer_tache' | 'proposer_rdv' | 'preparer_reponse' | 'marquer_traite' | 'classer_dossier'
    | 'supprimer' | 'supprimer_definitivement' | 'archiver_ged' | 'desinscrire' | 'marquer_indesirable' | string
  libelle: string
  cible: string | null
  raison: string | null
  confiance: number | null
  /** `en_cours` : le rangement de la pièce est en file (étape 2) ; `faite` : annulable. */
  etat: 'prevue' | 'a_decider' | 'en_cours' | 'faite' | 'annulee'
  /** `a_blanc` : montrée, jamais faite (mode global, catégorie fermée ou boîte non ouverte) ; `actif` : sera faite ;
   *  `manuel` : geste de la personne (déplacer un mail, étape 3 d'écrire-boîte), journalisé pour pouvoir l'annuler. */
  mode: 'a_blanc' | 'actif' | 'manuel'
  faite_le: string | null
  annulee_le: string | null
  /** Étape 3 : la tâche ou le RDV créé par cette suite (seulement quand elle est faite). */
  objet?: { quoi: 'tache' | 'rdv' | string | null; titre: string | null; date: string | null; id: string | null } | null
  /** Étape 4 : le brouillon de réponse préparé par l'IA locale (seulement quand la suite est faite) — le texte
   *  entier se lit par `mailApi.brouillonSuite`. */
  brouillon?: { redige_le: string | null; modele: string | null; apercu: string } | null
}

/** Le brouillon préparé par Matothèque (étape 4) : gardé dans Matothèque, jamais dans la boîte (A3). `depasse` :
 *  un mail plus récent du même expéditeur, sur le même objet, est arrivé depuis. */
export interface MailBrouillonPrepare {
  texte: string
  modele: string | null
  au_nom_de: string | null
  redige_le: string | null
  a: string | null
  objet: string | null
  mail_id: string | null
  depasse: { date: string | null; objet: string | null } | null
}

export interface MailResume {
  id: string
  /** RDV / tâches déjà créés depuis ce mail (D5c / D6c). */
  liens?: ('rdv' | 'tache')[]
  /** Suite prévue par le traitement automatique (étape 1), avec sa raison. */
  suite?: MailSuiteAction[]
  /** Archivage dans la GED (plan mails-ecrire-boite, étape 2) : le .eml en cours, écrit, ou en erreur ; absent sinon. */
  archive?: MailArchive | null
  compte_id: string
  expediteur: string | null
  expediteur_nom: string | null
  destinataires: string | null
  objet: string | null
  date: string | null
  lu: boolean
  a_pj: boolean
  /** Nombre de vraies pièces jointes (M6) ; null = mail relevé avant leur inventaire (icône seule). */
  nb_pj?: number | null
  taille: number | null
  statut: MailStatut | null
  /** Qui a posé le statut (nom affiché) — utile pour une boîte commune. */
  statut_par: string | null
  statut_le: string | null
  /** Tri (M3+) : catégorie de la liste fermée (`lettres_info`, `information`…) et pourquoi. */
  categorie?: string | null
  tri_raison?: string | null
  /** Qui a posé la catégorie (M4) : `regle`, `ia` (IA locale), `utilisateur` (figé), `ia_echec`. */
  categorie_par?: 'regle' | 'ia' | 'utilisateur' | 'ia_echec' | null
  /** Statut PROPOSÉ par une règle ou l'IA locale (M4), distinct du statut posé à la main. */
  statut_propose?: 'a_traiter' | 'a_repondre' | 'traite' | null
  desinscription?: boolean
  /** Indésirables (M2) : dossier d'origine (`INBOX` ou `Spam` du fournisseur), verdict, qui l'a rendu, pourquoi. */
  dossier?: string
  indesirable?: boolean | null
  indesirable_par?: 'regle' | 'douteux' | 'ia' | 'ia_echec' | 'utilisateur' | null
  indesirable_raison?: string | null
}

export interface MailFiltres {
  compte_id?: string
  /** Statut affiché (posé, sinon proposé — M4) ; 'sans' = aucun ; 'proposes' = proposé, pas encore confirmé. */
  statut?: MailStatut | 'sans' | 'proposes'
  non_lus?: boolean
  q?: string
  limite?: number
  decalage?: number
  /** Seulement les indésirables (tuile « Indésirables », M2) au lieu de la vue principale. */
  indesirables?: boolean
  /** Catégorie de la liste fermée (M6) ; 'sans' = pas encore triée. */
  categorie?: string
  /** Vue principale sans les lettres d'info (M6, au choix) — ignoré quand `categorie` est donnée. */
  sans_lettres?: boolean
  /** Seulement les mails dont une suite prévue attend la décision de la personne (tuile « À décider »). */
  a_decider?: boolean
  /** Un dossier du serveur (plan mails-ecrire-boite, étape 1) : la liste montre ce dossier-là, à la place de la vue principale. */
  dossier?: string
}

/** Un dossier IMAP d'une boîte (étape 1), tel que `LIST` le donne à chaque relève. Décision B5 : seuls les dossiers
 *  `suivi` sont relevés ; la réception et le Spam le sont toujours (`toujours_suivi`). `usage` = attribut RFC 6154. */
/** Trace d'un mail supprimé définitivement (plan mails-ecrire-boite, étape 4) : gardée 30 jours, sans le mail. */
export interface MailTraceSuppression {
  id: string
  objet: string | null
  expediteur: string | null
  categorie: string | null
  dossier: string | null
  message_id: string | null
  date: string | null
  faite_le: string | null
  par: string | null
  raison: string | null
}

export interface MailDossier {
  id: string
  compte_id: string
  /** Nom serveur (UTF-7 modifié, tel quel) ; `chemin` et `libelle` sont lisibles. */
  nom: string
  chemin: string
  libelle: string
  parent_nom: string | null
  delimiteur: string | null
  usage: 'inbox' | 'trash' | 'junk' | 'archive' | 'sent' | 'drafts' | 'flagged' | 'all' | 'important' | null
  /** Faux pour un dossier qui ne contient que des sous-dossiers (`\Noselect`). */
  selectionnable: boolean
  suivi: boolean
  toujours_suivi: boolean
  rang: number | null
  /** Compteurs du cache (mails relevés), pas du serveur : 0 pour un dossier non suivi. */
  nb: number
  non_lus: number
  vu_le: string | null
}

export interface MailTableau {
  boites: { id: string; libelle: string; adresse: string; fournisseur: string; fenetre_jours: number;
            erreur: string | null; derniere_releve: string | null
            /** Boîte commune : mon droit sur cette boîte, et le nom de son propriétaire si ce n'est pas moi. */
            droit?: DroitBoite | 'proprietaire' | null; proprietaire?: string | null }[]
  compteurs: { total: number; non_lus: number; a_traiter: number; a_repondre: number; traites: number
    /** Dossier Spam du fournisseur (M1b) et lettres d'info de la réception (M3). */
    spam?: number; lettres_info?: number
    /** Indésirables à revoir, et douteux que l'IA locale n'a pas encore tranchés (M2). */
    indesirables?: number; douteux?: number
    /** Tri (M4) : proposés pas encore confirmés, et mails que l'IA locale n'a pas encore triés. */
    proposes?: number; a_trier?: number
    /** Vue remplie (M6) : catégorie « Prioritaire ». */
    prioritaires?: number
    /** Pièces jointes pas encore rangées ni ignorées (M5). */
    pj_a_ranger?: number
    /** Traitement automatique (étape 1) : mails dont une suite attend la personne. */
    a_decider?: number }
  /** Traitement automatique : le mode global et les boîtes que leur personne a ouvertes (A4). */
  traitement_auto?: { mode: 'eteint' | 'a_blanc' | 'actif'; boites_ouvertes: string[] }
  /** Puces de catégories (M6) : nombre de mails par catégorie dans la vue principale ; 'sans' = pas triés. */
  categories?: Record<string, number>
  fenetre_jours: number
}

export interface MailLecture extends MailResume {
  boite: { libelle: string; adresse: string }
  contenu: {
    de: string; a: string; cc: string; objet: string; date: string; message_id: string
    texte: string | null
    /** HTML autonome, déjà nettoyé et sous politique de sécurité de contenu : à afficher dans une iframe sandbox. */
    html: string | null
    images_bloquees: number
    pieces: { nom: string; type: string; taille: number }[]
  }
}

// ─── Contacts (plan mails/agenda, D4) : base commune sur le serveur CardDAV ───

export interface Contact {
  id: string
  dav_compte_id: string
  carnet_url: string
  carnet_nom: string | null
  nom_affiche: string
  prenom: string | null
  nom: string | null
  organisation: string | null
  emails: string[]
  telephones: string[]
  adresses: string[]
  anniversaire: string | null
  note: string | null
}

export interface ContactChamps {
  nom_affiche?: string | null
  prenom?: string | null
  nom?: string | null
  organisation?: string | null
  emails: string[]
  telephones: string[]
  adresses: string[]
  anniversaire?: string | null
  note?: string | null
}

export interface ContactsListe {
  total: number
  contacts: Contact[]
  comptes: { id: string; libelle: string; carnets: { url: string; nom: string | null }[]
             synchro_le: string | null; erreur: string | null }[]
}

/** Ce qui est relié à une fiche par son e-mail ou son téléphone (fin de D4) — calculé, rien de stocké. */
export interface ContactLiens {
  intervenants: { id: string; nom: string; prenom: string | null; profil: string; statut: string; raisons: string[]
                  dossier: { slug: string; titre: string } }[]
  dossiers: { slug: string; titre: string }[]
  mails: { id: string; objet: string | null; date: string | null; statut: string | null }[]
  nb_mails: number
}

export const contactsApi = {
  lister: (q?: string) =>
    apiClient.get<ContactsListe>('/contacts', { params: q ? { q, limite: 1000 } : { limite: 1000 } }).then(r => r.data),
  /** « Qui est cet expéditeur ? » — null = expéditeur inconnu. */
  parEmail: (adresse: string) =>
    apiClient.get<{ contact: Contact | null }>('/contacts/par-email', { params: { adresse } }).then(r => r.data.contact),
  /** Intervenants Nounou (et leur dossier), derniers mails reçus : ce qui porte l'e-mail ou le téléphone de la fiche. */
  liens: (id: string) => apiClient.get<ContactLiens>(`/contacts/${id}/liens`).then(r => r.data),
  /** « Cette personne est-elle dans mes contacts ? » — par e-mail ou téléphone. */
  correspondance: (p: { email?: string | null; telephone?: string | null }) =>
    apiClient.get<{ contacts: (Contact & { raisons: string[] })[] }>('/contacts/correspondance', {
      params: { ...(p.email ? { email: p.email } : {}), ...(p.telephone ? { telephone: p.telephone } : {}) },
    }).then(r => r.data.contacts),
  doublons: () =>
    apiClient.get<{ groupes: { raisons: string[]; contacts: Contact[] }[] }>('/contacts/doublons').then(r => r.data.groupes),
  synchroniser: () =>
    apiClientLong.post<{ resultats: { compte: string; erreur?: string; ajoutes?: number; modifies?: number; retires?: number }[] }>(
      '/contacts/synchroniser').then(r => r.data.resultats),
  /** Écrit la fiche sur le serveur DAV (donc visible sur Android), puis dans la copie locale. */
  creer: (carnetUrl: string, champs: ContactChamps) =>
    apiClient.post<Contact>('/contacts', { carnet_url: carnetUrl, ...champs }).then(r => r.data),
  modifier: (id: string, champs: ContactChamps) => apiClient.patch<Contact>(`/contacts/${id}`, champs).then(r => r.data),
  supprimer: (id: string) => apiClient.delete(`/contacts/${id}`).then(r => r.data),
  /** Fusion DÉCIDÉE : `garder` reçoit ce que `retirer` avait en plus ; `retirer` est supprimée. */
  fusionner: (garder: string, retirer: string) =>
    apiClient.post<Contact>('/contacts/fusionner', { garder, retirer }).then(r => r.data),
}

// ─── Agenda unique (plan mails/agenda, D5) ───

export interface AgendaSource {
  id: string
  type: 'caldav' | 'ics'
  libelle: string
  couleur: string
  actif: boolean
  /** L'« agenda Matothèque » : là où s'écrivent les rendez-vous créés ici. */
  ecriture: boolean
  /** Agenda CalDAV ouvert, en plus, aux rendez-vous créés ici (on le choisit à la création). */
  inscriptible?: boolean
  dav_compte_id: string | null
  url: string | null
  intervalle_minutes: number
  erreur: string | null
  derniere_synchro: string | null
  /** Dossiers dont les jalons datés sont publiés dans cet agenda (agenda Matothèque seulement). */
  jalons_dossiers: string[]
  /** Agenda CalDAV relu par son lien iCal (l'écriture reste en CalDAV). Le lien, secret, n'est jamais rendu. */
  lecture_ical?: boolean
}

export interface AgendaDisponible { dav_compte_id: string; compte: string; url: string; nom: string | null }
/** Dossier qui a des jalons : `jalons_dates` = ceux à date précise, les seuls publiés dans l'agenda (D5b). */
export interface AgendaDossier { id: string; titre: string; jalons_dates: number }

export interface AgendaEvenement {
  id: string
  source_id: string
  source: string
  couleur: string
  titre: string
  /** Instants ISO (UTC). Journée entière : début à 00:00 UTC du jour, fin = lendemain du dernier jour. */
  debut: string
  fin: string
  journee: boolean
  recurrent: boolean
  lieu: string | null
  description: string | null
  supprimable: boolean
  /** Modifiable ici : agenda Matothèque, RDV non répété, pas un jalon de dossier. */
  modifiable?: boolean
  /** Jalon d'un dossier publié par Matothèque : il se modifie dans le dossier. */
  jalon?: boolean
  /** Organisateur + invités, reliés à MES contacts par e-mail (`contact_id`), `moi` = une de mes adresses. */
  participants?: AgendaParticipant[]
  /** D5c : le mail d'où vient ce RDV. */
  mail?: LienMail | null
}

export interface AgendaParticipant {
  nom: string | null
  email: string | null
  organisateur: boolean
  /** accepte | refuse | peut-etre | en-attente | null */
  reponse: string | null
  moi: boolean
  contact_id: string | null
  contact_nom: string | null
}

export interface AgendaEvenementIn {
  titre: string
  journee: boolean
  /** Journée entière : « AAAA-MM-JJ » (fin incluse) ; sinon instants ISO avec fuseau. */
  debut: string
  fin: string
  lieu?: string | null
  description?: string | null
  /** D5c : RDV créé depuis ce mail (le lien est gardé). */
  mail_id?: string | null
  /** Agenda où poser le RDV (ouvert à l'écriture) ; absent = l'agenda Matothèque. Ignoré à la modification. */
  source_id?: string | null
}

export const agendaApi = {
  sources: () =>
    apiClient.get<{ sources: AgendaSource[]; disponibles: AgendaDisponible[]; dossiers: AgendaDossier[] }>('/agenda/sources')
      .then(r => r.data),
  /** SORTIE INTERNET (agenda Gmail…) : à faire confirmer avant l'appel. */
  ajouterIcs: (libelle: string, url: string, intervalle_minutes = 60) =>
    apiClientLong.post<AgendaSource>('/agenda/sources/ics', { libelle, url, intervalle_minutes }).then(r => r.data),
  ajouterCaldav: (dav_compte_id: string, url: string, libelle?: string) =>
    apiClientLong.post<AgendaSource>('/agenda/sources/caldav', { dav_compte_id, url, libelle }).then(r => r.data),
  modifier: (id: string, champs: Partial<Pick<AgendaSource,
    'libelle' | 'couleur' | 'actif' | 'ecriture' | 'inscriptible' | 'intervalle_minutes' | 'jalons_dossiers'>>) =>
    apiClient.patch<AgendaSource>(`/agenda/sources/${id}`, champs).then(r => r.data),
  retirer: (id: string) => apiClient.delete(`/agenda/sources/${id}`).then(r => r.data),
  /** Relire un agenda CalDAV par son lien iCal ('' = revenir à la relecture CalDAV). SORTIE INTERNET : à confirmer. */
  lectureIcal: (id: string, url: string) =>
    apiClientLong.put<AgendaSource & { erreur: string | null }>(`/agenda/sources/${id}/lecture-ical`, { url })
      .then(r => r.data),
  synchroniserSource: (id: string) =>
    apiClientLong.post<{ ok: boolean; erreur: string | null; source: AgendaSource }>(`/agenda/sources/${id}/synchroniser`)
      .then(r => r.data),
  synchroniser: () =>
    apiClientLong.post<{ resultats: { source: string; erreur: string | null }[] }>('/agenda/synchroniser').then(r => r.data.resultats),
  /** Les RDV de mes agendas + les anniversaires de mes contacts (`source_id` = « anniversaires »). */
  evenements: (debut: Date, fin: Date) =>
    apiClient.get<{ evenements: AgendaEvenement[]; anniversaires: boolean }>('/agenda/evenements', {
      params: { debut: debut.toISOString(), fin: fin.toISOString() },
    }).then(r => r.data),
  /** Les RDV où ce contact figure (organisateur ou invité) : 10 prochains, 5 derniers. */
  duContact: (contactId: string) =>
    apiClient.get<{ a_venir: AgendaEvenement[]; passes: AgendaEvenement[] }>(`/agenda/contact/${contactId}`)
      .then(r => r.data),
  /** Écrit le RDV dans l'agenda Matothèque (Synology) : il apparaît sur le téléphone. */
  creer: (ev: AgendaEvenementIn) => apiClientLong.post<AgendaEvenement>('/agenda/evenements', ev).then(r => r.data),
  /** Réécrit le RDV sur le serveur (alarmes, participants posés ailleurs gardés) ; 409 s'il a changé entre-temps. */
  modifierEvenement: (id: string, ev: AgendaEvenementIn) =>
    apiClientLong.put<AgendaEvenement>(`/agenda/evenements/${id}`, ev).then(r => r.data),
  supprimer: (id: string) => apiClientLong.delete(`/agenda/evenements/${id}`).then(r => r.data),
}

// ─── Tâches (plan mails/agenda, D6) ────────────────────────────────────────────────────
/** Liste de tâches = collection CalDAV à VTODO d'un compte DAV (Synology) ; HA et le téléphone y cochent les mêmes. */
export interface TacheListe {
  id: string
  libelle: string
  couleur: string
  actif: boolean
  /** Liste où tombe une tâche ajoutée sans liste précisée. */
  defaut: boolean
  dav_compte_id: string
  compte: string | null
  url: string
  erreur: string | null
  derniere_synchro: string | null
  /** Adresse CalDAV du compte et identifiant (jamais le mot de passe) : pour brancher Home Assistant. */
  url_caldav?: string | null
  identifiant?: string | null
}
export interface TacheListeDisponible { dav_compte_id: string; compte: string; url: string; nom: string | null }

export interface Tache {
  id: string
  liste_id: string
  liste: string
  couleur: string
  titre: string
  description: string | null
  /** Instant ISO (UTC) ; échéance « jour » : 00:00 UTC du jour (`echeance_journee`). */
  echeance: string | null
  echeance_journee: boolean
  /** 0 aucune, 1 la plus haute … 9 la plus basse (iCalendar). */
  priorite: number
  statut: string
  fait: boolean
  termine_le: string | null
  recurrent: boolean
  /** Faux pour une tâche répétée : elle se modifie depuis l'appli de tâches. */
  modifiable: boolean
  /** D6c : le mail d'où vient cette tâche. */
  mail?: LienMail | null
}
export interface TacheIn {
  titre: string
  liste_id?: string | null
  /** « AAAA-MM-JJ » ou instant ISO avec fuseau ; null = sans échéance. */
  echeance?: string | null
  priorite?: number
  description?: string | null
  /** D6c : tâche créée depuis ce mail (le lien est gardé). */
  mail_id?: string | null
}

export const tachesApi = {
  listes: () =>
    apiClient.get<{ listes: TacheListe[]; disponibles: TacheListeDisponible[] }>('/taches/listes').then(r => r.data),
  ajouterListe: (dav_compte_id: string, url: string, libelle?: string) =>
    apiClientLong.post<TacheListe & { erreur: string | null }>('/taches/listes', { dav_compte_id, url, libelle })
      .then(r => r.data),
  modifierListe: (id: string, champs: Partial<Pick<TacheListe, 'libelle' | 'couleur' | 'actif' | 'defaut'>>) =>
    apiClient.patch<TacheListe>(`/taches/listes/${id}`, champs).then(r => r.data),
  retirerListe: (id: string) => apiClient.delete(`/taches/listes/${id}`).then(r => r.data),
  synchroniser: () =>
    apiClientLong.post<{ resultats: { liste: string; erreur: string | null }[] }>('/taches/synchroniser')
      .then(r => r.data.resultats),
  taches: (liste?: string) =>
    apiClient.get<{ taches: Tache[] }>('/taches', { params: liste ? { liste } : {} }).then(r => r.data.taches),
  /** Écrit la tâche sur le serveur : elle apparaît dans Home Assistant et sur le téléphone. */
  creer: (t: TacheIn) => apiClientLong.post<Tache>('/taches', t).then(r => r.data),
  /** Seuls les champs envoyés sont réécrits ; 409 si la tâche a changé ailleurs entre-temps. */
  modifier: (id: string, champs: Partial<Omit<TacheIn, 'liste_id'>> & { fait?: boolean }) =>
    apiClientLong.patch<Tache>(`/taches/${id}`, champs).then(r => r.data),
  supprimer: (id: string) => apiClientLong.delete(`/taches/${id}`).then(r => r.data),
  /** Listes de tâches de Home Assistant (`todo.*`), pour la reprise unique (D6b). */
  homeAssistant: () =>
    apiClient.get<{ configure: boolean; listes: { entity_id: string; nom: string; a_faire: number | null }[] }>(
      '/taches/home-assistant').then(r => r.data),
  /** Recopie une liste HA dans une liste du Synology ; HA est seulement LU, les doublons sont sautés. */
  reprendre: (listeId: string, entity_id: string, avec_faites = false) =>
    apiClientLong.post<{ repris: number; doublons: number; faites_ignorees: number; echecs: string[] }>(
      `/taches/listes/${listeId}/reprendre`, { entity_id, avec_faites }).then(r => r.data),
}

// ─── Rappels vocaux par Home Assistant (plan mails/agenda, D7) ─────────────────────────
export interface RappelsReglages {
  calendrier: string | null
  personne: string | null
  /** « satellite » = assistant vocal HA (assist_satellite.announce) ; « tts » = voix sur une enceinte. */
  mode: 'satellite' | 'tts'
  cible: string | null
  tts: string | null
  delai_minutes: number
  silence_debut: string
  silence_fin: string
}
export interface EntiteHA { entity_id: string; nom: string; etat: string | null }
export interface EntitesHA {
  configure: boolean
  calendriers: EntiteHA[]
  personnes: EntiteHA[]
  satellites: EntiteHA[]
  lecteurs: EntiteHA[]
  voix: EntiteHA[]
  /** Capteurs de mouvement / présence (binary_sensor), pour le briefing du matin (D8). */
  capteurs?: EntiteHA[]
}

export const rappelsApi = {
  reglages: () =>
    apiClient.get<{ reglages: RappelsReglages; manques: string[]; ha_configure: boolean }>('/rappels/reglages')
      .then(r => r.data),
  enregistrer: (r: RappelsReglages) =>
    apiClient.put<{ reglages: RappelsReglages; manques: string[]; ha_configure: boolean }>('/rappels/reglages', r)
      .then(r => r.data),
  entites: () => apiClient.get<EntitesHA>('/rappels/home-assistant').then(r => r.data),
  /** Annonce d'essai avec les réglages affichés ; un échec revient en message, jamais en exception. */
  tester: (r: RappelsReglages) =>
    apiClientLong.post<{ ok: boolean; erreur: string | null }>('/rappels/tester', r).then(r => r.data),
  automatisation: () => apiClient.get<{ yaml: string }>('/rappels/automatisation').then(r => r.data.yaml),
}

// ─── Briefing « tasse de café » (plan mails/agenda, D8) ─────────────────────────────

export interface BriefingSource {
  type: 'rdv' | 'anniversaire' | 'tache' | 'mail' | 'jalon'
  titre: string
  detail: string
  lien: string
}

export interface Briefing {
  jour: string
  texte: string
  liste: string
  sources: BriefingSource[]
  /** « ia » : rédigé par l'IA locale ; « liste » : les faits mis en phrases, sans IA. */
  par: 'ia' | 'liste'
  modele: string | null
  /** Pourquoi la liste plutôt que l'IA (rien à résumer, IA indisponible, heure inventée…). */
  repli: string | null
  cree_le: string | null
  en_cours: boolean
}

export interface BriefingHA {
  secrets: string
  configuration: string
  automatisation: string
  commande: string
}

export const briefingApi = {
  lire: () => apiClient.get<Briefing>('/assistant/briefing').then(r => r.data),
  /** Prépare le briefing avec l'IA locale (en file, servi avant les lots). */
  preparer: () => apiClient.post<{ en_cours: boolean; job_id: string | null }>('/assistant/briefing').then(r => r.data),
  acces: () =>
    apiClient.get<{ actif: boolean; cree_le: string | null; utilise_le: string | null }>('/assistant/briefing/acces')
      .then(r => r.data),
  /** Nouveau jeton personnel pour Home Assistant — montré UNE seule fois. */
  creerAcces: () => apiClient.post<{ jeton: string; avertissement: string }>('/assistant/briefing/acces').then(r => r.data),
  revoquerAcces: () => apiClient.delete<{ actif: false }>('/assistant/briefing/acces').then(r => r.data),
  homeAssistant: (base: string, heure: string, capteur: string | null) =>
    apiClient.get<BriefingHA>('/assistant/briefing/home-assistant',
      { params: { base, heure, ...(capteur ? { capteur } : {}) } }).then(r => r.data),
}
