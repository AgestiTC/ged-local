/**
 * API de l'inventaire (module Rangement) — `/api/inventaire/*`, administrateur seulement.
 * Contrats : `backend/routers/inventaire.py`. Les scans et imports sont des tâches du worker :
 * les routes qui les lancent répondent 202 avec l'identifiant de la tâche (suivie dans « Tâches »).
 */
import { apiClient } from './client'

export interface ScanInventaire {
  id: number
  statut: 'en_cours' | 'termine' | 'echec' | 'interrompu' | string
  declencheur: string
  nb_dossiers: number
  nb_fichiers: number
  volume_octets: number
  nb_ajouts: number
  nb_modifs: number
  nb_disparus: number
  nb_erreurs: number
  message: string | null
  debut: string | null
  fin: string | null
}

export interface EmplacementInventaire {
  id: number
  libelle: string
  racine: string
  actif: boolean
  source: 'serveur' | 'agent' | 'import' | 'smb' | string
  poste_id: number | null
  /** Emplacement `smb` : la Source (Paramètres › Sources), le partage et le dossier (« / » = tout). */
  source_id?: string | null
  partage?: string | null
  sous_dossier?: string | null
  dernier_scan: ScanInventaire | null
}

export interface LigneCarte {
  nom: string
  chemin: string
  est_dossier: boolean
  taille: number | null
  pourcent: number
  nb_fichiers: number | null
  variation: number | null
}

export interface VueCarte {
  emplacement: { id: number; libelle: string; racine: string; source: string }
  chemin: string
  fil: { libelle: string; chemin: string }[]
  taille: number | null
  nb_fichiers: number | null
  nb_dossiers: number | null
  lignes: LigneCarte[]
  reste: number
  types: { famille: string; nb: number; octets: number; pourcent: number }[]
  gros: { chemin: string; taille: number }[]
  croissances: { chemin: string; variation: number }[]
  dernier_scan: ScanInventaire | null
  maintenant: string | null
}

export interface PosteInventaire {
  id: number
  nom: string
  actif: boolean
  version: string
  dernier_contact: string | null
  jeton: boolean
  lecture_jour: string | null
  lecture_octets: number
  emplacements: { id: number; libelle: string; racine: string; source: string; actif: boolean }[]
}

export interface Lancement { job_id: string; statut: string }

export const inventaireApi = {
  etat: () => apiClient.get<{ base: string; emplacements: EmplacementInventaire[]; racine_autorisee?: string | null }>('/inventaire/etat').then(r => r.data),
  carte: (emplacementId: number, chemin = '') =>
    apiClient.get<VueCarte>(`/inventaire/emplacements/${emplacementId}/carte`, { params: { chemin } }).then(r => r.data),
  /** Statistiques des noms (fichiers mal nommés) d'après Paramètres › Rangement — règles de nommage. */
  nommage: (emplacementId: number, chemin = '') =>
    apiClient.get<BilanNommage>(`/inventaire/emplacements/${emplacementId}/nommage`, { params: { chemin } }).then(r => r.data),
  declarer: (libelle: string, racine: string) =>
    apiClient.post<{ id: number; libelle: string; racine: string; rescans: number[] }>(
      '/inventaire/emplacements', { libelle, racine }).then(r => r.data),
  /** Emplacement lu par SMB, déclaré depuis une Source « Rangement » : partage + dossier (« / » = tout). */
  declarerSmb: (libelle: string, sourceId: string, partage: string, sousDossier: string) =>
    apiClient.post<EmplacementInventaire>('/inventaire/emplacements/smb',
      { libelle, source_id: sourceId, partage, sous_dossier: sousDossier }).then(r => r.data),
  activer: (emplacementId: number, actif: boolean) =>
    apiClient.patch(`/inventaire/emplacements/${emplacementId}`, { actif }).then(r => r.data),
  scanner: (emplacementId: number) =>
    apiClient.post<Lancement & { scan_id: number }>(`/inventaire/emplacements/${emplacementId}/scan`).then(r => r.data),

  postes: () => apiClient.get<{ postes: PosteInventaire[] }>('/inventaire/postes').then(r => r.data.postes),
  creerPoste: (nom: string) =>
    apiClient.post<PosteInventaire & { jeton_clair: string }>('/inventaire/postes', { nom }).then(r => r.data),
  nouveauJeton: (posteId: number) =>
    apiClient.post<{ id: number; jeton_clair: string }>(`/inventaire/postes/${posteId}/jeton`).then(r => r.data),
  activerPoste: (posteId: number, actif: boolean) =>
    apiClient.patch(`/inventaire/postes/${posteId}`, { actif }).then(r => r.data),
  confierDossier: (posteId: number, libelle: string, racine: string) =>
    apiClient.post(`/inventaire/postes/${posteId}/emplacements`, { libelle, racine }).then(r => r.data),
  importerWizTree: (nom_pc: string, libelle: string, chemin: string) =>
    apiClient.post<Lancement>('/inventaire/imports', { nom_pc, libelle, chemin }).then(r => r.data),
}

// ── Plan de classement (étape 9) — docs/conception-plan-classement.md ──────────
export interface PlanNoeud {
  id: number
  partage: string
  parent_id: number | null
  nom: string
  chemin: string
  gabarit: string | null
  verrouille: boolean
  origine: string
  description: string | null
}

export interface PlanRegle {
  id: number
  priorite: number
  type: 'famille' | 'extension' | 'motif_nom' | 'motif_chemin' | 'categorie_ged' | string
  valeur: string
  noeud_id: number
  active: boolean
  origine: string
  description: string | null
  valide_par: string | null
  valide_le: string | null
}

export type StatutProposition = 'proposee' | 'validee' | 'refusee' | 'en_place' | 'sans_place'

/** Aperçu du futur nom des épisodes (24/11/2026) : [nom actuel, nom prévu]. */
export interface NomsPrevus {
  par: 'regle' | 'plex'
  noms: [string, string][]
}

export interface PlanProposition {
  id: number
  emplacement_id: number
  chemin: string
  est_dossier: boolean
  taille: number
  destination: string | null
  /** Règle des séries : le CONTENU du dossier (pack) est vidé dans la destination. */
  contenu?: boolean
  /** Titre des épisodes : renommage sur place (nouveau nom dans le même dossier). */
  nouveau_nom?: string | null
  /** Aperçu : le nom que chaque épisode recevra de « Titres des épisodes (Plex) » une fois rangé. */
  noms_prevus?: NomsPrevus | null
  noeud_id: number | null
  regle_id: number | null
  /** `saga` : film proposé dans le dossier d'une saga acceptée (plan sagas, étape 3). */
  par: 'regle' | 'ia' | 'humain' | 'saga' | 'plex' | 'musique' | 'livres' | 'numeros' | 'parlant' | 'document' | null
  raison: string | null
  confiance: number | null
  statut: StatutProposition
  valide_par: string | null
  valide_le: string | null
  calcule_le: string | null
}

export const planApi = {
  lire: (partage?: string) =>
    apiClient.get<{ noeuds: PlanNoeud[]; regles: PlanRegle[]; types_regle: string[] }>(
      '/inventaire/plan', { params: partage ? { partage } : {} }).then(r => r.data),
  chargerModele: (emplacementId: number) =>
    apiClient.post<{ partage: string; noeuds_crees: number; regles_creees: number }>(
      `/inventaire/plan/modele/${emplacementId}`).then(r => r.data),
  creerNoeud: (partage: string, nom: string, parent_id: number | null, description?: string) =>
    apiClient.post<PlanNoeud>('/inventaire/plan/noeuds', { partage, nom, parent_id, description }).then(r => r.data),
  modifierNoeud: (id: number, changements: { nom?: string; description?: string; gabarit?: string }) =>
    apiClient.patch<PlanNoeud>(`/inventaire/plan/noeuds/${id}`, changements).then(r => r.data),
  supprimerNoeud: (id: number) => apiClient.delete(`/inventaire/plan/noeuds/${id}`).then(r => r.data),
  creerRegle: (regle: { type: string; valeur: string; noeud_id: number; priorite: number; description?: string }) =>
    apiClient.post<PlanRegle>('/inventaire/plan/regles', regle).then(r => r.data),
  modifierRegle: (id: number, changements: { active?: boolean; priorite?: number }) =>
    apiClient.patch<PlanRegle>(`/inventaire/plan/regles/${id}`, changements).then(r => r.data),
  supprimerRegle: (id: number) => apiClient.delete(`/inventaire/plan/regles/${id}`).then(r => r.data),
  titres: (emplacementId: number) =>
    apiClient.post<Lancement>(`/inventaire/plan/titres/${emplacementId}`).then(r => r.data),
  /** Noms parlants des films (« Zootopie (2016) ») : des propositions de renommage, Plex facultatif. */
  nomsParlants: (emplacementId: number) =>
    apiClient.post<Lancement>(`/inventaire/plan/noms-parlants/${emplacementId}`).then(r => r.data),
  /** Documents au nom qui ne dit rien (« SCAN_0001 ») : un nom proposé par l'IA locale, rien n'est renommé. */
  nomsDocuments: (emplacementId: number, sous = '') =>
    apiClient.post<Lancement>(`/inventaire/plan/noms-documents/${emplacementId}`, null,
      { params: { sous: sous || undefined } }).then(r => r.data),
  /** Le nom d'un document tapé à la main : validé tel quel (l'extension d'origine est gardée par le serveur). */
  nommerDocument: (id: number, nouveau_nom: string) =>
    apiClient.post<PlanProposition>(`/inventaire/plan/propositions/${id}/decision`, { statut: 'validee', nouveau_nom }).then(r => r.data),
  /** Valide les noms de documents encore ouverts d'un dossier (celui-là seulement). */
  validerNomsDocuments: (emplacementId: number, dossier: string) =>
    apiClient.post<{ validees: number }>('/inventaire/plan/renommages/valider', null,
      { params: { emplacement_id: emplacementId, dossier } }).then(r => r.data),
  /** `sous` : seulement ce dossier de l'emplacement (vide = tout). */
  calculer: (emplacementId: number, ia: boolean, sous = '') =>
    apiClient.post<Lancement>(`/inventaire/plan/calcul/${emplacementId}`, null,
      { params: { ia, sous: sous || undefined } }).then(r => r.data),
  propositions: (emplacementId: number) =>
    apiClient.get<{ propositions: PlanProposition[]; compte: Record<string, number> }>(
      '/inventaire/plan/propositions', { params: { emplacement_id: emplacementId } }).then(r => r.data),
  decider: (id: number, statut: 'validee' | 'refusee', destination?: string) =>
    apiClient.post<PlanProposition>(`/inventaire/plan/propositions/${id}/decision`, { statut, destination }).then(r => r.data),
  validerParRegle: (regleId: number, emplacementId: number) =>
    apiClient.post<{ validees: number }>(`/inventaire/plan/regles/${regleId}/valider-propositions`, null,
      { params: { emplacement_id: emplacementId } }).then(r => r.data),
  /** « Valider tout » : les propositions affichées (le serveur ne garde que les ouvertes qui ont une destination). */
  validerTout: (emplacementId: number, ids: number[]) =>
    apiClient.post<{ validees: number; ignorees: number }>('/inventaire/plan/propositions/valider',
      { emplacement_id: emplacementId, ids }).then(r => r.data),
  /** Valide les renommages d'épisodes encore ouverts : d'une série, ou tous si `serie` est absent. */
  validerRenommages: (emplacementId: number, serie?: string) =>
    apiClient.post<{ validees: number }>('/inventaire/plan/renommages/valider', null,
      { params: { emplacement_id: emplacementId, serie } }).then(r => r.data),
  /** Valide les noms parlants encore ouverts d'une rubrique de films (dossiers et fichiers). */
  validerNomsParlants: (emplacementId: number, rubrique: string) =>
    apiClient.post<{ validees: number }>('/inventaire/plan/renommages/valider', null,
      { params: { emplacement_id: emplacementId, rubrique } }).then(r => r.data),
}

// ── Ranger par lots, avec annulation (étape 10) ─────────────────────────────────
export interface OperationLot {
  /** Titre d'épisode : renommage dans le même dossier. */
  renommage?: boolean
  proposition_id: number
  source: string
  dossier: string
  nom: string
  renomme: boolean
  est_dossier: boolean
  taille: number
  /** Aperçu seulement : le nom que « Titres des épisodes (Plex) » donnera ensuite (le lot range sous `nom`). */
  nom_prevu?: string | null
  /** « Supprimer » (28/11/2026) : l'élément part dans la corbeille du NAS (`#recycle/…`). */
  suppression?: boolean
  /** Vers un AUTRE emplacement (photos, étape 4) : copié, contrôlé, puis l'original part en quarantaine. `dossier` est
   * alors l'adresse `smb://` d'arrivée. */
  transfert?: boolean
  vers_emplacement_id?: number
}

export interface LotRangement {
  id: string
  emplacement_id: number
  libelle: string
  statut: 'pret' | 'en_cours' | 'range' | 'partiel' | 'refuse' | 'annule' | 'annule_partiel' | string
  operations: OperationLot[]
  nb: number
  octets: number
  message: string | null
  cree_par: string | null
  cree_le: string | null
  range_le: string | null
  annule_par: string | null
  annule_le: string | null
}

// ── Sagas de films (plan docs/plan-sagas-films.md, étapes 2 et 3) ─────────────────
export interface MembreSaga {
  chemin: string
  titre: string
  annee: number | null
  /** Déjà dans le dossier de la saga. */
  range: boolean
}

export interface SagaFilms {
  id: number
  emplacement_id: number
  rubrique: string
  nom: string
  /** `<rubrique>/<nom>` : le dossier qui sera créé. */
  dossier: string
  collection: string | null
  source: 'plex' | 'ia'
  confiance: number | null
  raison: string | null
  statut: 'proposee' | 'acceptee' | 'ignoree'
  membres: MembreSaga[]
  nb_films: number
  nb_ranges: number
}

export interface RechercheSagas { statut: string; message: string | null; cree_le: string | null }

export const sagasApi = {
  lister: (emplacementId: number) =>
    apiClient.get<{ sagas: SagaFilms[]; derniers: Partial<Record<'plan_sagas' | 'plan_sagas_ia', RechercheSagas>>; plex_configure: boolean }>(
      '/inventaire/plan/sagas', { params: { emplacement_id: emplacementId } }).then(r => r.data),
  chercher: (emplacementId: number, ia = true) =>
    apiClient.post<Lancement>(`/inventaire/plan/sagas/${emplacementId}/chercher`, { ia }).then(r => r.data),
  accepter: (id: number) =>
    apiClient.post<{ saga: SagaFilms; dossier: string; proposees: number; deja_decidees: number; introuvables: number; deja_rangees: number }>(
      `/inventaire/plan/sagas/${id}/accepter`).then(r => r.data),
  ignorer: (id: number) => apiClient.post<SagaFilms>(`/inventaire/plan/sagas/${id}/ignorer`).then(r => r.data),
  reprendre: (id: number) => apiClient.post<SagaFilms>(`/inventaire/plan/sagas/${id}/reprendre`).then(r => r.data),
  renommer: (id: number, nom: string) => apiClient.patch<SagaFilms>(`/inventaire/plan/sagas/${id}`, { nom }).then(r => r.data),
}

// ── Musique par artiste et album (plan docs/plan-rangement-musique.md) ─────────────
export interface LigneMusique {
  id: number
  emplacement_id: number
  /** `copie` : identique à des pistes gardées, à mettre de côté. */
  type: 'album' | 'copie'
  chemin: string
  /** Ces fichiers seulement ; null = tout le dossier. */
  fichiers: string[] | null
  artiste: string
  album: string
  annee: number | null
  compilation: boolean
  destination: string
  source: 'plex' | 'etiquettes' | 'noms' | 'ia'
  confiance: number | null
  raison: string | null
  nb_pistes: number
  taille: number
  corrige: boolean
  statut: 'proposee' | 'acceptee' | 'ignoree'
}

export interface RechercheMusique {
  statut: string
  resultat: { message?: string; albums?: number; copies?: number; personnelles?: number; vrac?: number; a_identifier?: number }
}

export interface EtatMusique {
  /** L'encart a un sens pour cet emplacement. */
  concerne: boolean
  /** L'emplacement EST celui de la musique (sinon : seulement les copies). */
  musique: boolean
  lignes: LigneMusique[]
  derniers: Partial<Record<'plan_musique' | 'plan_musique_ia', RechercheMusique>>
}

const MUSIQUE = '/inventaire/plan/musique'
export const musiqueApi = {
  lister: (emplacementId: number) =>
    apiClient.get<EtatMusique>(MUSIQUE, { params: { emplacement_id: emplacementId } }).then(r => r.data),
  chercher: (emplacementId: number) => apiClient.post<Lancement>(`${MUSIQUE}/${emplacementId}/chercher`).then(r => r.data),
  accepter: (emplacementId: number, ids: number[]) =>
    apiClient.post<{ acceptees: number; elements: number; deja_decides: number; introuvables: number }>(
      `${MUSIQUE}/${emplacementId}/accepter`, { ids }).then(r => r.data),
  ignorer: (emplacementId: number, ids: number[]) =>
    apiClient.post<{ ignorees: number }>(`${MUSIQUE}/${emplacementId}/ignorer`, { ids }).then(r => r.data),
  reprendre: (emplacementId: number, ids: number[]) =>
    apiClient.post<{ reprises: number; deja_rangees: number }>(`${MUSIQUE}/${emplacementId}/reprendre`, { ids }).then(r => r.data),
  corriger: (emplacementId: number, id: number, c: { artiste: string; album: string; annee: number | null; compilation: boolean }) =>
    apiClient.patch<LigneMusique>(`${MUSIQUE}/${emplacementId}/${id}`, c).then(r => r.data),
}

// ── Livres audio par auteur et titre (plan docs/plan-livres-audio.md) ──────────────
export interface DisqueLivre {
  chemin: string
  /** Ces fichiers seulement ; null = tout le dossier. */
  fichiers: string[] | null
  /** « CD 2 » : sous-dossier du livre ; vide pour un livre d'un seul dossier. */
  disque: string
}

export interface LigneLivre {
  id: number
  emplacement_id: number
  /** `livre_copie` : identique à des pistes gardées, à mettre de côté. */
  type: 'livre' | 'livre_copie'
  chemin: string
  fichiers: string[] | null
  auteur: string
  titre: string
  cycle: string
  /** Rang dans le cycle (tome). */
  numero: number | null
  disques: DisqueLivre[]
  destination: string
  source: 'noms' | 'ia'
  confiance: number | null
  /** Lu sans certitude : l'IA locale le relira la nuit. */
  douteux: boolean
  raison: string | null
  nb_pistes: number
  taille: number
  corrige: boolean
  statut: 'proposee' | 'acceptee' | 'ignoree'
}

export interface RechercheLivres {
  statut: string
  resultat: {
    message?: string; livres?: number; copies?: number; en_place?: number; recueils?: number; vrac?: number
    douteux?: number; a_identifier?: number; proposees?: number; ambigus?: number
  }
}

export interface EtatLivres {
  /** L'encart a un sens pour cet emplacement. */
  concerne: boolean
  /** L'emplacement contient le dossier « Livres Audio ». */
  livres: boolean
  lignes: LigneLivre[]
  derniers: Partial<Record<'plan_livres' | 'plan_livres_ia' | 'plan_livres_numeros', RechercheLivres>>
}

export interface CorrectionLivre { auteur: string; titre: string; cycle: string; numero: number | null }

const LIVRES = '/inventaire/plan/livres'
export const livresApi = {
  lister: (emplacementId: number) =>
    apiClient.get<EtatLivres>(LIVRES, { params: { emplacement_id: emplacementId } }).then(r => r.data),
  chercher: (emplacementId: number) => apiClient.post<Lancement>(`${LIVRES}/${emplacementId}/chercher`).then(r => r.data),
  numeroter: (emplacementId: number) => apiClient.post<Lancement>(`${LIVRES}/${emplacementId}/numeroter`).then(r => r.data),
  accepter: (emplacementId: number, ids: number[]) =>
    apiClient.post<{ acceptees: number; elements: number; deja_decides: number; introuvables: number }>(
      `${LIVRES}/${emplacementId}/accepter`, { ids }).then(r => r.data),
  ignorer: (emplacementId: number, ids: number[]) =>
    apiClient.post<{ ignorees: number }>(`${LIVRES}/${emplacementId}/ignorer`, { ids }).then(r => r.data),
  reprendre: (emplacementId: number, ids: number[]) =>
    apiClient.post<{ reprises: number; deja_rangees: number }>(`${LIVRES}/${emplacementId}/reprendre`, { ids }).then(r => r.data),
  corriger: (emplacementId: number, id: number, c: CorrectionLivre) =>
    apiClient.patch<LigneLivre>(`${LIVRES}/${emplacementId}/${id}`, c).then(r => r.data),
}

export const rangementApi = {
  /** `sous` : seulement ce dossier de l'emplacement (vide = tout). `origine` : seulement les propositions de cette origine
   *  (« photos » : *Rangement › Photos*). */
  apercu: (emplacementId: number, sous = '', origine?: string) =>
    apiClient.post<{ operations: OperationLot[]; nb: number; octets: number }>(
      '/inventaire/rangement/apercu', { emplacement_id: emplacementId, sous: sous || null, origine: origine ?? null }).then(r => r.data),
  /** `propositionIds` : les cases cochées de l'aperçu (une liste vide ne range RIEN). */
  creerLot: (emplacementId: number, libelle: string, propositionIds: number[], sous = '', origine?: string) =>
    apiClient.post<LotRangement>('/inventaire/rangement/lots',
      { emplacement_id: emplacementId, libelle, proposition_ids: propositionIds, sous: sous || null, origine: origine ?? null })
      .then(r => r.data),
  lots: (emplacementId: number) =>
    apiClient.get<{ lots: LotRangement[] }>('/inventaire/rangement/lots', { params: { emplacement_id: emplacementId } }).then(r => r.data.lots),
  appliquer: (lotId: string, retirerVides = false) =>
    apiClient.post<Lancement>(`/inventaire/rangement/lots/${lotId}/appliquer`, null, { params: { retirer_vides: retirerVides } }).then(r => r.data),
  retirerVides: (lotId: string) => apiClient.post<Lancement>(`/inventaire/rangement/lots/${lotId}/retirer-vides`).then(r => r.data),
  annuler: (lotId: string) => apiClient.post<Lancement>(`/inventaire/rangement/lots/${lotId}/annuler`).then(r => r.data),
}

// ── Règles de nommage (16/11/2026) ─────────────────────────────────────────────
export interface BilanNommage {
  fichiers: number
  analyses: number
  mal_nommes: number
  octets_mal_nommes: number
  categories: { code: string; libelle: string; actif: boolean; fichiers: number; mal_nommes: number }[]
  raisons: { code: string; libelle: string; nb: number; exemples: string[] }[]
}

export interface RegleNommage {
  code: string
  libelle: string
  description: string
  actif: boolean
  format: string
  formats: { code: string; libelle: string; exemple: string }[]
}

export const nommageApi = {
  regles: () => apiClient.get<{ regles: RegleNommage[] }>('/inventaire/nommage/regles').then(r => r.data.regles),
  enregistrer: (regles: Record<string, { actif: boolean; format: string }>) =>
    apiClient.put<{ regles: RegleNommage[] }>('/inventaire/nommage/regles', regles).then(r => r.data.regles),
}
