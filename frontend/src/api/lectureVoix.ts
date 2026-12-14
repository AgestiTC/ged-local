/** API — Lire une réponse de l'IA ou un document à voix haute, par Home Assistant (/api/maison/lecture). */
import { apiClient, apiClientLong } from './client'
import type { EntiteHA } from './index'

export interface ChoixVoix {
  cible: string; nom: string
  /** Voix d'une enceinte ; null = assistant vocal, qui parle avec la sienne. */
  tts: string | null
  /** La personne affirme que la voix est installée chez elle. */
  voix_locale: boolean
}
export interface ChoixRetenu extends ChoixVoix {
  /** Rien ne sort de la maison (voix reconnue, ou déclarée locale) ; sinon chaque lecture se confirme. */
  locale: boolean
  arretable: boolean
}
export interface EtatLecture { configure: boolean; choix: ChoixRetenu | null }
export interface AppareilsLecture {
  assistants: EntiteHA[]; enceintes: EntiteHA[]; voix: (EntiteHA & { locale: boolean })[]
}

export const lectureVoixApi = {
  etat: () => apiClient.get<EtatLecture>('/maison/lecture').then(r => r.data),
  appareils: () => apiClient.get<AppareilsLecture>('/maison/lecture/appareils').then(r => r.data),
  choisir: (c: ChoixVoix) => apiClient.put<EtatLecture>('/maison/lecture', c).then(r => r.data),
  /** `document` : texte extrait d'un fichier (lignes coupées au bord de la page), pas une réponse de l'IA. */
  lire: (texte: string, confirme_internet: boolean, document = false) =>
    apiClientLong.post<{ nom: string; coupe: boolean; secondes: number }>('/maison/lecture', { texte, confirme_internet, document })
      .then(r => r.data),
  arreter: () => apiClient.post('/maison/lecture/arreter').then(r => r.data),
}
