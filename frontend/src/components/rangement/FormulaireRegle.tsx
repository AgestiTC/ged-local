/**
 * Plan de classement — ajouter une règle (« ceci va là »). La valeur dépend du type : un motif, des
 * extensions, ou une catégorie de la GED, choisie dans la liste (jamais tapée : une faute ne placerait rien).
 */
import { useEffect, useState } from 'react'
import { extractApiError, searchApi } from '../../api'
import type { PlanNoeud } from '../../api/inventaire'
import { useToast } from '../common/Toast'

export const LIBELLES_TYPE: Record<string, string> = {
  famille: 'Type de contenu', extension: 'Extension', motif_nom: 'Nom (motif)', motif_chemin: 'Chemin (motif)',
  categorie_ged: 'Catégorie GED',
}
const EXEMPLES: Record<string, string> = { extension: 'iso,img', famille: 'Logiciels' }

export interface NouvelleRegle { type: string; valeur: string; noeud_id: number; priorite: number }

export default function FormulaireRegle({ noeuds, occupe, ajouter }: {
  noeuds: PlanNoeud[]; occupe: boolean; /** Vrai si la règle est enregistrée : la saisie n'est vidée que dans ce cas. */
  ajouter: (regle: NouvelleRegle) => Promise<boolean>
}) {
  const toast = useToast()
  const [r, setR] = useState<NouvelleRegle>({ type: 'motif_nom', valeur: '', noeud_id: 0, priorite: 50 })
  const [categories, setCategories] = useState<string[] | null>(null)
  const parCategorie = r.type === 'categorie_ged'

  useEffect(() => {
    if (!parCategorie || categories) return
    searchApi.getCategories()
      // La liste fermée, puis les catégories encore présentes hors liste.
      .then(c => setCategories([...new Set([...(c.liste ?? []), ...c.categories.map(x => x.categorie)])]))
      .catch(err => toast.error(extractApiError(err, 'Lecture des catégories impossible')))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [parCategorie])

  const champ = 'px-2 py-1 text-sm border border-gray-300 rounded min-w-0'
  return (
    <form className="grid gap-2 mt-3 sm:grid-cols-2" onSubmit={e => {
      e.preventDefault()
      void ajouter({ ...r, noeud_id: r.noeud_id || noeuds[0].id }).then(ok => { if (ok) setR(x => ({ ...x, valeur: '' })) })
    }}>
      <select value={r.type} onChange={e => setR(x => ({ ...x, type: e.target.value, valeur: '' }))}
        aria-label="Type de règle" className={champ}>
        {Object.entries(LIBELLES_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      {parCategorie ? (
        <select value={r.valeur} onChange={e => setR(x => ({ ...x, valeur: e.target.value }))} required
          aria-label="Valeur de la règle" className={champ}>
          <option value="">{categories ? 'Choisir une catégorie…' : 'Chargement…'}</option>
          {(categories ?? []).map(c => <option key={c} value={c}>{c}</option>)}
        </select>
      ) : (
        <input value={r.valeur} onChange={e => setR(x => ({ ...x, valeur: e.target.value }))} required
          placeholder={EXEMPLES[r.type] ?? '*facture*'} aria-label="Valeur de la règle" className={champ} />
      )}
      <select value={r.noeud_id || ''} onChange={e => setR(x => ({ ...x, noeud_id: Number(e.target.value) }))}
        aria-label="Dossier cible" className={champ}>
        {noeuds.map(n => <option key={n.id} value={n.id}>{n.chemin}</option>)}
      </select>
      <div className="flex gap-2">
        <input type="number" value={r.priorite} onChange={e => setR(x => ({ ...x, priorite: Number(e.target.value) }))}
          aria-label="Priorité" className={`w-20 ${champ}`} />
        <button type="submit" disabled={occupe} className="flex-1 text-sm px-3 py-1 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50">Ajouter la règle</button>
      </div>
      {parCategorie && (
        <p className="text-xs text-gray-500 sm:col-span-2">
          Pour les éléments déjà dans la GED. Un dossier part entier : il suit la règle si 8 documents sur 10 ont cette
          catégorie (3 documents au moins).
        </p>
      )}
    </form>
  )
}
