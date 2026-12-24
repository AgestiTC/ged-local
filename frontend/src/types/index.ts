/**
 * Types TypeScript partagés — DocFlow AI
 * ========================================
 * Ces types correspondent au schéma DB et aux réponses API.
 */

// --- Documents ---

export type DocumentStatut = 'pending' | 'extracted' | 'enriched' | 'error' | 'catalogued'
export type DocumentSource = 'watch' | 'upload' | 'drag_drop'

/** Date, lieu et évènement connus : écrits par l'appareil, validés ou saisis. */
export interface InfosConnues {
  date?: string
  precision?: 'jour' | 'mois' | 'annee' | null
  lieu?: string
  pays?: string | null
  evenement?: string
}

export interface InfosDetail {
  date?: { valeur: string; precision: InfosConnues['precision']; connue: boolean }
  lieu?: { valeur: string; pays: string | null; connue: boolean }
  evenement?: { valeur: string; connue: boolean }
  position?: [number, number]
}

export interface Document {
  id: string
  chemin: string
  chemin_copie?: string  // forme UNC \\hote\partage\… pour copier dans l'explorateur
  /** Copie d'un contenu déjà indexé ailleurs : identifiant de l'original (sinon absent). */
  doublon_de?: string | null
  /** L'original, quand la fiche est une copie (détail d'un document uniquement). */
  original?: { id: string; nom: string; chemin: string } | null
  /** Mails dont une pièce jointe a été rangée dans ce document (M5) — visibles seulement par la personne à qui appartient la boîte. */
  /** D'où vient le document : pièce jointe rangée (`piece` = son nom) ou mail archivé (.eml, `piece` null). */
  mails?: { expediteur: string | null; objet: string | null; date: string | null; piece: string | null; mail_id?: string | null }[]
  nom: string
  extension: string
  type_mime?: string
  hash_sha256: string
  taille_octets?: number
  date_import: string
  date_creation?: string             // date de création (extraite des métadonnées Tika)
  date_modification_fichier?: string
  date_derniere_extraction?: string
  statut: DocumentStatut
  source: DocumentSource
  metadonnees_ia?: MetadonneeIA
  erreur?: string
  infos?: InfosConnues | null
  /** Fiche seulement : les propositions aussi, et la position écrite par l'appareil. */
  infos_detail?: InfosDetail | null
  contenu_archive?: string[] | null   // fichiers internes si ZIP/RAR/… (détail document)
}

export interface DocumentVersion {
  id: string
  numero_version: number
  hash_sha256: string
  taille_octets?: number
  date_detection: string
  diff_resume?: string
}

export interface MetadonneeIA {
  id: string
  document_id: string
  categorie?: string
  sous_categorie?: string
  tags?: string[]
  resume?: string
  langue?: string
  entites?: {
    personnes: string[]
    dates: string[]
    lieux: string[]
    organisations: string[]
  }
  mots_cles?: string[]
  niveau_confidentialite: 'normal' | 'confidentiel' | 'restreint'
  modele_utilise?: string
  /** Champs corrigés à la main, que l'IA ne réécrit plus (plan RAG, B7). */
  corrige_main?: ChampCorrigeable[]
  corrige_le?: string | null
}

/** Champs d'une fiche IA qu'une correction faite à la main protège (B7). */
export type ChampCorrigeable = 'categorie' | 'sous_categorie' | 'tags' | 'resume' | 'mots_cles' | 'entites'
  | 'niveau_confidentialite'

// --- Jobs ---

export type JobType = 'extraction' | 'enrichissement' | 'rapport' | 'embedding'
export type JobStatut = 'pending' | 'running' | 'completed' | 'failed'

export interface Job {
  id: string
  type: JobType
  statut: JobStatut
  document_id?: string
  erreur?: string
  created_at: string
  started_at?: string
  completed_at?: string
}

// --- Rapports ---

export type OutputMode = 'rapport_libre' | 'remplir_template' | 'courrier' | 'classement' | 'comparatif' | 'wiki' | 'musique' | 'video'

export interface GroupeComparatif {
  id: string           // identifiant local React uniquement
  nom: string
  document_ids: string[]
}

export interface CompareRequest {
  groupes: { nom: string; document_ids: string[] }[]
  /** Facultatif : sans template ni colonnes, les critères sont déduits par l'IA. */
  template_id?: string
  colonnes?: string[]
  model?: string
  instructions?: string
  synthese?: boolean
}

/** D'où viennent les colonnes du tableau comparatif. */
export type CritereSource = 'ia' | 'manuel' | 'template'

export type CompareStatut = 'pending' | 'running' | 'done' | 'error'

export interface CompareEvent {
  groupe?: string
  statut: 'running' | 'done' | 'complete' | 'failed' | 'criteres' | 'synthese'
  index?: number
  total?: number
  colonnes?: string[]
  message?: string
  download_url?: string
  resultat_url?: string
  erreur?: string
  /** Groupe terminé mais l'IA n'a rien extrait d'exploitable (cellules « ⚠ Échec de l'IA »). */
  echec_ia?: boolean
  /** Cause lisible de l'échec du groupe (« l'IA a rédigé une analyse au lieu… »). */
  cause?: string
  /** Grille : critères évalués pour ce candidat / nombre de critères (25/11/2026). */
  pas?: number
  pas_total?: number
  /** Grille : critère qui vient d'être évalué, avec sa note (jamais le texte de l'avis). */
  critere_fait?: string
  note?: number | null
  note_max?: number | null
  ok?: boolean
}

/** Tuile « Courrier / mail » de Créer : la demande elle-même reste dans `prompt`. */
export interface CourrierChamps {
  genre: 'courrier' | 'mail'
  destinataire: string
  objet: string
  ton: 'formel' | 'cordial' | 'neutre'
}

export interface GenerateReportRequest {
  document_ids: string[]
  prompt: string
  model?: string
  output_format?: 'markdown' | 'text'
  mode?: string   // outputMode → archivé dans l'historique
  courrier?: CourrierChamps   // mode « courrier » seulement
}

export interface FillTemplateRequest {
  document_ids: string[]
  template_id: string
  instructions?: string
  model?: string
}

// --- Templates ---

export interface Template {
  id: string
  nom: string
  description?: string
  type: 'docx' | 'pdf' | 'xlsx'
  champs?: TemplateField[]
  created_at: string
}

export interface TemplateField {
  nom: string
  type: string
  description?: string
}

// --- Prompts ---

export interface PromptPreset {
  id: string
  nom: string
  description?: string
  prompt_text: string
  // Texte libre en base : « comparatif » et « reference » (11/10/2026) s'ajoutent aux catégories d'origine.
  categorie?: string
  modele_prefere?: string
}

// --- Recherche ---

export type SearchType = 'hybrid' | 'text' | 'semantic'

export interface SearchResult {
  document: Document
  score: number
  extrait?: string  // Extrait du texte avec highlight
}

export interface SearchFilters {
  categorie?: string
  tags?: string[]
  extension?: string
  annee?: number
  lieu?: { nom: string; pays: string | null }
}

// --- Dossiers surveillés ---

export interface DossierSurveille {
  id: string
  chemin: string
  nom_affichage?: string
  actif: boolean
  recursive: boolean
  extensions_filtrees?: string[]
  intervalle_scan_secondes: number
  dernier_scan?: string
  /** Pourquoi le dernier scan n'a pas eu lieu (dossier démonté…) — absent si tout va bien. */
  dernier_scan_erreur?: string | null
}

// --- API Responses ---

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  per_page: number
}

export interface ApiError {
  detail: string
  code?: string
}
