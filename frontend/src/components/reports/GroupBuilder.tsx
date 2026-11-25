/**
 * GroupBuilder — Construction des groupes pour le rapport comparatif.
 * Chaque groupe = un candidat / une société + ses documents sélectionnés.
 * Les documents s'ajoutent en les cochant dans l'arborescence ou en les cherchant par nom (serveur).
 */
import { useEffect, useRef, useState } from 'react'
import { Plus, Trash2, ChevronDown, ChevronUp, FileText, FolderOpen, ArrowRight, X, RefreshCw } from 'lucide-react'
import { clsx } from 'clsx'
import { documentsApi } from '../../api'
import type { Document, GroupeComparatif } from '../../types'
import { uuid } from '../../utils/uuid'
import { dossierCommun } from '../../utils/dossierCommun'
import { useToast } from '../common/Toast'
import { useConfirmation } from '../common/Confirmation'
import RechercheDocumentsGroupe from './RechercheDocumentsGroupe'

const genId = uuid

interface Props {
  groupes: GroupeComparatif[]
  onChange: (groupes: GroupeComparatif[]) => void
  /** Documents cochés dans l'arborescence « Quels documents ? » (au-dessus). */
  selectionIds?: string[]
  /** Un groupe par dossier de candidat, d'après les documents cochés. */
  onRepartir?: () => void
}

export default function GroupBuilder({ groupes, onChange, selectionIds = [], onRepartir }: Props) {
  const [documents, setDocuments] = useState<Document[]>([])
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [deplacerDocId, setDeplacerDocId] = useState<string | null>(null)

  // `documents` = les fiches CONNUES (nom, chemin) des documents des groupes : celles trouvées par
  // la recherche, et celles des documents ajoutés depuis l'arborescence, chargées à la demande.
  const demandes = useRef(new Set<string>())
  useEffect(() => {
    const connus = new Set(documents.map(d => d.id))
    const manquants = groupes.flatMap(g => g.document_ids)
      .filter(id => !connus.has(id) && !demandes.current.has(id))
    if (manquants.length === 0) return
    manquants.forEach(id => demandes.current.add(id))
    Promise.all(manquants.map(id => documentsApi.get(id).catch(() => null)))
      .then(trouves => {
        const nouveaux = trouves.filter((d): d is Document => d !== null)
        if (nouveaux.length) setDocuments(prev => [...prev, ...nouveaux])
      })
  }, [groupes, documents])

  const toast = useToast()
  const confirmer = useConfirmation()
  const [resync, setResync] = useState<string | null>(null)

  // « Resynchroniser avec son dossier » (12/10/2026) : ajoute au candidat TOUS les documents indexés
  // de son dossier — y compris ceux sans texte, masqués par défaut dans « Quels documents ? » —
  // sans supprimer ni recréer le candidat.
  const resynchroniser = async (groupe: GroupeComparatif) => {
    const chemins = groupe.document_ids.map(id => getDoc(id)?.chemin).filter((c): c is string => !!c)
    const dossier = dossierCommun(chemins)
    if (!dossier) {
      toast.error('Dossier du candidat introuvable (documents dans des dossiers trop différents) : ajoutez-les en les cochant.')
      return
    }
    setResync(groupe.id)
    try {
      const prefixe = `${dossier}/`
      const [tous, avecTexte] = await Promise.all([
        documentsApi.treeFlat(prefixe, false), documentsApi.treeFlat(prefixe, true)])
      const manquants = tous.filter(f => !groupe.document_ids.includes(f.id))
      const lisibles = new Set(avecTexte.map(f => f.id))
      const sansTexte = manquants.filter(f => !lisibles.has(f.id)).length
      const court = dossier.split('/').slice(-2).join('/')
      if (!manquants.length) {
        toast.success(`Déjà à jour : les ${tous.length} documents indexés de « ${court} » sont dans le candidat. `
          + "Un fichier du NAS absent ici n'est pas indexé (format non pris en charge, en erreur ou pas encore synchronisé).")
        return
      }
      const ok = await confirmer({
        titre: `Ajouter ${manquants.length} document(s) au candidat « ${groupe.nom || 'sans nom'} » ?`,
        confirmer: 'Ajouter',
        contenu: (
          <div className="space-y-2">
            <p className="text-gray-500">Depuis le dossier « {court} » :</p>
            <ul className="space-y-0.5">
              {manquants.slice(0, 8).map(f => <li key={f.id} className="truncate">• {f.nom}</li>)}
              {manquants.length > 8 && <li className="text-gray-400">… et {manquants.length - 8} autre(s)</li>}
            </ul>
            {sansTexte > 0 && (
              <p className="text-xs text-amber-800 bg-amber-50 border border-amber-100 rounded-lg px-3 py-2">
                ⚠️ {sansTexte} sans texte extrait : l'IA ne pourra pas les lire (scan non OCR, image…).
              </p>
            )}
          </div>
        ),
      })
      if (!ok) return
      onChange(groupes.map(g => g.id === groupe.id
        ? { ...g, document_ids: [...g.document_ids, ...manquants.map(f => f.id)] } : g))
      toast.success(`${manquants.length} document(s) ajouté(s) au candidat`)
    } catch {
      toast.error('Resynchronisation impossible (serveur ?)')
    } finally {
      setResync(null)
    }
  }

  const ajouterSelection = (groupeId: string) => {
    onChange(groupes.map(g => g.id === groupeId
      ? { ...g, document_ids: [...new Set([...g.document_ids, ...selectionIds])] }
      : g))
  }

  const ajouterGroupe = () => {
    const nouveau: GroupeComparatif = { id: genId(), nom: '', document_ids: [] }
    onChange([...groupes, nouveau])
    setExpandedId(nouveau.id)
  }

  const supprimerGroupe = (id: string) => {
    onChange(groupes.filter(g => g.id !== id))
    if (expandedId === id) setExpandedId(null)
  }

  const mettreAJourNom = (id: string, nom: string) => {
    onChange(groupes.map(g => g.id === id ? { ...g, nom } : g))
  }

  const toggleDocument = (groupeId: string, docId: string) => {
    onChange(groupes.map(g => {
      if (g.id !== groupeId) return g
      const ids = g.document_ids.includes(docId)
        ? g.document_ids.filter(d => d !== docId)
        : [...g.document_ids, docId]
      return { ...g, document_ids: ids }
    }))
  }

  // Déplacer un doc d'un groupe vers un autre
  const deplacerVers = (docId: string, versGroupeId: string) => {
    onChange(groupes.map(g => {
      if (g.document_ids.includes(docId) && g.id !== versGroupeId) {
        return { ...g, document_ids: g.document_ids.filter(d => d !== docId) }
      }
      if (g.id === versGroupeId && !g.document_ids.includes(docId)) {
        return { ...g, document_ids: [...g.document_ids, docId] }
      }
      return g
    }))
    setDeplacerDocId(null)
  }

  const retirerDoc = (groupeId: string, docId: string) => {
    onChange(groupes.map(g =>
      g.id === groupeId ? { ...g, document_ids: g.document_ids.filter(d => d !== docId) } : g
    ))
  }

  const ajouterTrouve = (groupeId: string, doc: Document) => {
    setDocuments(prev => prev.some(d => d.id === doc.id) ? prev : [...prev, doc])
    toggleDocument(groupeId, doc.id)
  }

  const getDoc = (id: string) => documents.find(d => d.id === id)

  return (
    <div className="space-y-2">
      {/* Répartition des documents cochés dans l'arborescence, un groupe par dossier de candidat */}
      {onRepartir && (
        selectionIds.length > 0 ? (
          <button
            type="button"
            onClick={onRepartir}
            className="w-full flex items-center justify-center gap-1.5 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-xs font-semibold text-white transition-colors"
          >
            <FolderOpen size={12} />
            Répartir les {selectionIds.length} documents cochés par dossier
          </button>
        ) : (
          <p className="text-xs text-gray-500 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2">
            Cochez dans <strong>« Quels documents ? »</strong> ci-dessus le dossier qui contient les
            candidats : un candidat est créé par sous-dossier (ou cochez directement le dossier d'un candidat).
          </p>
        )
      )}

      {/* Groupes */}
      {groupes.map((groupe, idx) => {
        const expanded = expandedId === groupe.id
        const nbDocs = groupe.document_ids.length
        const docsGroupe = groupe.document_ids.map(id => getDoc(id)).filter(Boolean) as Document[]

        return (
          <div key={groupe.id} className="border border-gray-200 rounded-lg overflow-hidden">
            {/* En-tête */}
            <div className="flex items-center gap-2 p-2.5 bg-gray-50">
              <span className="text-xs font-bold text-gray-400 w-5 text-center shrink-0">{idx + 1}</span>
              <input
                type="text"
                value={groupe.nom}
                onChange={e => mettreAJourNom(groupe.id, e.target.value)}
                placeholder="Nom du candidat / société…"
                className="flex-1 text-sm border-0 bg-transparent outline-none font-medium text-gray-700 placeholder-gray-400"
              />
              <span className={clsx(
                'text-xs px-1.5 py-0.5 rounded-full shrink-0',
                nbDocs > 0 ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-400'
              )}>
                {nbDocs} doc{nbDocs !== 1 ? 's' : ''}
              </span>
              {/* Documents cochés pas encore dans ce candidat : ajout direct, sans déplier. */}
              {selectionIds.some(id => !groupe.document_ids.includes(id)) && (
                <button
                  type="button"
                  onClick={() => ajouterSelection(groupe.id)}
                  title="Ajouter à ce candidat les documents cochés dans « Quels documents ? »"
                  className="flex items-center gap-0.5 text-xs px-1.5 py-0.5 rounded-full bg-blue-600 text-white hover:bg-blue-700 shrink-0"
                >
                  <Plus size={11} />{selectionIds.filter(id => !groupe.document_ids.includes(id)).length}
                </button>
              )}
              {nbDocs > 0 && (
                <button
                  type="button"
                  onClick={() => resynchroniser(groupe)}
                  disabled={resync === groupe.id}
                  title="Resynchroniser avec son dossier : ajoute les documents du dossier du candidat qui manquent"
                  aria-label="Resynchroniser avec son dossier"
                  className="text-gray-400 hover:text-blue-600 shrink-0 disabled:opacity-50"
                >
                  <RefreshCw size={13} className={resync === groupe.id ? 'animate-spin' : ''} />
                </button>
              )}
              <button
                type="button"
                aria-label={expanded ? 'Réduire' : 'Voir / ajouter des documents'}
                onClick={() => setExpandedId(expanded ? null : groupe.id)}
                className="text-gray-400 hover:text-gray-600 shrink-0"
              >
                {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
              </button>
              <button
                type="button"
                aria-label="Supprimer ce groupe"
                onClick={() => supprimerGroupe(groupe.id)}
                className="text-red-300 hover:text-red-500 shrink-0"
              >
                <Trash2 size={13} />
              </button>
            </div>

            {expanded && (
              <div className="border-t border-gray-100 p-2 space-y-2">

                {/* Docs du groupe avec actions déplacer/retirer */}
                {docsGroupe.length > 0 && (
                  <div className="space-y-0.5">
                    {docsGroupe.map(doc => (
                      <div key={doc.id} className="flex items-center gap-1.5 text-xs px-2 py-1 bg-blue-50 rounded group">
                        <FileText size={11} className="text-blue-400 shrink-0" />
                        <span className="flex-1 truncate text-blue-700">{doc.nom}</span>

                        {/* Déplacer vers un autre groupe */}
                        {deplacerDocId === doc.id ? (
                          <div className="flex items-center gap-1 ml-auto">
                            {groupes.filter(g => g.id !== groupe.id).map(g => (
                              <button
                                key={g.id}
                                type="button"
                                onClick={() => deplacerVers(doc.id, g.id)}
                                className="text-xs px-1.5 py-0.5 bg-white border border-blue-200 rounded text-blue-600 hover:bg-blue-100 max-w-[80px] truncate"
                                title={g.nom || 'Groupe sans nom'}
                              >
                                {g.nom || `Groupe ${groupes.indexOf(g) + 1}`}
                              </button>
                            ))}
                            <button
                              type="button"
                              title="Annuler"
                              onClick={() => setDeplacerDocId(null)}
                              className="text-gray-400 hover:text-gray-600"
                            >
                              <X size={11} />
                            </button>
                          </div>
                        ) : (
                          <div className="ml-auto flex items-center gap-1 opacity-100 md:opacity-0 md:group-hover:opacity-100 transition-opacity">
                            {groupes.length > 1 && (
                              <button
                                type="button"
                                title="Déplacer vers un autre groupe"
                                onClick={() => setDeplacerDocId(doc.id)}
                                className="text-gray-400 hover:text-blue-500"
                              >
                                <ArrowRight size={11} />
                              </button>
                            )}
                            <button
                              type="button"
                              title="Retirer de ce groupe"
                              onClick={() => retirerDoc(groupe.id, doc.id)}
                              className="text-gray-400 hover:text-red-500"
                            >
                              <X size={11} />
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {selectionIds.some(id => !groupe.document_ids.includes(id)) && (
                  <button
                    type="button"
                    onClick={() => ajouterSelection(groupe.id)}
                    className="w-full py-1.5 text-xs rounded border border-blue-200 text-blue-700 bg-blue-50 hover:bg-blue-100"
                  >
                    Ajouter les {selectionIds.filter(id => !groupe.document_ids.includes(id)).length} documents cochés à ce groupe
                  </button>
                )}

                {/* Séparateur */}
                {docsGroupe.length > 0 && (
                  <p className="text-xs text-gray-400 px-1">Ajouter des documents :</p>
                )}

                {/* Sélecteur de documents à ajouter : recherche par nom sur le serveur */}
                <RechercheDocumentsGroupe
                  exclus={groupe.document_ids}
                  onAjouter={doc => ajouterTrouve(groupe.id, doc)}
                />
              </div>
            )}
          </div>
        )
      })}

      <button
        type="button"
        onClick={ajouterGroupe}
        className="w-full flex items-center justify-center gap-1.5 py-2 border-2 border-dashed border-gray-200 rounded-lg text-xs text-gray-400 hover:border-blue-300 hover:text-blue-500 transition-colors"
      >
        <Plus size={13} />
        Ajouter un candidat / société
      </button>
    </div>
  )
}
