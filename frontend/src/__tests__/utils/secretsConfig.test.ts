/**
 * Tests — Paramètres : un secret enregistré se dit « enregistré » (backlog, leçon v1.84.3, 24/11/2026).
 * Le backend ne renvoie jamais un secret ; sans ça, un champ vide se lit « rien n'est enregistré ».
 */
import { describe, it, expect } from 'vitest'
import { SECRETS_CONFIG, apresEnregistrementSecrets, placeholderSecret } from '../../utils/secretsConfig'

describe('placeholderSecret', () => {
  it('dit « enregistré » quand le secret existe', () => {
    expect(placeholderSecret(true, 'hf_…')).toContain('enregistré')
  })
  it("garde l'aide habituelle sinon", () => {
    expect(placeholderSecret(false, 'hf_…')).toBe('hf_…')
    expect(placeholderSecret(undefined, 'hf_…')).toBe('hf_…')
  })
})

describe('apresEnregistrementSecrets', () => {
  it('les six secrets du backlog sont couverts', () => {
    for (const cle of ['bookstack_token_secret', 'huggingface_token', 'huggingface_password',
      'gdrive_client_secret', 'dropbox_app_secret', 'transcription_api_key']) {
      expect(SECRETS_CONFIG).toContain(cle)
    }
  })
  it('un secret saisi devient « défini » et son champ est vidé ; le reste ne bouge pas', () => {
    const config = { huggingface_token: 'hf_fictif', dropbox_app_secret: '  ', tika_url: 'http://tika:9998' }
    const r = apresEnregistrementSecrets(config, { ha_token: true })
    expect(r.definis).toEqual({ ha_token: true, huggingface_token: true })
    expect(r.config).toEqual({ huggingface_token: '', dropbox_app_secret: '  ', tika_url: 'http://tika:9998' })
  })
  it("un champ laissé vide ne fait pas croire qu'un secret absent est enregistré", () => {
    const r = apresEnregistrementSecrets({ plex_token: '' }, {})
    expect(r.definis.plex_token).toBeUndefined()
  })
})
