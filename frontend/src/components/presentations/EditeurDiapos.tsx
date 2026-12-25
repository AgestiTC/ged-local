/**
 * EditeurDiapos — panneau d'édition d'une présentation, dans la visionneuse
 * =========================================================================
 * Titre, thème, puis chaque diapo : titre, points (une ligne par puce), illustration (un des
 * documents sources : 1re page d'un PDF ou photo), monter / descendre / supprimer, ajouter.
 * « Enregistrer » envoie la liste complète au serveur (PUT), qui nettoie les textes comme ceux de
 * l'IA ; le PPTX téléchargé ensuite reflète cet état. Fermer avec des changements non enregistrés
 * demande confirmation (jamais `window.confirm`).
 */
import { useState } from 'react'
import { ArrowDown, ArrowUp, Loader2, Plus, Save, Trash2, X } from 'lucide-react'
import { presentationsApi, extractApiError, type Presentation } from '../../api'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'
import {
  ajouterDiapo, brouillonDepuis, deplacerDiapo, diaposDepuisBrouillon, supprimerDiapo, type DiapoBrouillon,
} from '../../utils/diapos'

interface Props {
  presentation: Presentation
  onEnregistre: (p: Presentation) => void
  onFermer: () => void
}

export default function EditeurDiapos({ presentation, onEnregistre, onFermer }: Props) {
  const toast = useToast()
  const [titre, setTitre] = useState(presentation.titre)
  const [theme, setTheme] = useState(presentation.theme ?? '')
  const [diapos, setDiapos] = useState<DiapoBrouillon[]>(() => brouillonDepuis(presentation.slides))
  const [modifie, setModifie] = useState(false)
  const [enCours, setEnCours] = useState(false)
  const illustrables = (presentation.documents ?? []).filter(d => d.illustrable)

  const maj = (suivantes: DiapoBrouillon[]) => { setDiapos(suivantes); setModifie(true) }
  const retoucher = <K extends keyof DiapoBrouillon>(i: number, champ: K, valeur: DiapoBrouillon[K]) =>
    maj(diapos.map((d, j) => (j === i ? { ...d, [champ]: valeur } : d)))

  const fermer = async () => {
    if (modifie && !(await confirmerTexte(
      'Abandonner les modifications ?\nLes changements non enregistrés seront perdus.',
      'Abandonner', 'Continuer à modifier'))) return
    onFermer()
  }

  const enregistrer = async () => {
    if (!diapos.length) { toast.error('Il faut au moins une diapositive'); return }
    setEnCours(true)
    try {
      const p = await presentationsApi.modifier(presentation.id, {
        titre: titre.trim() || presentation.titre,
        theme: theme.trim() || null,
        slides: diaposDepuisBrouillon(diapos),
      })
      toast.success('Présentation enregistrée — le PPTX suit')
      setModifie(false)
      onEnregistre(p)
    } catch (e) {
      toast.error(`Enregistrement refusé : ${extractApiError(e)}`)
    } finally {
      setEnCours(false)
    }
  }

  const champ = 'w-full border border-gray-200 rounded-md px-2 py-1.5 text-sm'
  const petit = 'p-1.5 rounded hover:bg-gray-100 disabled:opacity-30 disabled:hover:bg-transparent'

  return (
    <aside aria-label="Modifier la présentation"
      className="absolute inset-y-0 right-0 z-30 w-full sm:w-[28rem] bg-white text-gray-800 shadow-2xl flex flex-col">
      <header className="flex items-center justify-between px-4 py-3 border-b border-gray-200">
        <h2 className="font-semibold">Modifier les diapos</h2>
        <button type="button" onClick={fermer} aria-label="Fermer l'éditeur" className={petit}><X size={18} /></button>
      </header>

      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
        <label className="block text-sm">
          <span className="text-gray-600">Titre</span>
          <input className={champ} value={titre} onChange={e => { setTitre(e.target.value); setModifie(true) }} />
        </label>
        <label className="block text-sm">
          <span className="text-gray-600">Sous-titre (thème)</span>
          <input className={champ} value={theme} onChange={e => { setTheme(e.target.value); setModifie(true) }} />
        </label>

        <ol className="space-y-3">
          {diapos.map((d, i) => (
            <li key={i} className="border border-gray-200 rounded-lg p-3 space-y-2">
              <div className="flex items-center gap-1">
                <span className="text-xs text-gray-500 w-6">{i + 1}.</span>
                <input className={champ} placeholder={`Diapositive ${i + 1}`} value={d.titre}
                  aria-label={`Titre de la diapo ${i + 1}`}
                  onChange={e => retoucher(i, 'titre', e.target.value)} />
                <button type="button" className={petit} disabled={i === 0} aria-label={`Monter la diapo ${i + 1}`}
                  onClick={() => maj(deplacerDiapo(diapos, i, -1))}><ArrowUp size={16} /></button>
                <button type="button" className={petit} disabled={i === diapos.length - 1}
                  aria-label={`Descendre la diapo ${i + 1}`}
                  onClick={() => maj(deplacerDiapo(diapos, i, 1))}><ArrowDown size={16} /></button>
                <button type="button" className={`${petit} text-red-600`} aria-label={`Supprimer la diapo ${i + 1}`}
                  onClick={() => maj(supprimerDiapo(diapos, i))}><Trash2 size={16} /></button>
              </div>
              <textarea className={`${champ} min-h-[5rem]`} value={d.texte} aria-label={`Points de la diapo ${i + 1}`}
                placeholder="Un point par ligne" onChange={e => retoucher(i, 'texte', e.target.value)} />
              {illustrables.length > 0 && (
                <div className="flex items-center gap-2">
                  <select className={`${champ} flex-1`} value={d.document_id ?? ''}
                    aria-label={`Illustration de la diapo ${i + 1}`}
                    onChange={e => retoucher(i, 'document_id', e.target.value || null)}>
                    <option value="">Sans image</option>
                    {illustrables.map(doc => <option key={doc.id} value={doc.id}>{doc.nom}</option>)}
                  </select>
                  {d.document_id && (
                    <img src={presentationsApi.illustrationUrl(presentation.id, d.document_id)} alt=""
                      className="h-14 w-20 object-contain rounded border border-gray-200 bg-gray-50" />
                  )}
                </div>
              )}
            </li>
          ))}
        </ol>

        <button type="button" onClick={() => maj(ajouterDiapo(diapos))}
          className="flex items-center gap-1.5 text-sm text-blue-700 hover:underline">
          <Plus size={15} /> Ajouter une diapo
        </button>
      </div>

      <footer className="flex items-center justify-end gap-2 px-4 py-3 border-t border-gray-200">
        <button type="button" onClick={fermer} className="text-sm px-3 py-1.5 rounded-lg hover:bg-gray-100">Fermer</button>
        <button type="button" onClick={enregistrer} disabled={enCours || !diapos.length}
          className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50">
          {enCours ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} Enregistrer
        </button>
      </footer>
    </aside>
  )
}
