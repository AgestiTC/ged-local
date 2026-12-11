/**
 * Tests — décisions pures des sections et sous-dossiers des dossiers thématiques (25/11/2026).
 */
import { describe, it, expect } from 'vitest'
import {
  estGlisseSection, libelleAnalyse, lireDestination, memoriserDestination, messageImport,
  questionDeplacerSection, titreARenommer, TITRE_MAX, TYPE_GLISSE_SECTION, type Stockage,
} from '../../utils/dossierSections'

function memoire(): Stockage & { donnees: Record<string, string> } {
  const donnees: Record<string, string> = {}
  return {
    donnees,
    getItem: k => (k in donnees ? donnees[k] : null),
    setItem: (k, v) => { donnees[k] = v },
    removeItem: k => { delete donnees[k] },
  }
}

describe('destination des nouvelles entrées', () => {
  it('défaut = le dossier lui-même', () => {
    expect(lireDestination('tranche', ['sous-a'], memoire())).toBe('tranche')
  })
  it('le choix mémorisé est relu tant qu\'il reste possible', () => {
    const s = memoire()
    memoriserDestination('tranche', 'sous-a', s)
    expect(lireDestination('tranche', ['sous-a', 'sous-b'], s)).toBe('sous-a')
  })
  it('un sous-dossier disparu retombe sur le dossier lui-même', () => {
    const s = memoire()
    memoriserDestination('tranche', 'sous-supprime', s)
    expect(lireDestination('tranche', ['sous-a'], s)).toBe('tranche')
  })
  it('revenir au dossier lui-même efface la clé', () => {
    const s = memoire()
    memoriserDestination('tranche', 'sous-a', s)
    memoriserDestination('tranche', 'tranche', s)
    expect(Object.keys(s.donnees)).toEqual([])
  })
  it('un choix par dossier', () => {
    const s = memoire()
    memoriserDestination('tranche-1', 'sous-a', s)
    expect(lireDestination('tranche-2', ['sous-a'], s)).toBe('tranche-2')
  })
  it('stockage absent ou en panne : pas d\'exception', () => {
    const panne: Stockage = {
      getItem: () => { throw new Error('refus') }, setItem: () => { throw new Error('quota') }, removeItem: () => {},
    }
    expect(() => memoriserDestination('t', 'sous-a', panne)).not.toThrow()
    expect(lireDestination('t', ['sous-a'], panne)).toBe('t')
    expect(lireDestination('t', ['sous-a'], null)).toBe('t')
  })
})

describe('message de fin d\'import', () => {
  it('nomme le sous-dossier où les nouvelles sont allées', () => {
    expect(messageImport({ ajoutees: 3, completees: 1, ignorees: 2 }, { titre: 'Langue des signes' }))
      .toBe('3 ajoutée(s) dans « Langue des signes » · 1 complétée(s) (lien renseigné) · 2 déjà présente(s)')
  })
  it('sans destination ni rien : « Rien à importer »', () => {
    expect(messageImport({ ajoutees: 0, completees: 0, ignorees: 0 })).toBe('Rien à importer')
  })
})

describe('glisser une section', () => {
  it('reconnaît le glissé d\'une section, pas celui d\'une ressource', () => {
    expect(estGlisseSection([TYPE_GLISSE_SECTION, 'text/plain'])).toBe(true)
    expect(estGlisseSection(['text/plain'])).toBe(false)
    expect(estGlisseSection(null)).toBe(false)
  })
  it('la question dit combien, quoi et où', () => {
    expect(questionDeplacerSection('Enfant sourd', 4, 'Langue des signes'))
      .toBe('Déplacer les 4 ressources de la section « Enfant sourd » vers « Langue des signes » ? (les archivées suivent aussi)')
    expect(questionDeplacerSection('G', 1, 'D')).toContain('la ressource de la section')
  })
})

describe('renommer un dossier', () => {
  it('nettoie les espaces', () => {
    expect(titreARenommer('  Langue   des signes ', 'langue-des-signes')).toBe('Langue des signes')
  })
  it('refuse vide, inchangé ou trop long', () => {
    expect(titreARenommer('   ', 'x')).toBeNull()
    expect(titreARenommer('Même', 'Même')).toBeNull()
    expect(titreARenommer('a'.repeat(TITRE_MAX + 1), 'x')).toBeNull()
  })
})

describe('bouton « Analyser »', () => {
  it('administrateur en mode GECO : annonce l\'IA GECO, sans « internet »', () => {
    const l = libelleAnalyse('geco', true)
    expect(l.internet).toBe(true)
    expect(l.bouton).toBe('Analyser (IA GECO)')
    expect(l.mention).not.toContain('internet')
    expect(l.mention).toContain('GECO')
  })
  it('non-administrateur en mode GECO : le serveur reste local, l\'écran aussi', () => {
    expect(libelleAnalyse('geco', false)).toMatchObject({ internet: false, bouton: 'Analyser (IA locale)' })
  })
  it('mode local ou inconnu : IA locale', () => {
    expect(libelleAnalyse('local', true).internet).toBe(false)
    expect(libelleAnalyse('inconnu', true).internet).toBe(false)
  })
})
