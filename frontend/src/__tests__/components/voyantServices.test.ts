/** Voyant unique « Services » de l'en-tête (16/12/2026) : le résumé affiché sur le bouton. */
import { describe, expect, it } from 'vitest'
import { resumeServices, type Service } from '../../components/layout/VoyantServices'

const s = (nom: string, etat: Service['etat']): Service => ({ nom, etat })

describe('resumeServices', () => {
  it('tout va bien : « Services », vert', () => {
    expect(resumeServices([s('Tika', 'ok'), s('Ollama', 'ok')])).toEqual({ etat: 'ok', texte: 'Services' })
  })
  it('pas encore lu : gris', () => {
    expect(resumeServices([s('Tika', null)])).toEqual({ etat: null, texte: 'Services' })
  })
  it('un service en panne est nommé', () => {
    expect(resumeServices([s('Tika', 'ok'), s('Ollama', 'down')])).toEqual({ etat: 'down', texte: 'Ollama en panne' })
  })
  it('plusieurs pannes : compte ; la panne passe avant « occupé »', () => {
    expect(resumeServices([s('Tika', 'down'), s('Ollama', 'busy'), s('Antivirus', 'down')]))
      .toEqual({ etat: 'down', texte: '2 services en panne' })
    expect(resumeServices([s('Tika', 'ok'), s('Ollama', 'busy')])).toEqual({ etat: 'busy', texte: 'Ollama occupé' })
  })
  it('« inconnu » (la passerelle ne sait pas) n\'est pas une panne', () => {
    expect(resumeServices([s('Tika', 'ok'), s('Ollama', 'inconnu')]).texte).toBe('Services')
  })
})
