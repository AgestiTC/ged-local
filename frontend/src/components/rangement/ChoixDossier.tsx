/**
 * Rangement › Plan de classement — « Limiter au dossier » (24/11/2026). Propose, à la frappe, les VRAIS
 * dossiers de l'inventaire, niveau par niveau (`Series/` liste les séries), casse et accents ignorés :
 * « serie/ncis » retient « Series/NCIS ». Le dossier n'est appliqué qu'une fois choisi (clic, Entrée,
 * sortie du champ) : pendant la frappe, la liste n'est pas filtrée sur un chemin à moitié écrit.
 */
import { useEffect, useId, useRef, useState } from 'react'
import { inventaireApi } from '../../api/inventaire'
import { decouperSaisie, filtrerNoms, nomReel, normaliserDossier, resoudreChemin } from './choixRangement'

interface Props {
  emplacementId: number
  valeur: string
  onValider: (chemin: string) => void
}

export default function ChoixDossier({ emplacementId, valeur, onValider }: Props) {
  const idListe = useId()
  const [texte, setTexte] = useState(valeur)
  const [ouvert, setOuvert] = useState(false)
  const [suggestions, setSuggestions] = useState<{ parent: string; noms: string[] }>({ parent: '', noms: [] })
  const [actif, setActif] = useState(-1)
  const [introuvable, setIntrouvable] = useState(false)
  const cache = useRef(new Map<string, Promise<string[]>>())

  useEffect(() => { setTexte(valeur); setIntrouvable(false) }, [valeur])
  useEffect(() => { cache.current.clear() }, [emplacementId])

  const lister = (parent: string): Promise<string[]> => {
    let p = cache.current.get(parent)
    if (!p) {
      p = inventaireApi.carte(emplacementId, parent)
        .then(v => v.lignes.filter(l => l.est_dossier).map(l => l.nom))
        .catch(() => { cache.current.delete(parent); return [] })
      cache.current.set(parent, p)
    }
    return p
  }

  // Suggestions à la frappe (anti-rebond 200 ms) : le parent saisi est résolu, puis ses sous-dossiers filtrés.
  useEffect(() => {
    if (!ouvert) return
    let annule = false
    const t = setTimeout(async () => {
      const { parents, fragment } = decouperSaisie(texte)
      const parent = await resoudreChemin(parents, lister)
      if (annule) return
      const noms = parent === null ? [] : filtrerNoms(await lister(parent), fragment)
      if (annule) return
      setSuggestions({ parent: parent ?? '', noms })
      setActif(-1)
    }, 200)
    return () => { annule = true; clearTimeout(t) }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [texte, ouvert, emplacementId])

  const choisir = (nom: string) => {
    const chemin = suggestions.parent ? `${suggestions.parent}/${nom}` : nom
    setTexte(chemin); setOuvert(false); setIntrouvable(false)
    onValider(chemin)
  }

  // Entrée ou sortie du champ sans suggestion choisie : le chemin tapé est résolu (casse ignorée).
  const valider = async () => {
    setOuvert(false)
    const saisi = normaliserDossier(texte)
    if (saisi === normaliserDossier(valeur)) return
    if (!saisi) { setIntrouvable(false); onValider(''); return }
    const { parents, fragment } = decouperSaisie(saisi)
    const parent = await resoudreChemin(parents, lister)
    const nom = parent === null ? null : nomReel(fragment, await lister(parent))
    if (parent === null || nom === null) { setIntrouvable(true); return }
    const chemin = parent ? `${parent}/${nom}` : nom
    setTexte(chemin); setIntrouvable(false)
    onValider(chemin)
  }

  const clavier = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const n = suggestions.noms.length
    if (e.key === 'ArrowDown') { e.preventDefault(); setOuvert(true); if (n) setActif(i => (i + 1) % n) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); if (n) setActif(i => (i <= 0 ? n - 1 : i - 1)) }
    else if (e.key === 'Enter') {
      e.preventDefault()
      if (ouvert && actif >= 0 && actif < n) choisir(suggestions.noms[actif])
      else void valider()
    } else if (e.key === 'Escape') { setOuvert(false) }
  }

  const montrer = ouvert && suggestions.noms.length > 0
  return (
    <span className="relative inline-block">
      <input id="plan-sous" role="combobox" aria-expanded={montrer} aria-controls={idListe} aria-autocomplete="list"
        aria-activedescendant={montrer && actif >= 0 ? `${idListe}-${actif}` : undefined}
        aria-invalid={introuvable || undefined} autoComplete="off" spellCheck={false}
        value={texte} placeholder="tout l'emplacement — tape pour chercher"
        onChange={e => { setTexte(e.target.value); setOuvert(true); setIntrouvable(false) }}
        onFocus={() => setOuvert(true)} onBlur={() => void valider()} onKeyDown={clavier}
        className="px-2 py-1 text-sm border border-gray-300 rounded font-mono w-72 max-w-full" />
      {montrer && (
        <ul id={idListe} role="listbox" aria-label="Dossiers"
          className="absolute z-20 left-0 mt-1 w-72 max-h-64 overflow-auto bg-white border border-gray-200 rounded shadow text-sm">
          {suggestions.noms.map((nom, i) => (
            <li key={nom} id={`${idListe}-${i}`} role="option" aria-selected={i === actif}
              onMouseDown={e => { e.preventDefault(); choisir(nom) }} onMouseEnter={() => setActif(i)}
              className={`px-2 py-1 cursor-pointer font-mono truncate ${i === actif ? 'bg-blue-50 text-blue-800' : ''}`}
              title={suggestions.parent ? `${suggestions.parent}/${nom}` : nom}>
              {suggestions.parent && <span className="text-gray-400">{suggestions.parent}/</span>}{nom}
            </li>
          ))}
        </ul>
      )}
      {introuvable && <span role="alert" className="block text-xs text-amber-700 mt-0.5">Dossier introuvable dans l'inventaire.</span>}
    </span>
  )
}
