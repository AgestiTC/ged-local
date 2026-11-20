/**
 * CategorieFiche — catégorie et sous-catégorie d'un document, corrigeables à la main (plan RAG, B7).
 *
 * La liste fermée (A3) est PROPOSÉE (liste déroulante de saisie), pas imposée : une catégorie à soi
 * reste possible. Corrigée, elle n'est plus remplacée par l'IA et sert d'exemple pour classer les
 * documents proches.
 */
import { useState } from 'react'
import { Check, FolderOpen } from 'lucide-react'
import { documentsApi, searchApi } from '../../api'
import type { MetadonneeIA } from '../../types'
import { useToast } from '../common/Toast'
import MarqueCorrection from './MarqueCorrection'

interface Props {
  documentId: string
  meta: MetadonneeIA | null
  onMeta: (meta: MetadonneeIA) => void
  readonly?: boolean
}

export default function CategorieFiche({ documentId, meta, onMeta, readonly = false }: Props) {
  const [edition, setEdition] = useState(false)
  const [categorie, setCategorie] = useState('')
  const [sousCategorie, setSousCategorie] = useState('')
  const [liste, setListe] = useState<string[]>([])
  const [envoi, setEnvoi] = useState(false)
  const toast = useToast()

  const ouvrir = () => {
    setCategorie(meta?.categorie ?? '')
    setSousCategorie(meta?.sous_categorie ?? '')
    setEdition(true)
    if (liste.length === 0) {
      searchApi.getCategories().then(r => setListe(r.liste ?? [])).catch(() => setListe([]))
    }
  }

  const enregistrer = async () => {
    if (!categorie.trim()) return
    setEnvoi(true)
    try {
      onMeta(await documentsApi.patchMetadata(documentId,
        { categorie: categorie.trim(), sous_categorie: sousCategorie.trim() }))
      setEdition(false)
      toast.success('Catégorie corrigée — l\'IA ne la remplacera plus')
    } catch {
      toast.error('Erreur d\'enregistrement')
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <div data-testid="categorie-fiche">
      <h3 className="flex flex-wrap items-center gap-2 text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
        Catégorie
        <MarqueCorrection documentId={documentId} meta={meta} champs={['categorie', 'sous_categorie']} onMeta={onMeta} />
      </h3>
      {!edition ? (
        <div className="flex items-center gap-2 text-sm">
          <FolderOpen size={13} className="text-gray-400" />
          {meta?.categorie
            ? <span className="text-gray-700">{meta.categorie}</span>
            : <span className="text-xs text-gray-400">Aucune catégorie</span>}
          {meta?.sous_categorie && <span className="text-gray-400 text-xs">/ {meta.sous_categorie}</span>}
          {!readonly && (
            <button type="button" onClick={ouvrir} className="text-xs text-gray-400 hover:text-blue-500 ml-1">
              Corriger
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-2">
          <div className="flex gap-2">
            <label className="flex-1 text-xs text-gray-500">
              Catégorie
              <input list={`categories-${documentId}`} value={categorie} onChange={e => setCategorie(e.target.value)}
                autoFocus placeholder="Choisir ou saisir…"
                className="mt-0.5 w-full text-xs border border-gray-200 rounded-md px-2 py-1 focus:outline-none focus:ring-1 focus:ring-blue-400" />
              <datalist id={`categories-${documentId}`}>
                {liste.map(c => <option key={c} value={c} />)}
              </datalist>
            </label>
            <label className="flex-1 text-xs text-gray-500">
              Sous-catégorie <span className="text-gray-400">(facultatif)</span>
              <input value={sousCategorie} onChange={e => setSousCategorie(e.target.value)}
                className="mt-0.5 w-full text-xs border border-gray-200 rounded-md px-2 py-1 focus:outline-none focus:ring-1 focus:ring-blue-400" />
            </label>
          </div>
          <div className="flex gap-2">
            <button type="button" onClick={enregistrer} disabled={envoi || !categorie.trim()}
              className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40">
              <Check size={11} />{envoi ? 'Enregistrement…' : 'Enregistrer'}
            </button>
            <button type="button" onClick={() => setEdition(false)}
              className="text-xs px-3 py-1.5 rounded-md text-gray-500 hover:bg-gray-100">
              Annuler
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
