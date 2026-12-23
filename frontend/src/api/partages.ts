/**
 * API — Rangement › Partages & droits (/api/rangement/partages) : la CIBLE du NAS (partages, dossiers, groupes, matrice
 * des droits, lecteurs réseau), ligne par ligne, chacune avec son origine et sa décision ; et l'ACTUEL, le dernier relevé
 * NetSight (/api/netsight/releves/{id}/donnees). Administrateur seulement. Rien n'est appliqué au NAS depuis ici
 * (plan docs/plan-rangement-partages-droits.md, étape 5).
 */
import { apiClient } from './client'
import type { ReleveNetsight } from './netsight'

export type StatutCible = 'proposee' | 'validee' | 'refusee'
export type OrigineCible = 'gabarit' | 'regle' | 'ia' | 'humain'
export type Volet = 'partages' | 'dossiers' | 'groupes' | 'droits' | 'lecteurs'
export type Droit = 'E' | 'L' | '-'
export type Domaine = 'fam' | 'pro' | 'sys' | 'bkp' | 'systeme'
export type ActionPartage = 'renommer' | 'deplacer' | 'garder' | 'creer' | 'trier'
export type ActionLecteur = 'garder' | 'monter' | 'retirer'

/** Les colonnes communes à toute ligne de la cible. */
export interface LigneCible {
  id: number
  statut: StatutCible
  par: OrigineCible
  raison: string | null
  /** 0 à 1, posée par l'IA (ou une règle incertaine) ; null sinon. */
  confiance: number | null
  decide_par: string | null
  decide_le: string | null
  calcule_le: string | null
}
/** Ce qu'une cible reprend de l'actuel : un partage entier (`dossier` null) ou un de ses dossiers. */
export interface Reprise { partage: string; dossier: string | null }

export interface DossierCible extends LigneCible { partage_id: number; nom: string; description: string | null; reprend: Reprise[] }
export interface PartageCible extends LigneCible {
  nom: string; domaine: Domaine; description: string | null; proprietaire: string | null; action: ActionPartage
  reprend: Reprise[]; dependances: string | null; ordre: number; dossiers: DossierCible[]
}
export interface GroupeCible extends LigneCible {
  nom: string; genre: 'grp' | 'app' | 'systeme'; description: string | null
  /** Comptes DSM. */
  membres: string[]
  remplace: string | null
  /** Faux = ne doit figurer dans aucune ACL (groupes d'application). */
  dans_acl: boolean
}
/** Une case de la matrice : un partage × un groupe (ou un compte de service) → E | L | -. */
export interface DroitCible extends LigneCible {
  partage_id: number; partage: string | null; groupe_id: number | null; groupe: string | null
  compte: string | null; droit: Droit; portee: string | null
}
export interface LecteurCible extends LigneCible {
  /** Compte DSM de la personne. */
  personne: string
  lettre: string; chemin: string | null; action: ActionLecteur
  /** Déclaré à la main (D3), jamais relevé. */
  poste: string | null
}

export interface BilanVolet { ajoutes: number; mis_a_jour: number; intacts: number; retires?: number }
export interface ResultatProposition {
  statut: 'ok' | 'partiel' | 'echec'
  regles?: Record<string, BilanVolet>
  ia?: { bilan: Record<string, BilanVolet>; retenues: number; rejets: { volet: string; ligne: unknown; raison: string }[] } | null
  message?: string | null
}
export interface TachePartages {
  id: string; type: string; statut: 'pending' | 'running' | 'completed' | 'failed'
  progress: number | null; message: string | null
  /** Vrai = règles puis IA locale ; faux = règles seules. */
  ia: boolean
  resultat: ResultatProposition | null; erreur: string | null; completed_at: string | null
}

export interface CiblePartages {
  partages: PartageCible[]
  groupes: GroupeCible[]
  droits: DroitCible[]
  lecteurs: LecteurCible[]
  /** Résumé du dernier relevé NetSight ; null = rien relevé encore. */
  releve: ReleveNetsight | null
  compte: Record<StatutCible, number>
  proposition: { en_cours: TachePartages | null; derniere: TachePartages | null }
  /** Les conseils d'autorisations de NetSight pour ce NAS (fiche du site, onglet NAS) ; null sans connecteur. */
  netsight: { url: string; chemin: string } | null
}

// ─── L'actuel : le relevé NetSight (schéma 1) ─────────────────────────────────────────────────────────

export interface AceActuelle {
  titulaire: 'user' | 'group' | 'everyone' | 'owner' | string
  nom: string
  effet: 'allow' | 'deny' | string
  lecture: boolean; ecriture: boolean; traversee?: boolean; administration?: boolean
}
export interface PartageActuel { name: string; comment?: string | null; hidden?: boolean; acl?: AceActuelle[] | null; acl_erreur?: string | null }
export interface CompteActuel { nom: string; actif?: boolean; connexion_interdite?: boolean; description?: string | null }
export interface GroupeActuel { nom: string; membres?: string[]; description?: string | null }
export interface ReleveDonnees {
  hostname?: string | null
  comptes?: CompteActuel[] | null
  groupes?: GroupeActuel[] | null
  shares: PartageActuel[]
}

// ─── Les sorties (étape 6) : la cible VALIDÉE, et elle seule ──────────────────────────────────────────

export interface GesteSortie {
  phase: number
  type: string
  titre: string
  partage: string | null
  detail: string | null
  /** La ligne validée qui justifie le geste. */
  justification: string | null
  dependances: string | null
  reversible: boolean
}
export interface PhaseSortie { numero: number; titre: string; gestes: GesteSortie[] }
export interface SortiesPartages {
  compte: Record<StatutCible, number>
  /** Vrai = un relevé NetSight existe ; sans lui, les gestes qui comparent à l'actuel manquent. */
  releve: boolean
  feuille: { total: number; phases: PhaseSortie[] }
  reference: { partages: number; groupes: number; comptes: number }
  lecteurs: { personne: string; monter: string[]; retirer: string[]; poste: string | null }[]
}

const SORTIES = '/rangement/partages/sorties'

export const partagesApi = {
  lire: () => apiClient.get<CiblePartages>('/rangement/partages').then(r => r.data),
  /** Le résumé des sorties : feuille de route par phases, taille de la référence, lecteurs par personne. */
  sorties: () => apiClient.get<SortiesPartages>(SORTIES).then(r => r.data),
  /** Chemins des fichiers à télécharger (relatifs à l'API). */
  chemins: {
    /** L'arbre cible seul (partages par domaine, dossiers), ce que la fenêtre « Voir l'arbre » montre. */
    arborescence: (format: 'md' | 'pdf') => `/rangement/partages/arborescence?format=${format}`,
    feuille: (format: 'md' | 'pdf') => `${SORTIES}/feuille-de-route?format=${format}`,
    reference: () => `${SORTIES}/reference-netsight`,
    lecteurs: (personne: string) => `${SORTIES}/lecteurs/${encodeURIComponent(personne)}`,
  },
  /** Télécharge un fichier de l'API (blob → lien), sans rien exécuter. Le nom vient de l'écran ; le serveur en propose un aussi. */
  telecharger: async (chemin: string, nom: string, type: string): Promise<void> => {
    const r = await apiClient.get<Blob>(chemin, { responseType: 'blob' })
    const url = URL.createObjectURL(new Blob([r.data], { type }))
    const a = document.createElement('a')
    a.href = url
    a.download = nom
    a.click()
    URL.revokeObjectURL(url)
  },
  gabarit: () => apiClient.post<CiblePartages & { bilan: Record<string, BilanVolet> }>('/rangement/partages/gabarit').then(r => r.data),
  /** « Proposer » : règles puis IA locale (`ia` vrai), ou règles seules. 409 sans relevé. */
  proposer: (ia: boolean) =>
    apiClient.post<{ job_id: string; statut: 'demarre' | 'deja_en_file' }>('/rangement/partages/proposer', null, { params: { ia } }).then(r => r.data),
  decider: (volet: Volet, id: number, statut: StatutCible, raison?: string) =>
    apiClient.put<LigneCible>(`/rangement/partages/${volet}/${id}/decision`, { statut, ...(raison ? { raison } : {}) }).then(r => r.data),
  /** Une correction humaine : la ligne devient `par=humain` et validée du même geste. */
  corriger: (volet: Volet, id: number, champs: Record<string, unknown>) =>
    apiClient.patch<LigneCible>(`/rangement/partages/${volet}/${id}`, champs).then(r => r.data),
  validerTout: (volet: Volet, ids?: number[]) =>
    apiClient.post<CiblePartages & { validees: number }>(`/rangement/partages/${volet}/valider-tout`, ids ? { ids } : {}).then(r => r.data),
  remiseAZero: (volet: Volet, tout = false) =>
    apiClient.post<CiblePartages & { effacees: number }>(`/rangement/partages/${volet}/remise-a-zero`, { tout }).then(r => r.data),
  /** Les données entières d'un relevé NetSight (l'actuel). */
  releve: (id: string) => apiClient.get<ReleveNetsight & { donnees: ReleveDonnees }>(`/netsight/releves/${id}/donnees`).then(r => r.data.donnees),
}
