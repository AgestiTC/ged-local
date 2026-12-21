/** Cartouche « Métadonnées » de Rangement › Plan : date, lieu et évènement des fichiers (/api/inventaire/plan/infos). */
import { apiClient } from './client'

export type ChampInfos = 'date' | 'evenement'
/** Ce que le cartouche compte : le lieu ne se propose pas encore (étape 5), mais se saisit. */
export type ChampCompte = ChampInfos | 'lieu'
export type ChampRempli = ChampCompte | 'tags' | 'personnes'
export type EtatOuvert = 'proposee' | 'a_verifier'
export type ComptesChamp = Record<'posee' | EtatOuvert | 'refusee' | 'inconnue', number>

export interface ComptesNature {
  total: number
  /** Jamais lus, ou changés depuis : la nuit s'en charge. */
  a_lire: number
  avec_position: number
  date: ComptesChamp
  lieu: ComptesChamp
  evenement: ComptesChamp
}

export interface LotInfos {
  id: string
  /** Relatif à l'emplacement ; vide = tout l'emplacement. */
  dossier: string
  nb: number
  champs: ChampRempli[]
  vers: 'posee' | 'refusee' | 'remplie'
  cree_le: string | null
}

export interface EtatInfos {
  photos: ComptesNature
  documents: ComptesNature
  /** Encore annulables, le plus récent d'abord. */
  lots: LotInfos[]
  lecture: { statut: 'pending' | 'running'; message: string | null } | null
}

export interface GroupeInfos {
  dossier: string
  source: 'exif' | 'nom' | 'dossier' | 'texte' | null
  nb: number
  /** Date : la première et la dernière ; évènement : deux fois le même nom. */
  de: string
  a: string
  precision: 'jour' | 'mois' | 'annee' | null
  note: string | null
  exemple: string
}

export interface DecisionInfos {
  champ: ChampInfos
  etat: EtatOuvert
  decision: 'posee' | 'refusee'
  /** Absent = tout le périmètre affiché. */
  groupe?: { dossier: string; source: string | null; valeur?: string }
}

export type NiveauRemplissage = 'vides' | 'propositions' | 'tout'
export interface GroupeVise { champ: ChampInfos; etat: EtatOuvert; dossier: string; source: string | null; valeur?: string }

/** Un champ vide n'est pas touché. */
export interface DemandeRemplissage {
  nature: 'tout' | 'photos' | 'documents'
  groupe?: GroupeVise
  niveau: NiveauRemplissage
  saisies_aussi: boolean
  /** 2019, 2019-07 ou 2019-07-14 */
  date: string
  lieu: string
  pays: string
  evenement: string
  tags: string[]
  personnes: string[]
  seulement?: string[]
  exclure?: string[]
}

export interface ApresInfos { valeur: string | string[] | null; precision?: GroupeInfos['precision']; pays?: string | null }
export interface AvantInfos extends ApresInfos { etat?: string; source?: string | null }

export interface ApercuRemplissage {
  fichiers: number
  changes: number
  /** Par champ : vides, propositions, connues, saisies, ajouts (ce qui change) ; gardees, identiques. */
  champs: Partial<Record<ChampRempli, Record<string, number>>>
  photos_non_lues: number
  photos_avec_position: number
  /** Les premiers seulement. */
  lignes: { id: string; nom: string; dossier: string
    changements: Partial<Record<ChampRempli, { avant: AvantInfos | null; apres: ApresInfos }>> }[]
}

const base = '/inventaire/plan/infos'
/** Un emplacement entier (100 000 fichiers) dépasse les 30 s habituelles. */
const LONG = { timeout: 600_000 }

export const infosApi = {
  lire: (emplacementId: number, sous = '') =>
    apiClient.get<EtatInfos>(`${base}/${emplacementId}`, { params: { sous: sous || undefined } }).then(r => r.data),
  groupes: (emplacementId: number, sous: string, champ: ChampInfos, etat: EtatOuvert) =>
    apiClient.get<{ total: number; nb_groupes: number; groupes: GroupeInfos[] }>(`${base}/${emplacementId}/groupes`,
      { params: { sous: sous || undefined, champ, etat } }).then(r => r.data),
  decider: (emplacementId: number, sous: string, decision: DecisionInfos) =>
    apiClient.post<{ lot_id: string | null; nb: number }>(`${base}/${emplacementId}/decision`,
      { ...decision, sous: sous || null }, LONG).then(r => r.data),
  apercuRemplissage: (emplacementId: number, sous: string, d: DemandeRemplissage) =>
    apiClient.post<ApercuRemplissage>(`${base}/${emplacementId}/remplissage/apercu`,
      { ...d, sous: sous || null }, LONG).then(r => r.data),
  remplir: (emplacementId: number, sous: string, d: DemandeRemplissage) =>
    apiClient.post<{ lot_id: string | null; nb: number; fichiers: number }>(`${base}/${emplacementId}/remplissage`,
      { ...d, sous: sous || null }, LONG).then(r => r.data),
  annuler: (lotId: string) =>
    apiClient.post<{ statut: string; remis: number; gardes: number }>(`${base}/lots/${lotId}/annuler`, null, LONG).then(r => r.data),
  lancerLecture: (emplacementId: number, sous = '') =>
    apiClient.post<{ statut: 'demarre' | 'deja_en_file' }>(`${base}/${emplacementId}/lecture`, null,
      { params: { sous: sous || undefined } }).then(r => r.data),
}
