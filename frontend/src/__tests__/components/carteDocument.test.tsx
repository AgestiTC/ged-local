/**
 * Tests — CarteDocument (étape 9 du plan cohérence-structure) : les trois variantes, les actions
 * (ordre fixe, clé absente = bouton masqué), le lien wiki, la sélection sans ouvrir la fiche.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import CarteDocument, { type DocumentCarte } from '../../components/ged/CarteDocument'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const doc: DocumentCarte = {
  id: 'd1', nom: 'devis.pdf', extension: 'pdf', taille_octets: 1536,
  metadonnees_ia: { categorie: 'Devis', tags: ['a', 'b', 'c', 'd'], resume: 'Un résumé.' },
}
const titres = () => Array.from(hote.querySelectorAll('button[title]')).map(b => b.getAttribute('title'))

describe('CarteDocument', () => {
  it('sous-titre « PDF · 1,5 Ko »', () => {
    act(() => racine.render(<CarteDocument document={doc} variante="grille" />))
    expect(hote.textContent).toContain('PDF · 1,5 Ko')
  })

  it('grille : sélection ambre, catégorie, actions avec libellés, carte non cliquable', () => {
    const basculer = vi.fn(), ouvrir = vi.fn(), apercu = vi.fn()
    act(() => racine.render(<CarteDocument document={doc} variante="grille" selectionne onOuvrir={ouvrir}
      onBasculerSelection={basculer} actions={{ apercu, fiche: () => {} }} />))
    expect(hote.firstElementChild!.className).toContain('border-amber-300')
    expect(hote.textContent).toContain('Devis')
    expect(hote.textContent).toContain('Aperçu')
    expect(hote.textContent).toContain('Fiche')
    act(() => { (hote.firstElementChild as HTMLElement).click() })
    expect(ouvrir).not.toHaveBeenCalled()
    act(() => { (hote.querySelector('input[type="checkbox"]') as HTMLElement).click() })
    expect(basculer).toHaveBeenCalledWith('d1')
    act(() => { (hote.querySelector('button[title="Aperçu du fichier"]') as HTMLElement).click() })
    expect(apercu).toHaveBeenCalled()
  })

  it('actions : ordre fixe, clé absente = bouton masqué', () => {
    const f = () => {}
    act(() => racine.render(<CarteDocument document={doc} variante="grille"
      actions={{ corbeille: f, apercu: f, copier: f }} />))
    expect(titres()).toEqual(['Aperçu du fichier', 'Copier le chemin (UNC)', 'Déplacer vers la corbeille (À supprimer)'])
  })

  it('liste : une ligne, icônes seules, fond ambre si sélectionnée', () => {
    act(() => racine.render(<CarteDocument document={doc} variante="liste" selectionne actions={{ apercu: () => {}, fiche: () => {} }} />))
    expect(hote.firstElementChild!.className).toContain('bg-amber-50')
    expect(hote.textContent).not.toContain('Aperçu')
    expect(hote.textContent).not.toContain('Fiche')
  })

  it('resultat : un clic ouvre, la case et les actions ne propagent pas, résumé et 3 tags', () => {
    const ouvrir = vi.fn(), basculer = vi.fn(), tele = vi.fn()
    act(() => racine.render(<CarteDocument document={doc} variante="resultat" score={{ pct: 80, etiquette: 'elevee' }}
      onOuvrir={ouvrir} onBasculerSelection={basculer} actions={{ telecharger: tele }} />))
    expect(hote.textContent).toContain('Un résumé.')
    expect(hote.textContent).toContain('Élevée')
    expect(hote.textContent).toContain('c')
    expect(hote.textContent).not.toContain('Tagd')
    act(() => { (hote.firstElementChild as HTMLElement).click() })
    expect(ouvrir).toHaveBeenCalledWith('d1')
    act(() => { (hote.querySelector('input[type="checkbox"]') as HTMLElement).click() })
    act(() => { (hote.querySelector('button[title="Télécharger l\'original"]') as HTMLElement).click() })
    expect(tele).toHaveBeenCalled()
    expect(basculer).toHaveBeenCalledTimes(1)
    expect(ouvrir).toHaveBeenCalledTimes(1)
  })

  it('resultat non pertinent : atténué ; accent violet', () => {
    act(() => racine.render(<CarteDocument document={{ ...doc, pertinent: false }} variante="resultat" accent="violet" actif />))
    const c = hote.firstElementChild!.className
    expect(c).toContain('opacity-60'); expect(c).toContain('border-dashed'); expect(c).toContain('border-violet-400')
  })

  it('wiki : lien « Ouvrir dans le wiki » + Fiche, pas de téléchargement', () => {
    act(() => racine.render(<CarteDocument document={{ ...doc, wiki_url: 'https://wiki.test/p' }} variante="resultat"
      actions={{ apercu: () => {}, fiche: () => {}, telecharger: () => {} }} />))
    const a = hote.querySelector('a')!
    expect(a.getAttribute('href')).toBe('https://wiki.test/p')
    expect(a.textContent).toContain('Ouvrir dans le wiki')
    expect(titres()).toEqual(['Fiche IA : résumé, catégorie, tags (éditables), entités'])
  })
})

describe('CarteDocument — clavier et accessibilité', () => {
  it("carte résultat : conteneur neutre, le titre est le bouton d'ouverture", () => {
    const ouvrir = vi.fn()
    act(() => racine.render(<CarteDocument document={doc} variante="resultat" onOuvrir={ouvrir} />))
    const c = hote.firstElementChild as HTMLElement
    expect(c.getAttribute('role')).toBeNull()
    const bouton = hote.querySelector('button')!
    expect(bouton.textContent).toContain('devis.pdf')
    act(() => { bouton.click() })
    expect(ouvrir).toHaveBeenCalledTimes(1)   // le clic ne remonte pas à la carte : une seule ouverture
    expect(ouvrir).toHaveBeenCalledWith('d1')
  })

  it('carte résultat sans onOuvrir : pas de bouton de titre', () => {
    act(() => racine.render(<CarteDocument document={doc} variante="resultat" />))
    expect(hote.querySelector('button')).toBeNull()
  })

  it("aucun bouton, case ou lien descendant d'un bouton ou role=button, quelle que soit la variante", () => {
    for (const variante of ['resultat', 'grille', 'liste'] as const) {
      act(() => racine.render(<CarteDocument document={{ ...doc, wiki_url: undefined }} variante={variante}
        onOuvrir={() => {}} onBasculerSelection={() => {}}
        actions={{ apercu: () => {}, fiche: () => {}, telecharger: () => {}, copier: () => {}, corbeille: () => {} }} />))
      const parents = hote.querySelectorAll('button, [role="button"]')
      expect(parents.length).toBeGreaterThan(0)
      parents.forEach(p => expect(p.querySelector('button, [role="button"], a, input, select, textarea')).toBeNull())
    }
  })
})
