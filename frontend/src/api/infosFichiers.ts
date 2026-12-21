/** Cartouche « Métadonnées » de Rangement › Plan : date, lieu et évènement des fichiers (/api/inventaire/plan/infos). */
import { apiClient } from './client'

export type ChampInfos = 'date' | 'evenement'
export type EtatOuvert = 'proposee' | 'a_verifier'
export type ComptesChamp = Record<'posee' | EtatOuvert | 'refusee' | 'inconnue', number>

export interface ComptesNature {
  total: number
  /** Jamais lus, ou changés depuis : la nuit s'en charge. */
  a_lire: number
  avec_position: number
  date: ComptesChamp
  evenement: ComptesChamp
}

export interface LotInfos {
  id: string
  /** Relatif à l'emplacement ; vide = tout l'emplacement. */
  dossier: string
  nb: number
  champ: ChampInfos
  vers: 'posee' | 'refusee'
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

const base = '/inventaire/plan/infos'

export const infosApi = {
  lire: (emplacementId: number, sous = '') =>
    apiClient.get<EtatInfos>(`${base}/${emplacementId}`, { params: { sous: sous || undefined } }).then(r => r.data),
  groupes: (emplacementId: number, sous: string, champ: ChampInfos, etat: EtatOuvert) =>
    apiClient.get<{ total: number; nb_groupes: number; groupes: GroupeInfos[] }>(`${base}/${emplacementId}/groupes`,
      { params: { sous: sous || undefined, champ, etat } }).then(r => r.data),
  decider: (emplacementId: number, sous: string, decision: DecisionInfos) =>
    apiClient.post<{ lot_id: string | null; nb: number }>(`${base}/${emplacementId}/decision`,
      { ...decision, sous: sous || null }).then(r => r.data),
  annuler: (lotId: string) =>
    apiClient.post<{ statut: string; remis: number; gardes: number }>(`${base}/lots/${lotId}/annuler`).then(r => r.data),
  lancerLecture: (emplacementId: number, sous = '') =>
    apiClient.post<{ statut: 'demarre' | 'deja_en_file' }>(`${base}/${emplacementId}/lecture`, null,
      { params: { sous: sous || undefined } }).then(r => r.data),
}
